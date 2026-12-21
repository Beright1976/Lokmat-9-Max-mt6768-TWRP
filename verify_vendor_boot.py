#!/usr/bin/env python3
"""Verify a built YZL_C30_TFT_JL TWRP 14.1 vendor_boot.img across 7 gates."""
from pathlib import Path
import argparse
import re
import stat
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

TREE = Path(__file__).resolve().parent
ROOT = TREE / 'recovery/root'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(path, data):
    require(path.read_bytes() == data, f'byte mismatch for {path.relative_to(TREE)}')


def read_cpio(data):
    files = {}
    pos = 0
    while True:
        require(data[pos:pos + 6] == b'070701', f'invalid newc header at {pos}')
        mode, size, length = [int(data[pos + i:pos + i + 8], 16) for i in (14, 54, 94)]
        pos += 110
        require(length > 0 and data[pos + length - 1:pos + length] == b'\0', 'invalid cpio pathname')
        name = data[pos:pos + length - 1].decode().removeprefix('./')
        pos = (pos + length + 3) & ~3
        if name == 'TRAILER!!!':
            require(not any(data[pos:]), 'unexpected payload after cpio trailer')
            return files
        require(name not in files and pos + size <= len(data), 'duplicate or truncated ' + name)
        files[name] = (mode, data[pos:pos + size])
        pos = (pos + size + 3) & ~3


def fragment_files(fragment):
    with fragment.open('rb') as f:
        require(f.read(4) == bytes.fromhex('02214c18'), f'{fragment.name} is not legacy LZ4')
    return read_cpio(subprocess.check_output(['lz4', '-dc', str(fragment)]))


def verify_header_and_unpack(image, twrp_root, tmp, stock_image=None):
    require(image.stat().st_size == 67108864, 'unexpected vendor_boot partition size')
    header = image.read_bytes()[:2128]
    if stock_image is not None:
        stock = stock_image.read_bytes()[:2128]
        require(header[:24] == stock[:24] and header[28:] == stock[28:], 'v4 header differs from stock slot B')

    sys.path.insert(0, str(twrp_root / 'system/tools/mkbootimg'))
    from unpack_bootimg import unpack_bootimg
    info = unpack_bootimg(str(image), str(tmp))

    require(info.header_version == 4, f'header_version={info.header_version}')
    require(info.page_size == 4096, f'page_size={info.page_size}')
    require(info.kernel_load_address == 0x40080000, f'kernel_addr={hex(info.kernel_load_address)}')
    require(info.ramdisk_load_address == 0x47c80000, f'ramdisk_addr={hex(info.ramdisk_load_address)}')
    require(info.tags_load_address == 0x4bc80000, f'tags_addr={hex(info.tags_load_address)}')
    require(info.dtb_load_address == 0x4bc80000, f'dtb_addr={hex(info.dtb_load_address)}')
    require(info.cmdline == 'bootopt=64S3,32N2,64N2', f'cmdline={info.cmdline!r}')

    offset = 0
    for entry, expected in zip(info.vendor_ramdisk_table, [(1, ''), (2, 'recovery')], strict=True):
        file, size, start, kind, name, board = entry
        require((kind, name) == expected and not any(board) and start == offset and size > 0, str(entry))
        offset += size
        require((tmp / file).stat().st_size == size, 'truncated ' + file)
    require(offset == info.vendor_ramdisk_size, 'invalid combined ramdisk size')
    compare(TREE / 'dtb/mt6768.dtb', (tmp / 'dtb').read_bytes())

    avb = subprocess.check_output(
        [sys.executable, str(twrp_root / 'external/avb/avbtool.py'), 'info_image', '--image', str(image)],
        text=True,
    )
    for field, value in [('Algorithm', 'NONE'), ('Hash Algorithm', 'sha256'), ('Partition Name', 'vendor_boot')]:
        require(re.search(r'^\s*' + field + r':\s*' + value + r'\s*$', avb, re.M), 'AVB ' + field)
    print('PASS [1/7] v4 header, offsets, cmdline, fragment table, DTB cmp, AVB sha256 footer')

    verify_platform(fragment_files(tmp / 'vendor_ramdisk00'))
    return fragment_files(tmp / 'vendor_ramdisk01')


