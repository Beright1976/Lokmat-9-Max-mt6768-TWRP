# Engineering Whitepaper — TWRP 14.1 for LOKMAT APPLLP 9 MAX (`YZL_C30_TFT_JL`)

**Author:** Albert Pittman (`Beright1976`)  
**Target:** LOKMAT APPLLP 9 MAX (`YZL_C30_TFT_JL` / `C30`, MediaTek MT6768 / MT6769V/CB)  
**Platform:** Android 15 (API 35, FCM `202404`, GKI Linux `6.6.66-android15-8`, Virtual A/B slot `_b`)  
**Recovery Base:** TWRP 14.1 (`AP2A.240905.003`, `vendor_boot` v4)

---

## 1. Hardware & Partition Architecture

All hardware, partition, and boot parameters in this tree are derived directly from the 6-Gate Forensic Digital Twin captured from the live rooted slot `_b` runtime and extracted GPT images:

* **SoC & Kernel:** MediaTek MT6768 (`arm64-v8a`), GKI Linux `6.6.66-android15-8-g9b6ad5b4b813-ab13433063-4k`. The kernel (`boot_b`) and generic first-stage ramdisk (`init_boot_b`) remain untouched; TWRP is delivered exclusively inside `vendor_boot_b` (`67,108,864` bytes).
* **Storage & Virtual A/B:** 64 GB eMMC (`62,537,072,640` user bytes, 49 GPT partitions). `super` (`9,663,676,416` bytes, group `main` = `9,661,579,264` bytes) holds 7 EROFS logical partitions: `system`, `system_ext`, `vendor`, `product`, `vendor_dlkm`, `odm_dlkm`, `system_dlkm`.
* **Userdata Encryption:** `/metadata` (`mmcblk0p12`, F2FS) stores `metadata_encryption` keys; `/data` (`mmcblk0p46`, F2FS `inlinecrypt`) uses `fileencryption=aes-256-xts:aes-256-cts:v2` mapped through `dm-default-key` at `/dev/block/mapper/userdata`.
* **Display, Backlight & Touch:** ST7102 `480×640` MIPI-DSI TFT (`card0-DSI-1`, density `180`), Awinic AW91xxx LED/backlight (`/sys/class/leds/lcd-backlight/brightness`, max `255`), Sitronix TDDI capacitive touch (`sttddi.ko` on `I2C-0 @ 0x55`, `sitronix_ts_i2c` → `/dev/input/event2`).
* **Reboot-Mode Hardware:** `toprgu@10007000/reboot-mode` (`syscon-reboot-mode`) writes `mode-recovery = 0x02` and `mode-bootloader = 0x03` to TOPRGU offset `0x24`, enabling button-free recovery and fastboot transitions on this crown-only wearable.

---

## 2. `vendor_boot` v4 Dual-Fragment Design

`vendor_boot` v4 carries two legacy-LZ4 (`0x184c2102`) CPIO ramdisk fragments plus the MT6768 DTB (`148,134` bytes) and an AVB 2.0 SHA-256 hash footer:

1. **Fragment 0 (`type=1`, `name=""` — Platform Ramdisk):** Shared by normal Android 15 boot and recovery boot. Preserves all 149 byte-exact stock `.ko` modules (unstripped via `BOARD_DO_NOT_STRIP_VENDOR_RAMDISK_MODULES := true`), `first_stage_ramdisk/fstab.mt6768`, and exact `modules.load` (137), `modules.load.recovery` (143), `modules.dep`, `modules.softdep`, and `modules.alias`. This guarantees normal Android 15 boots identically to stock.
2. **Fragment 1 (`type=2`, `name="recovery"` — TWRP 14.1 Ramdisk):** Loaded by LK/init only when `androidboot.force_normal_boot=1` is absent. Houses TWRP `recovery`, `servicemanager`, `keystore2`, isolated slot `_b` crypto/boot/health HALs, `sttddi.ko`, VINTF manifests, and scalable `portrait_mdpi` UI.

---

## 3. Android 15 Cryptographic Isolation (`ld.config.txt` & Gatekeeper V1 AIDL)

Because the build platform is Android 14 (API 34) while the target device runs Android 15 (API 35) with KeyMint V3 and Gatekeeper V1 AIDL:

