# Project Black Boxx — Clean TWRP 14.1 Recovery (`Lokmat-9-Max-mt6768-TWRP`)

**Target Device:** LOKMAT APPLLP 9 MAX (`YZL_C30_TFT_JL` / `C30`)  
**Silicon:** MediaTek MT6768 / MT6769V/CB (ARM64, GKI Linux `6.6.66-android15-8`)  
**Target OS:** Android 15 (API 35, FCM `202404`, Virtual A/B, EROFS + F2FS `inlinecrypt`, FBE v2, slot `_b`)  
**Recovery Platform:** TWRP 14.1 (`twrp-14.1` / `AP2A.240905.003`)  
**Lunch Target:** `twrp_YZL_C30_TFT_JL-ap2a-eng` (`m vendorbootimage`)

---

> [!CAUTION]
> **IMMUTABLE ELECTRICAL, THERMAL & BRICK-SAFETY POLICY (LOKMAT APPLLP 9 MAX / `YZL_C30_TFT_JL`)**
>
> 1. **Hardware Safety Envelope:** This device is a wrist-worn wearable containing phone-class MediaTek MT6768 silicon with an ETA69631 / HL7015 switching charger (`I2C-7 @ 0x6b`), MT6358 PMIC, and Awinic AW91xxx LED/backlight controller (`I2C-6 @ 0x5b`). All 149 platform kernel modules, load orders (`modules.load` / `modules.load.recovery`), and `mt6768.dtb` in this tree are byte-exact extractions from verified slot `_b` firmware to preserve factory charging, battery gauge, and thermal limits. Do not substitute unverified kernels or DTBs.
> 2. **Bootloader Unlock State:** Flashing custom `vendor_boot` requires an unlocked bootloader (`ro.boot.verifiedbootstate=orange`, `ro.boot.flash.locked=0`). Never relock the bootloader with a modified `vendor_boot` flashed.
> 3. **Always Keep a Stock Backup:** Keep a verified copy of stock `vendor_boot_b.bin` (64 MiB) before flashing so you can roll back cleanly via `fastboot` or `mtkclient`.

---

## Overview

This repository is the deterministic, hardware-verified **Team Win Recovery Project (TWRP 14.1)** `vendor_boot` v4 device tree (`device/lokmat/YZL_C30_TFT_JL`) for the **LOKMAT APPLLP 9 MAX** under **Project Black Boxx**.

Every partition size, boot header offset, DTB, kernel module load order, VINTF manifest, isolated Bionic linker namespace, and HAL dependency in this tree is traced directly to the **LOKMAT 9 MAX 6-Gate Forensic Digital Twin** and verified on physical slot `_b` hardware.

For the full architectural specification, isolated linker namespace design, `SYST`/`RECO` Binder protocol analysis, 7-gate verification design, and empirical bring-up fault-resolution record, read the **[Engineering Whitepaper](docs/ENGINEERING_WHITEPAPER.md)**.

### Companion Project Black Boxx Repositories