def verify_platform(files):
    expected_kos = {f'lib/modules/{p.name}' for p in (TREE / 'vendor_ramdisk/lib/modules').glob('*.ko')}
    actual_kos = {name for name in files if name.endswith('.ko')}
    require(expected_kos and expected_kos == actual_kos,
            f'platform modules mismatch: missing={sorted(expected_kos - actual_kos)}, extra={sorted(actual_kos - expected_kos)}')

    def get(name):
        require(name in files and stat.S_ISREG(files[name][0]) and files[name][1],
                'missing, empty or nonregular platform file ' + name)
        return files[name][1]

    for name in sorted(expected_kos | {'first_stage_ramdisk/fstab.mt6768'}):
        compare(TREE / 'vendor_ramdisk' / name, get(name))

    lists = set()
    for filename in ('modules.load', 'modules.load.recovery'):
        name = 'lib/modules/' + filename
        data = get(name)
        compare(TREE / 'vendor_ramdisk' / name, data)
        lists.update('lib/modules/' + item for item in data.decode().splitlines() if item.strip())
    require(lists == expected_kos, 'combined load lists differ from platform module set')

    def dependencies(data):
        result = {}
        for row in data.decode().splitlines():
            key, sep, tail = row.partition(':')
            require(sep and key not in result, 'invalid or duplicate modules.dep row ' + row)
            result[key] = tail.split()
        require(set(result) == {'/' + name for name in expected_kos}, 'wrong modules.dep module set')
        return result

    dep = 'lib/modules/modules.dep'
    actual_deps = dependencies(get(dep))
    expected_deps = dependencies((TREE / 'vendor_ramdisk' / dep).read_bytes())
    for key, expected in expected_deps.items():
        require(actual_deps[key] == expected, f'{key} dependencies mismatch')
    for name in ('lib/modules/modules.softdep', 'lib/modules/modules.alias'):
        compare(TREE / 'vendor_ramdisk' / name, get(name))
    print(f'PASS [2/7] platform fstab and {len(expected_kos)} modules cmp, load orders, dep, softdep, alias')


