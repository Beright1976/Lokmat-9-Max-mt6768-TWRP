#!/usr/bin/env python3
"""
generate_vbmeta_for_twrp.py

Generates a cryptographically valid, AVB 2.0-signed vbmeta.img for the
LOKMAT APPLLP 9 MAX (YZL_C30_TFT_JL) by taking any target ROM's stock
vbmeta.img, swapping ONLY the vendor_boot Hash descriptor (and optionally its
fingerprint property) to match a TWRP vendor_boot.img, and re-signing with
the matching AVB root key (AOSP testkey_rsa2048.pem on stock YZL_C30_TFT_JL).

Flashing both the TWRP vendor_boot.img and the generated vbmeta.img together
(via MediaTek SP Flash Tool or fastboot) preserves full AVB 2.0 verification
for all stock partitions and the custom TWRP vendor_boot partition.
"""

import argparse
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile


DEFAULT_AVBTOOL_CANDIDATES = [
    os.path.expanduser("~/twrp14.1/external/avb/avbtool.py"),
    os.path.expanduser("~/twrp14.1/external/avb/avbtool"),
]

DEFAULT_KEY_CANDIDATES = [
    os.path.expanduser("~/twrp14.1/external/avb/test/data/testkey_rsa2048.pem"),
]


def find_file(explicit_path, candidates, env_var=None, which_names=()):
    if explicit_path:
        if os.path.isfile(explicit_path):
            return os.path.abspath(explicit_path)
        raise FileNotFoundError(f"Specified file not found: {explicit_path}")
    if env_var and os.environ.get(env_var) and os.path.isfile(os.environ[env_var]):
        return os.path.abspath(os.environ[env_var])
    for c in candidates:
        if os.path.isfile(c):
            return os.path.abspath(c)
    for name in which_names:
        found = shutil.which(name)
        if found:
            return os.path.abspath(found)
    return None