- **LOKMAT 5 MAX Clean TWRP (Reference Standard):** [`Lokmat-5-Max-mt6765-TWRP`](https://github.com/Beright1976/Lokmat-5-Max-mt6765-TWRP)
- **TWRP Build Control Protocol:** [`twrp-build-protocol`](https://github.com/Beright1976/twrp-build-protocol)
- **Project Black Boxx Suite:** [`Project-Black-Boxx`](https://github.com/Beright1976/Project-Black-Boxx)

---

## Verified Hardware & Build Status

| Subsystem / Gate | Verification Evidence | Status |
| :--- | :--- | :--- |
| **Pinned Source Checkout** | `manifest.lock.xml` (642 pinned projects, `twrp-14.1` / `AP2A.240905.003`) + 2 clean patches (`0001-system-vold-gatekeeper-v1-aidl.patch`, `0002-bootable-recovery-twrp14-1-fixes.patch`) | Verified |
| **Boot Header & Partition Fit** | `vendor_boot` v4 (`pagesize=4096`, `kernel=0x40080000`, `ramdisk=0x47c80000`, `tags=dtb=0x4bc80000`, `bootopt=64S3,32N2,64N2`, `mt6768.dtb` `148,134 B`); `41,349,120 B` payload inside `67,108,864 B` (64 MiB) partition (~24.6 MiB headroom) | Verified |
| **Dual Vendor Ramdisk Table** | Fragment 0 (`type=1`, platform): 149 byte-exact `.ko` modules + `fstab.mt6768` + `modules.load` / `modules.load.recovery` / `dep` / `softdep` / `alias`; Fragment 1 (`type=2`, `recovery`): full TWRP 14.1 recovery ramdisk (both legacy LZ4) | Verified |
| **7-Gate Post-Build Verifier** | `verify_vendor_boot.py` validates v4 header, fragments, DTB, 149 modules, overlays, KeyMint props, VINTF manifests, DRM+`RGBX_8888` markers, and **52 `/system/bin` AArch64 ELFs** (`0` missing transitive `DT_NEEDED`) | Verified |
| **Display & Backlight** | ST7102 `480×640` MIPI-DSI TFT (`card0-DSI-1`), `DRM_FORMAT_XBGR8888` / `RGBX_8888`, scalable `portrait_mdpi` UI, `/sys/class/leds/lcd-backlight/brightness` (`0–255`) | Verified on hardware |
| **Touchscreen** | Sitronix TDDI (`sttddi.ko` → `sitronix_ts_i2c` / `/dev/input/event2`, `0–479 × 0–639`) with `wait /dev/input/event2 3` probe synchronization and `minuitwrp/events.cpp` MT protocol B release fix | Verified on hardware |
| **USB Gadget, ADB & MTP** | MediaTek `musb-hdrc` ConfigFS + FunctionFS (`0x0E8D:0x201D` MTP+ADB), live root `adbd`, MTP Internal Storage (`/data/media/0`) | Verified on hardware |
| **Dynamic `super` & Virtual A/B** | `9,663,676,416 B` `super` (`main` group `9,661,579,264 B`) maps all 7 EROFS logical partitions (`system`, `system_ext`, `vendor`, `product`, `vendor_dlkm`, `odm_dlkm`, `system_dlkm`); `vendor.boot-default` (`IBootControl/default`) & `vendor.health-default` (`IHealth/default`) active | Verified on hardware |
| **Android 15 FBE v2 Decryption** | Isolated Bionic linker namespace (`ld.config.txt`) hosting slot `_b` KeyMint V3 + SoftGatekeeper V1 AIDL + `keystore2` + `libvold` Gatekeeper V1 AIDL client; `/dev/block/mapper/userdata` metadata-decrypted and User 0 synthetic password unlocked; `/data/media/0/` fully readable | Verified on hardware |
| **Normal Android 15 Boot** | Normal OS boots cleanly from `vendor_boot_b` Fragment 0 (`vendor_ramdisk00`) with full hardware & Magisk intact | Verified on hardware |

---

## Repository Layout

```text
README.md                                       # Build, verification, and flashing documentation
SHA256SUMS                                      # SHA-256 integrity manifest for all tracked repository files
manifest.lock.xml                               # Exact 642-project resolved repo manifest for bit-exact checkout
verify_vendor_boot.py                           # 7-gate post-build vendor_boot.img & 52-ELF DT_NEEDED verifier
AndroidProducts.mk                              # Registers twrp_YZL_C30_TFT_JL-ap2a-eng
twrp_YZL_C30_TFT_JL.mk                          # Product identity & Virtual A/B inheritance
device.mk                                       # vendor_boot-only image config + first_stage_ramdisk fstab copy
BoardConfig.mk                                  # ABI, v4 vendor_boot geometry, 149 modules, dynamic super, AVB, UI, crypto relink
recovery.fstab                                  # Recovery fstab matching slot _b EROFS + F2FS inlinecrypt layout
keymint.prop                                    # Android 15 / 2026-08-05 version & patch binding for recovery prop.default
sepolicy/
└── recovery.te                                 # Recovery-only eng permissive rule (leaves normal Android SELinux untouched)
patches/
├── 0001-system-vold-gatekeeper-v1-aidl.patch   # Gatekeeper V1 AIDL client in system/vold (2 files)
└── 0002-bootable-recovery-twrp14-1-fixes.patch # TWRP 14.1 libtar/FDE/minuitwrp touch-release fixes (10 files)
dtb/
└── mt6768.dtb                                  # Byte-exact slot _b MT6768 device tree blob (148,134 B)
vendor_ramdisk/
├── first_stage_ramdisk/fstab.mt6768            # Byte-exact slot _b first-stage fstab
└── lib/modules/                                # 149 byte-exact GKI 6.6.66 .ko modules + modules.{load,load.recovery,dep,softdep,alias}
recovery/root/
├── init.recovery.mt6768.rc                     # USB configfs, early-fs HAL starts, post-fs keystore2, early-boot sttddi.ko + event2 wait
├── init.recovery.usb.rc                        # MediaTek musb-hdrc MTP+ADB gadget rules (0x0E8D:0x201D)
├── lib/modules/sttddi.ko                       # Sitronix TDDI touch driver (6.6.66-android15-8)
├── system/bin/hw/                              # Boot, Health, KeyMint V3, and SoftGatekeeper V1 AIDL services
├── system/etc/init/                            # Service .rc definitions (SYST libbinder LD_LIBRARY_PATH)
├── system/etc/ld.config.txt                    # Isolated Bionic linker namespace for Android 15 vendor crypto HALs
├── system/etc/vintf/manifest.xml               # Framework VINTF base manifest (8.0)
├── system/lib64/mt6768/                        # Scoped slot _b vendor & system libraries for HAL isolation
└── vendor/etc/vintf/                           # Device VINTF base manifest (8.0) + 6 AIDL HAL fragments
docs/
└── ENGINEERING_WHITEPAPER.md                   # Complete engineering architecture, verification & bring-up record
```

---

## Reproducible Build Guide

### Prerequisites

- Linux build host (tested on Ubuntu 22.04.5 LTS x86_64; works on 8 GB RAM hosts with swap using `-j2`, `GOMAXPROCS=2`, `_JAVA_OPTIONS="-Xmx2g"`).
- `repo`, `git`, `python3`, `lz4`, `binutils` (`readelf`), and standard AOSP build dependencies.

### Step-by-Step Clean Build

1. **Initialize the pinned TWRP 14.1 checkout** using `manifest.lock.xml`:
   ```bash
   mkdir -p ~/twrp14.1 && cd ~/twrp14.1
   repo init --depth=1 -u https://github.com/minimal-manifest-twrp/platform_manifest_twrp_aosp.git -b twrp-14.1
   cp /path/to/Lokmat-9-Max-mt6768-TWRP/manifest.lock.xml .repo/manifests/c30_lock.xml
   repo init -m c30_lock.xml
   repo sync -j"$(nproc)" --no-tags --no-clone-bundle
   ```

2. **Stage this device tree at `device/lokmat/YZL_C30_TFT_JL` and verify integrity**:
   ```bash
   mkdir -p ~/twrp14.1/device/lokmat
   cp -a /path/to/Lokmat-9-Max-mt6768-TWRP ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL
   (cd ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL && sha256sum -c SHA256SUMS)
   ```

3. **Apply the two pinned upstream patches**:
   ```bash
   git -C ~/twrp14.1/system/vold apply --check ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL/patches/0001-system-vold-gatekeeper-v1-aidl.patch
   git -C ~/twrp14.1/system/vold apply ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL/patches/0001-system-vold-gatekeeper-v1-aidl.patch

   git -C ~/twrp14.1/bootable/recovery apply --check ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL/patches/0002-bootable-recovery-twrp14-1-fixes.patch
   git -C ~/twrp14.1/bootable/recovery apply ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL/patches/0002-bootable-recovery-twrp14-1-fixes.patch
   ```

4. **Build `vendorbootimage`**:
   ```bash
   cd ~/twrp14.1
   rm -rf out
   export ALLOW_MISSING_DEPENDENCIES=true
   export GOMAXPROCS=2
   export _JAVA_OPTIONS="-Xmx2g"
   source build/envsetup.sh
   lunch twrp_YZL_C30_TFT_JL-ap2a-eng
   TERM=dumb m -j2 vendorbootimage
   ```

5. **Run the 7-gate post-build verifier**:
   ```bash
   python3 -B ~/twrp14.1/device/lokmat/YZL_C30_TFT_JL/verify_vendor_boot.py \
       ~/twrp14.1/out/target/product/YZL_C30_TFT_JL/vendor_boot.img
   ```

---

## Flashing to LOKMAT APPLLP 9 MAX (`YZL_C30_TFT_JL`)

> [!IMPORTANT]
> This device has no volume buttons (only Power + Digital Crown). Do **not** rely on hardware key combos to enter recovery — use `fastboot reboot recovery` or `adb reboot recovery` (handled in hardware via `toprgu@10007000/reboot-mode`, `mode-recovery = 0x02`).

### Method 1 — Standard Fastboot (Recommended)

Verify your active slot first (`a` or `b` — replace `vendor_boot_b` with `vendor_boot_a` if your active slot is `a`):

```bash
adb reboot bootloader
fastboot getvar current-slot
fastboot flash vendor_boot_b twrp-3.7.1_14-0-YZL_C30_TFT_JL-vendor_boot.img
fastboot reboot recovery
```

### Method 2 — Offline BROM (`mtkclient` / Rollback)

To flash or restore stock `vendor_boot_b` via MediaTek BROM:

```bash
# Flash TWRP
mtk w vendor_boot_b twrp-3.7.1_14-0-YZL_C30_TFT_JL-vendor_boot.img

# Roll back to stock backup
mtk w vendor_boot_b vendor_boot_b.bin
```

If forcing recovery from BROM without Android/fastboot, this device's LK reads the AOSP BCB (`boot-recovery\0` at offset `0x0`) from the **`misc`** partition (`mmcblk0p1`, 512 KiB).