def verify_recovery(files, twrp_root, tmp):
    def get(name, executable=False):
        require(name in files, 'missing ' + name)
        mode, data = files[name]
        require(stat.S_ISREG(mode) and data, 'empty or nonregular ' + name)
        if executable:
            require(mode & 0o111 and data.startswith(b'\x7fELF'), 'not an executable ELF: ' + name)
        return data

    for path in sorted(ROOT.rglob('*')):
        if path.is_file():
            name = path.relative_to(ROOT).as_posix()
            compare(path, get(name, name.startswith('system/bin/')))
    compare(TREE / 'recovery.fstab', get('system/etc/recovery.fstab'))

    # Bootstrap linker64 symlink required by servicemanager PT_INTERP.
    require('system/bin/bootstrap/linker64' in files, 'missing system/bin/bootstrap/linker64 symlink')
    bmode, btarget = files['system/bin/bootstrap/linker64']
    require(stat.S_ISLNK(bmode) and btarget == b'/system/bin/linker64', 'invalid bootstrap/linker64 symlink')
    print('PASS [3/7] device files cmp (ld.config.txt, HALs, init, sttddi.ko, fstab, bootstrap linker64)')

    properties = get('prop.default').decode().splitlines()
    tags = (TREE / 'keymint.prop').read_text().splitlines()
    require(len(tags) == len({line.partition('=')[0] for line in tags}) == 3, 'keymint.prop')
    for line in tags:
        key = line.partition('=')[0]
        matches = [p for p in properties if re.match(r'^\s*' + re.escape(key) + r'\s*\??=', p)]
        require(matches == [line], f'{key} entries: {matches}')
    print('PASS [4/7] three unique KeyMint properties in prop.default')

    for part, kind in [('vendor', 'device'), ('system', 'framework')]:
        base = part + '/etc/vintf/manifest'
        for name in [base + '.xml'] + sorted(n for n in files if n.startswith(base + '/') and n.endswith('.xml')):
            xml = ET.fromstring(get(name))
            require(xml.tag == 'manifest' and xml.get('type') == kind, 'wrong manifest type ' + name)
    get('system/etc/vintf/manifest/android.system.keystore2-service.xml')
    require(len(list((ROOT / 'vendor/etc/vintf/manifest').glob('*.xml'))) == 6, 'device fragment count')
    for exe in ['servicemanager', 'keystore2', 'recovery']:
        get('system/bin/' + exe, True)
    compare_external = (twrp_root / 'bootable/recovery/etc/init/servicemanager.rc').read_bytes()
    require(get('system/etc/init/servicemanager.rc') == compare_external, 'servicemanager.rc mismatch')
    commands = [
        line.split()
        for n, (mode, data) in files.items()
        if stat.S_ISREG(mode) and n.endswith('.rc')
        for line in data.decode().splitlines()
    ]
    for service in ['servicemanager', 'vendor.boot-default', 'vendor.gatekeeper', 'vendor.keymint-default', 'keystore2']:
        for op in ['service', 'start']:
            require(sum(row[:2] == [op, service] for row in commands) == 1, f'expected one {op} {service}')
    print('PASS [5/7] VINTF manifest paths/types, service declarations, and start requests')

    drm = get('system/lib64/libminuitwrp.so')
    require(
        drm.startswith(b'\x7fELF')
        and b'Using drm graphics.' in drm
        and b'Failed to drmModePageFlip' in drm
        and b'DRM_FORMAT_XBGR8888' in drm,
        'missing minuitwrp DRM or RGBX_8888 (XBGR8888) markers',
    )
    get('twres/portrait.xml')
    for name in ['twres/ui.xml', 'twres/splash.xml']:
        xml = ET.fromstring(get(name))
        res = xml.find('details/resolution')
        require(res is not None and res.attrib == {'width': '480', 'height': '800'}, name + ' scaling')
        require(xml.findtext('details/themeversion') == '6', name + ' theme version')
    print('PASS [6/7] minuitwrp DRM + RGBX_8888 markers, scalable portrait UI and splash XML')

    # Gate 7: Full transitive ELF DT_NEEDED closure across all /system/bin/* ELFs.
    elf_dir = tmp / 'elf_check'
    elf_dir.mkdir()
    lib_entries = {
        name.removeprefix('system/lib64/'): (mode, data)
        for name, (mode, data) in files.items()
        if name.startswith('system/lib64/') and '/' not in name.removeprefix('system/lib64/')
    }
    needed_cache = {}

    def get_needed(rel_name, data):
        if rel_name not in needed_cache:
            p = elf_dir / rel_name.replace('/', '_')
            p.write_bytes(data)
            out = subprocess.check_output(['readelf', '-d', str(p)], text=True, stderr=subprocess.DEVNULL)
            needed_cache[rel_name] = [l.split('[')[1].split(']')[0] for l in out.splitlines() if '(NEEDED)' in l]
        return needed_cache[rel_name]

    bin_count = 0
    for name, (mode, data) in sorted(files.items()):
        if not name.startswith('system/bin/') or '/' in name.removeprefix('system/bin/'):
            continue
        if not stat.S_ISREG(mode) or not data.startswith(b'\x7fELF'):
            continue
        bin_count += 1
        seen, stack = set(), list(get_needed(name, data))
        while stack:
            lib = stack.pop()
            if lib in seen:
                continue
            seen.add(lib)
            require(lib in lib_entries, f'{name} missing transitive DT_NEEDED library: {lib}')
            lmode, ldata = lib_entries[lib]
            if stat.S_ISREG(lmode) and ldata.startswith(b'\x7fELF'):
                stack.extend(get_needed('lib/' + lib, ldata))
    print(f'PASS [7/7] transitive ELF DT_NEEDED closure across {bin_count} /system/bin ELFs (0 missing)')


def main():
    parser = argparse.ArgumentParser(description='Verify YZL_C30_TFT_JL TWRP vendor_boot.img')
    parser.add_argument('image', type=Path, help='Path to vendor_boot.img')
    parser.add_argument('--twrp-root', type=Path, default=Path.home() / 'twrp14.1', help='Path to twrp14.1 checkout')
    parser.add_argument('--stock-vendor-boot', type=Path, default=None, help='Optional stock vendor_boot_b.bin for header cmp')
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rec_files = verify_header_and_unpack(args.image, args.twrp_root, tmp, args.stock_vendor_boot)
        verify_recovery(rec_files, args.twrp_root, tmp)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    try:
        main()
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError, struct.error) as err:
        sys.exit('FAIL ' + str(err))