* **Isolated Linker Namespace (`/system/etc/ld.config.txt`):** `android.hardware.security.keymint-service` and `android.hardware.gatekeeper.libSoftGatekeeper` are staged under `/system/bin/hw/crypto/` and bound to an isolated `[crypto]` namespace searching `/system/lib64/mt6768/vendor` with a controlled link to `[system]` (`/system/lib64/mt6768/system:/system/lib64`) for `libbinder_ndk.so`, `liblog.so`, `libvndksupport.so`, and Bionic (`libc/libm/libdl`).
* **KeyMint Version Binding (`keymint.prop`):** `BOARD_RECOVERY_IMAGE_PREPARE` strips Android 14's `ro.build.version.release`, `ro.build.version.security_patch`, and `ro.vendor.build.security_patch` from recovery's `prop.default` and appends `15` / `2026-08-05` so Soft KeyMint matches the installed Android 15 keystore tags without altering the Android 14 build SDK.
* **`libvold` Gatekeeper V1 AIDL & Data Backup/Restore Fix (`patches/0001-system-vold-gatekeeper-v1-aidl.patch`):** Replaces the legacy HIDL `gatekeeper@1.0` verify path in `system/vold/Decrypt.cpp` with the AIDL `android.hardware.gatekeeper.IGatekeeper/default` verify + `IKeystoreAuthorization::addAuthToken()` contract (cleansing password tokens with `OPENSSL_cleanse()`), and skips the redundant `/data/data` → `/data/user/0` bind mount in `system/vold/FsCrypt.cpp` inside recovery so `Data` backups do not archive app data twice and `Data` restores succeed cleanly (Android's own `vold` recreates the bind mount on normal boot).
* **`vold` Diagnostic Logging (`patches/0002-bootable-recovery-twrp14-1-fixes.patch`):** Calls `android::base::SetLogger(android::base::StderrLogger)` in `bootable/recovery/twrp.cpp` so `vold` `LOG()` messages are captured directly in `/tmp/recovery.log`.

---

## 4. Empirical Bring-Up Fault-Resolution Record

Every fault encountered during source compilation and live hardware bring-up was isolated to its root cause and resolved cleanly:

1. **Upstream `twrp-14.1` `libtar` & FDE Compilation Errors (`0002-bootable-recovery-twrp14-1-fixes.patch`):**
   * `bootable/recovery/libtar` referenced non-existent unified `fscrypt_policy` helpers and removed `-ndk_platform` libraries, and omitted `libasync_safe`, `libboot_control_client`, and `libsysutils` required by static `libvold`. Aligned `libtar` to `system/vold/fscrypt_policy.h` (`struct fscrypt_policy_v2`), fixed the `USER_*_FSCRYPT_POLICY` prefix check and `lookup_ref_tar(descriptor, ...)` argument, and added the missing link libraries.
   * Removed dead Android 12/13 FDE `cryptfs_*` calls in `partitionmanager.cpp` and `partition.cpp`, replacing `delete_crypto_blk_dev("userdata")` with `android::dm::DeviceMapper::Instance().DeleteDeviceIfExists("userdata")` via `libdm`.
2. **Ramdisk Packing `root/vendor` Symlink Conflict:**
   * Without `TARGET_COPY_OUT_VENDOR := vendor`, `system/core/rootdir` created `root/vendor -> /system/vendor`, colliding with `recovery/root/vendor/` during `rsync`. Setting `TARGET_COPY_OUT_VENDOR := vendor` creates `/vendor` as a real directory without triggering a `vendor.img` build.
3. **Pre-Flash ELF Closure Audit (`TARGET_RECOVERY_DEVICE_MODULES`):**
   * Transitive `readelf -d` auditing across all 52 `/system/bin` ELFs caught 5 runtime libraries (`libresetprop`, `android.security.aaid_aidl-cpp`, `android.hardware.security.rkp-V3-ndk`, `android.hardware.confirmationui-V1-ndk`, `android.system.suspend-V1-ndk`) plus `android.hardware.boot-V1-ndk`, `libboot_control_client`, and `libsysutils` missing from `recovery/root/system/lib64/`. Adding them achieved `0` missing `DT_NEEDED` across all 52 ELFs (now enforced permanently by Gate 7 of `verify_vendor_boot.py`).
4. **Recovery SELinux & `servicemanager` Bootstrap Linker:**
   * Stock recovery SELinux enforced `u:r:recovery:s0`, blocking `/dev/dri/card0`, backlight, `sttddi.ko`, and `ro.twrp.*` properties. Added recovery-only `sepolicy/recovery.te` (`recovery_only` + `userdebug_or_eng` permissive `recovery` & `init`), leaving normal Android SELinux and `BOARD_KERNEL_CMDLINE` untouched.
   * `/system/bin/servicemanager` declared `PT_INTERP = /system/bin/bootstrap/linker64`; added `/system/bin/bootstrap/linker64 -> /system/bin/linker64` in `BOARD_RECOVERY_IMAGE_PREPARE`.
5. **`minuitwrp` DRM Buffer `SIGSEGV` (`DRM_FORMAT_RGB565` vs `BGRA_8888`):**
   * With `TARGET_RECOVERY_PIXEL_FORMAT` unset, `graphics_drm.cpp` allocated a 16-bit `DRM_FORMAT_RGB565` dumb buffer (614 KB) while exposing a 32-bit `GGL_PIXEL_FORMAT_BGRA_8888` surface (1.2 MB), faulting on frame 1. Setting `TARGET_RECOVERY_PIXEL_FORMAT := RGBX_8888` (`DRM_FORMAT_XBGR8888` + `GGL_PIXEL_FORMAT_RGBA_8888`) and including `vendor/twrp/config/BoardConfigSoong.mk` resolved the crash cleanly.
6. **`SYST` (`0x53595354`) vs `RECO` (`0x5245434f`) Binder Header Mismatch:**
   * `vendor.boot-default` and `vendor.health-default` initially loaded stock recovery's `libbinder.so` (`RECO`), causing `servicemanager` (`SYST`) to reject `addService` (`-129`) and blocking `recovery` in `BootControlClient::WaitForService()`. Prepending `/system/lib64/mt6768/system` in their `LD_LIBRARY_PATH` aligned both services to `SYST` `libbinder.so`, immediately unblocking boot and enabling full FBE decryption.
7. **Touchscreen Probe Race & `minuitwrp/events.cpp` MT Release Bug:**
   * `sttddi.ko` takes ~384 ms to probe `sitronix_ts_i2c` (`/dev/input/event2`). Adding `wait /dev/input/event2 3` after `insmod /lib/modules/sttddi.ko` in `init.recovery.mt6768.rc` ensures `event2` exists before `recovery` scans `/dev/input/`.
   * Live `getevent -lt` capture revealed that `sitronix_ts_i2c` emits `ABS_MT_TRACKING_ID -1` followed by `ABS_MT_TOUCH_MAJOR 0` and `ABS_MT_PRESSURE 0` in the same `SYN_REPORT` frame. In upstream `minuitwrp/events.cpp`, the latter two overwrote `touchReleaseOnNextSynReport` from `2` to `1`, causing `SYN_REPORT` to drop every `TOUCH_RELEASE`. Guarding those assignments (`if (touchReleaseOnNextSynReport != 2)`) restored 100% responsive taps and swipes.

---

## 5. Verification Gates (`verify_vendor_boot.py`)

Every built `vendor_boot.img` is validated against 7 automated gates before release:
1. `vendor_boot` v4 header, load addresses, cmdline, fragment table, byte-exact DTB, and AVB `sha256` footer.
2. Platform fragment (`vendor_ramdisk00`): legacy LZ4, byte-exact `fstab.mt6768`, 149 `.ko` modules, `modules.load`, `modules.load.recovery`, `modules.dep`, `modules.softdep`, `modules.alias`.
3. Recovery fragment (`vendor_ramdisk01`): legacy LZ4, byte-exact overlay files, `recovery.fstab`, and `/system/bin/bootstrap/linker64` symlink.
4. Three unique KeyMint properties in `prop.default`.
5. VINTF framework/device manifest schema & types, 6 device fragments, `keystore2` fragment, and exact service declarations/start requests.
6. `libminuitwrp.so` DRM + `DRM_FORMAT_XBGR8888` markers and scalable `portrait_mdpi` XML.
7. Full transitive ELF `DT_NEEDED` closure across every `/system/bin/*` ELF (`0` unresolved libraries).