def load_avbtool_module(avbtool_path):
    spec = importlib.util.spec_from_file_location("avbtool_mod", avbtool_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load avbtool module from {avbtool_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def extract_pubkey_from_vbmeta(avbtool, image_path):
    img = avbtool.ImageHandler(image_path, read_only=True)
    footer, header, descriptors, image_size = avbtool.Avb()._parse_image(img)
    if footer is not None:
        raise ValueError(
            f"{image_path} has an AVB footer; expected a top-level vbmeta image."
        )
    aux_offset = avbtool.AvbVBMetaHeader.SIZE + header.authentication_data_block_size
    img.seek(aux_offset + header.public_key_offset)
    pubkey_blob = img.read(header.public_key_size)
    pubkey_metadata = b""
    if header.public_key_metadata_size > 0:
        img.seek(aux_offset + header.public_key_metadata_offset)
        pubkey_metadata = img.read(header.public_key_metadata_size)
    return header, descriptors, pubkey_blob, pubkey_metadata, image_size


def algorithm_name_from_type(avbtool, alg_type):
    for name, alg in avbtool.ALGORITHMS.items():
        if alg.algorithm_type == alg_type:
            return name
    raise ValueError(f"Unknown AVB algorithm_type: {alg_type}")


def compute_partition_hash(image_path, image_size, hash_algorithm, salt):
    h = hashlib.new(hash_algorithm)
    h.update(salt)
    remaining = image_size
    with open(image_path, "rb") as f:
        while remaining > 0:
            chunk = f.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise EOFError(
                    f"Unexpected EOF while hashing {image_path} "
                    f"(expected {image_size} bytes)"
                )
            h.update(chunk)
            remaining -= len(chunk)
    return h.digest()


def verify_vbmeta_rsa_signature(avbtool, avbtool_path, vbmeta_path, key_path):
    """
    Independently verify the RSA signature of vbmeta_path using openssl
    against the public key derived from key_path (and confirm the embedded
    header hash matches SHA-256/SHA-512 of header + aux block).
    """
    img = avbtool.ImageHandler(vbmeta_path, read_only=True)
    footer, header, _, _ = avbtool.Avb()._parse_image(img)
    if footer is not None:
        raise ValueError("Generated vbmeta unexpectedly has a footer")

    alg_name = algorithm_name_from_type(avbtool, header.algorithm_type)
    alg = avbtool.ALGORITHMS[alg_name]
    if alg_name == "NONE":
        raise ValueError("Generated vbmeta is unsigned (Algorithm: NONE)")

    img.seek(0)
    header_bytes = img.read(avbtool.AvbVBMetaHeader.SIZE)
    auth_offset = avbtool.AvbVBMetaHeader.SIZE
    aux_offset = auth_offset + header.authentication_data_block_size

    img.seek(auth_offset + header.hash_offset)
    stored_hash = img.read(header.hash_size)
    img.seek(auth_offset + header.signature_offset)
    stored_sig = img.read(header.signature_size)

    img.seek(aux_offset)
    aux_bytes = img.read(header.auxiliary_data_block_size)

    # 1. Verify header + aux hash
    hash_alg = "sha256" if "SHA256" in alg_name else "sha512"
    calc_hash = hashlib.new(hash_alg, header_bytes + aux_bytes).digest()
    if calc_hash != stored_hash:
        raise ValueError(
            f"VBMeta header+aux {hash_alg} mismatch: "
            f"stored={stored_hash.hex()} calc={calc_hash.hex()}"
        )

    # 2. Verify RSA signature with openssl rsautl/pkeyutl (PKCS#1 v1.5)
    with tempfile.TemporaryDirectory() as td:
        pub_pem = os.path.join(td, "pub.pem")
        sig_bin = os.path.join(td, "sig.bin")
        data_bin = os.path.join(td, "data.bin")
        with open(sig_bin, "wb") as f:
            f.write(stored_sig)
        with open(data_bin, "wb") as f:
            f.write(header_bytes + aux_bytes)

        subprocess.run(
            ["openssl", "rsa", "-in", key_path, "-pubout", "-out", pub_pem],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        res = subprocess.run(
            [
                "openssl",
                "dgst",
                f"-{hash_alg}",
                "-verify",
                pub_pem,
                "-signature",
                sig_bin,
                data_bin,
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0 or "Verified OK" not in res.stdout:
            raise ValueError(
                f"OpenSSL RSA signature verification FAILED: "
                f"{res.stdout.strip()} {res.stderr.strip()}"
            )

    # 3. Also run avbtool info_image as a sanity check
    info = subprocess.run(
        [sys.executable, avbtool_path, "info_image", "--image", vbmeta_path],
        capture_output=True,
        text=True,
    )
    if info.returncode != 0:
        raise ValueError(f"avbtool info_image failed: {info.stderr.strip()}")
    return alg_name


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Generate a cryptographically signed vbmeta.img matching a target "
            "ROM's stock vbmeta.img and a custom TWRP vendor_boot.img."
        )
    )
    parser.add_argument(
        "--stock-vbmeta",
        required=True,
        help="Path to the target ROM's stock vbmeta.img (or vbmeta_a/b dump).",
    )
    parser.add_argument(
        "--vendor-boot",
        required=True,
        help="Path to the TWRP vendor_boot.img (must have an AVB hash footer).",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output path for the generated signed vbmeta.img.",
    )
    parser.add_argument(
        "--key",
        default=None,
        help=(
            "Path to the RSA private key (.pem) matching stock vbmeta's public key. "
            "Defaults to AOSP testkey_rsa2048.pem."
        ),
    )
    parser.add_argument(
        "--avbtool",
        default=None,
        help="Path to avbtool.py (auto-discovered if omitted).",
    )
    parser.add_argument(
        "--padding-size",
        type=int,
        default=4096,
        help="Pad output vbmeta.img to a multiple of this size in bytes (default: 4096).",
    )
    parser.add_argument(
        "--match-stock-size",
        action="store_true",
        help="Pad output vbmeta.img with zeroes to match the exact byte size of --stock-vbmeta.",
    )
    parser.add_argument(
        "--keep-stock-fingerprint",
        action="store_true",
        help="Keep stock com.android.build.vendor_boot.fingerprint property instead of TWRP's.",
    )
    args = parser.parse_args()

    # Locate avbtool.py and signing key
    avbtool_path = find_file(
        args.avbtool,
        DEFAULT_AVBTOOL_CANDIDATES,
        env_var="AVBTOOL",
        which_names=("avbtool.py", "avbtool"),
    )
    if not avbtool_path:
        sys.exit(
            "ERROR: Could not find avbtool.py. Pass --avbtool /path/to/avbtool.py."
        )

    key_candidates = list(DEFAULT_KEY_CANDIDATES)
    avb_dir = os.path.dirname(avbtool_path)
    key_candidates.insert(0, os.path.join(avb_dir, "test/data/testkey_rsa2048.pem"))
    key_path = find_file(args.key, key_candidates, env_var="AVB_SIGNING_KEY")
    if not key_path:
        sys.exit(
            "ERROR: Could not find signing key (testkey_rsa2048.pem). "
            "Pass --key /path/to/key.pem."
        )

    avbtool = load_avbtool_module(avbtool_path)
    avb = avbtool.Avb()

    print(f"[INFO] avbtool : {avbtool_path}")
    print(f"[INFO] key     : {key_path}")
    print(f"[INFO] stock   : {args.stock_vbmeta}")
    print(f"[INFO] twrp    : {args.vendor_boot}")

    # Gate 1: Parse stock vbmeta.img
    stock_hdr, stock_descs, stock_pubkey, stock_pk_meta, stock_size = (
        extract_pubkey_from_vbmeta(avbtool, args.stock_vbmeta)
    )
    alg_name = algorithm_name_from_type(avbtool, stock_hdr.algorithm_type)
    stock_pubkey_sha1 = hashlib.sha1(stock_pubkey).hexdigest()
    print(
        f"[GATE 1 PASS] Stock vbmeta parsed: alg={alg_name}, "
        f"pubkey_sha1={stock_pubkey_sha1}, flags={stock_hdr.flags}, "
        f"rollback_index={stock_hdr.rollback_index}, "
        f"descriptors={len(stock_descs)}"
    )

    # Gate 2: Verify signing key matches stock vbmeta public key byte-for-byte
    signing_pubkey = avbtool.RSAPublicKey(key_path).encode()
    signing_pubkey_sha1 = hashlib.sha1(signing_pubkey).hexdigest()
    if signing_pubkey != stock_pubkey:
        sys.exit(
            f"ERROR [GATE 2 FAIL]: Signing key mismatch!\n"
            f"  Stock vbmeta public key SHA-1 : {stock_pubkey_sha1}\n"
            f"  Provided --key public key SHA-1: {signing_pubkey_sha1}\n"
            f"This ROM's vbmeta was NOT signed with {key_path}. Refusing to "
            f"generate a mismatched vbmeta that a locked bootloader would reject."
        )
    print(
        f"[GATE 2 PASS] Signing key matches stock vbmeta public key "
        f"byte-for-byte (sha1={signing_pubkey_sha1})."
    )

    # Gate 3: Parse and independently hash-verify TWRP vendor_boot.img
    vb_img = avbtool.ImageHandler(args.vendor_boot, read_only=True)
    vb_footer, vb_hdr, vb_descs, vb_size = avb._parse_image(vb_img)
    if vb_footer is None:
        sys.exit(
            f"ERROR [GATE 3 FAIL]: {args.vendor_boot} has no AVB footer. "
            f"Build vendor_boot with BOARD_AVB_ENABLE := true."
        )

    twrp_hash_desc = None
    twrp_fp_prop = None
    for d in vb_descs:
        if isinstance(d, avbtool.AvbHashDescriptor) and d.partition_name == "vendor_boot":
            twrp_hash_desc = d
        elif (
            isinstance(d, avbtool.AvbPropertyDescriptor)
            and d.key == "com.android.build.vendor_boot.fingerprint"
        ):
            twrp_fp_prop = d

    if twrp_hash_desc is None:
        sys.exit(
            f"ERROR [GATE 3 FAIL]: {args.vendor_boot} footer does not contain "
            f"a 'vendor_boot' AvbHashDescriptor."
        )

    calc_vb_digest = compute_partition_hash(
        args.vendor_boot,
        twrp_hash_desc.image_size,
        twrp_hash_desc.hash_algorithm,
        twrp_hash_desc.salt,
    )
    if calc_vb_digest != twrp_hash_desc.digest:
        sys.exit(
            f"ERROR [GATE 3 FAIL]: TWRP vendor_boot.img payload digest mismatch!\n"
            f"  Footer digest : {twrp_hash_desc.digest.hex()}\n"
            f"  Actual digest : {calc_vb_digest.hex()}"
        )
    print(
        f"[GATE 3 PASS] TWRP vendor_boot.img verified: "
        f"payload={twrp_hash_desc.image_size} B, "
        f"alg={twrp_hash_desc.hash_algorithm}, "
        f"digest={calc_vb_digest.hex()}"
    )

    # Gate 4: Replace ONLY the vendor_boot hash descriptor (and fingerprint prop)
    new_descriptors = []
    replaced_hash = 0
    replaced_fp = 0
    stock_other_encoded = []

    for d in stock_descs:
        if isinstance(d, avbtool.AvbHashDescriptor) and d.partition_name == "vendor_boot":
            new_descriptors.append(twrp_hash_desc)
            replaced_hash += 1
        elif (
            not args.keep_stock_fingerprint
            and twrp_fp_prop is not None
            and isinstance(d, avbtool.AvbPropertyDescriptor)
            and d.key == "com.android.build.vendor_boot.fingerprint"
        ):
            new_descriptors.append(twrp_fp_prop)
            replaced_fp += 1
        else:
            new_descriptors.append(d)
            stock_other_encoded.append(d.encode())

    if replaced_hash != 1:
        sys.exit(
            f"ERROR [GATE 4 FAIL]: Expected exactly 1 'vendor_boot' Hash "
            f"descriptor in stock vbmeta, found {replaced_hash}."
        )
    print(
        f"[GATE 4 PASS] Replaced 1 vendor_boot Hash descriptor "
        f"(and {replaced_fp} fingerprint prop); preserved "
        f"{len(stock_other_encoded)} stock descriptors untouched."
    )

    # Generate new signed vbmeta blob using avbtool's own builder
    if isinstance(stock_hdr.release_string, bytes):
        release_str = stock_hdr.release_string.rstrip(b"\x00").decode("utf-8")
    else:
        release_str = stock_hdr.release_string.rstrip("\x00")
    pk_meta_file = None
    tmp_dir = None
    try:
        if stock_pk_meta:
            tmp_dir = tempfile.mkdtemp()
            pk_meta_file = os.path.join(tmp_dir, "pk_meta.bin")
            with open(pk_meta_file, "wb") as f:
                f.write(stock_pk_meta)

        vbmeta_blob = avb._generate_vbmeta_blob(
            algorithm_name=alg_name,
            key_path=key_path,
            public_key_metadata_path=pk_meta_file,
            descriptors=new_descriptors,
            chain_partitions_use_ab=None,
            chain_partitions_do_not_use_ab=None,
            rollback_index=stock_hdr.rollback_index,
            flags=stock_hdr.flags,
            rollback_index_location=stock_hdr.rollback_index_location,
            props=None,
            props_from_file=None,
            kernel_cmdlines=None,
            setup_rootfs_from_kernel=None,
            ht_desc_to_setup=None,
            include_descriptors_from_image=None,
            signing_helper=None,
            signing_helper_with_files=None,
            release_string=release_str,
            append_to_release_string=None,
            required_libavb_version_minor=stock_hdr.required_libavb_version_minor,
        )
    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    # Pad output
    out_bytes = vbmeta_blob
    if args.match_stock_size:
        if len(out_bytes) > stock_size:
            sys.exit(
                f"ERROR: Generated vbmeta ({len(out_bytes)} B) exceeds "
                f"stock size ({stock_size} B)."
            )
        out_bytes += b"\x00" * (stock_size - len(out_bytes))
    elif args.padding_size > 0:
        padded = avbtool.round_to_multiple(len(out_bytes), args.padding_size)
        out_bytes += b"\x00" * (padded - len(out_bytes))

    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "wb") as f:
        f.write(out_bytes)

    # Gate 5: Post-generation independent cryptographic self-verification
    verified_alg = verify_vbmeta_rsa_signature(
        avbtool, avbtool_path, args.output, key_path
    )
    out_hdr, out_descs, out_pubkey, _, out_size = extract_pubkey_from_vbmeta(
        avbtool, args.output
    )

    assert out_pubkey == stock_pubkey, "Output public key != stock public key!"
    assert out_hdr.flags == stock_hdr.flags, "Output flags != stock flags!"
    assert (
        out_hdr.rollback_index == stock_hdr.rollback_index
    ), "Output rollback_index != stock!"
    assert (
        out_hdr.rollback_index_location == stock_hdr.rollback_index_location
    ), "Output rollback_index_location != stock!"

    out_other_encoded = []
    out_vb_desc = None
    for d in out_descs:
        if isinstance(d, avbtool.AvbHashDescriptor) and d.partition_name == "vendor_boot":
            assert out_vb_desc is None, "Duplicate vendor_boot descriptor in output!"
            out_vb_desc = d
        elif (
            not args.keep_stock_fingerprint
            and twrp_fp_prop is not None
            and isinstance(d, avbtool.AvbPropertyDescriptor)
            and d.key == "com.android.build.vendor_boot.fingerprint"
        ):
            continue
        else:
            out_other_encoded.append(d.encode())

    assert out_vb_desc is not None, "Missing vendor_boot descriptor in output!"
    assert out_vb_desc.digest == calc_vb_digest, "Output vendor_boot digest mismatch!"
    assert (
        out_other_encoded == stock_other_encoded
    ), "Non-vendor_boot descriptors differ from stock!"

    out_sha256 = hashlib.sha256(out_bytes).hexdigest()
    print(
        f"[GATE 5 PASS] Cryptographic self-verification PASSED "
        f"(OpenSSL {verified_alg} Verified OK, all {len(out_other_encoded)} "
        f"stock descriptors byte-exact, TWRP vendor_boot SHA-256 matched)."
    )
    print(f"[DONE] Wrote {args.output} ({out_size} bytes, sha256={out_sha256})")


if __name__ == "__main__":
    main()
