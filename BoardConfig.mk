DEVICE_PATH := device/lokmat/YZL_C30_TFT_JL
TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-a
TARGET_CPU_VARIANT := generic
TARGET_CPU_ABI := arm64-v8a
TARGET_BOARD_PLATFORM := mt6768
BOARD_SHIPPING_API_LEVEL := 30
# The live product launched on API 35, outside this API 34 build platform.
PRODUCT_FULL_TREBLE_OVERRIDE := true
TARGET_SCREEN_WIDTH := 480
TARGET_SCREEN_HEIGHT := 640
TARGET_SCREEN_DENSITY := 180

# The running kernel and generic ramdisk stay in boot and init_boot.
TARGET_NO_KERNEL := true
BOARD_BOOT_HEADER_VERSION := 4
BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT := true
BOARD_INCLUDE_RECOVERY_RAMDISK_IN_VENDOR_BOOT := true
BOARD_RAMDISK_USE_LZ4 := true

# Keep the full module set. Normal boot and recovery have different load orders.
BOARD_DO_NOT_STRIP_VENDOR_RAMDISK_MODULES := true
BOARD_VENDOR_RAMDISK_KERNEL_MODULES := $(wildcard $(DEVICE_PATH)/vendor_ramdisk/lib/modules/*.ko)
BOARD_VENDOR_RAMDISK_KERNEL_MODULES_LOAD := $(shell cat $(DEVICE_PATH)/vendor_ramdisk/lib/modules/modules.load)
BOARD_VENDOR_RAMDISK_RECOVERY_KERNEL_MODULES_LOAD := $(shell cat $(DEVICE_PATH)/vendor_ramdisk/lib/modules/modules.load.recovery)

BOARD_INCLUDE_DTB_IN_BOOTIMG := true
BOARD_PREBUILT_DTBIMAGE_DIR := $(DEVICE_PATH)/dtb
BOARD_KERNEL_BASE := 0x00000000
BOARD_KERNEL_PAGESIZE := 4096
BOARD_KERNEL_CMDLINE := bootopt=64S3,32N2,64N2
BOARD_MKBOOTIMG_ARGS := --header_version 4 --kernel_offset 0x40080000 \
    --ramdisk_offset 0x47c80000 --tags_offset 0x4bc80000 --dtb_offset 0x4bc80000
BOARD_AVB_ENABLE := true
BOARD_AVB_VENDOR_BOOT_ADD_HASH_FOOTER_ARGS := --hash_algorithm sha256

AB_OTA_UPDATER := true
AB_OTA_PARTITIONS := vendor_boot
BOARD_SUPER_PARTITION_SIZE := 9663676416
BOARD_SUPER_PARTITION_GROUPS := main
BOARD_MAIN_SIZE := 9661579264
BOARD_MAIN_PARTITION_LIST := system system_ext vendor product vendor_dlkm odm_dlkm system_dlkm
TARGET_COPY_OUT_VENDOR := vendor
BOARD_USES_METADATA_PARTITION := true
TARGET_USERIMAGES_USE_F2FS := true
TARGET_RECOVERY_FSTAB := $(DEVICE_PATH)/recovery.fstab

TW_THEME := portrait_mdpi
TARGET_RECOVERY_PIXEL_FORMAT := RGBX_8888
SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy
TW_BRIGHTNESS_PATH := /sys/class/leds/lcd-backlight/brightness
TW_MAX_BRIGHTNESS := 255
TW_INCLUDE_CRYPTO := true
TW_SKIP_ADDITIONAL_FSTAB := true
TW_EXCLUDE_DEFAULT_USB_INIT := true
# Interfaces used by this checkout's libvold, libtar, keystore2, and recovery ELFs.
TARGET_RECOVERY_DEVICE_MODULES += android.hardware.gatekeeper-V1-ndk \
    android.hardware.security.keymint-V3-ndk android.system.keystore2-V4-ndk \
    android.hardware.boot-V1-ndk libboot_control_client libsysutils \
    libresetprop android.security.aaid_aidl-cpp \
    android.hardware.security.rkp-V3-ndk android.hardware.confirmationui-V1-ndk \
    android.system.suspend-V1-ndk
TW_RECOVERY_ADDITIONAL_RELINK_LIBRARY_FILES = $(foreach module,$(TARGET_RECOVERY_DEVICE_MODULES),$(TARGET_OUT_SHARED_LIBRARIES)/$(module).so)

# Soft KeyMint consumes the installed system and vendor version tags at startup.
# Scope them to recovery's prop.default. The compiler and SDK remain Android 14.
BOARD_RECOVERY_IMAGE_PREPARE = mkdir -p $(TARGET_RECOVERY_ROOT_OUT)/system/bin/bootstrap && \
    ln -sf /system/bin/linker64 $(TARGET_RECOVERY_ROOT_OUT)/system/bin/bootstrap/linker64 && \
    sed -i \
    -e '/^ro\.build\.version\.release=/d' \
    -e '/^ro\.build\.version\.security_patch=/d' \
    -e '/^ro\.vendor\.build\.security_patch=/d' \
    $(TARGET_RECOVERY_ROOT_OUT)/prop.default && \
    cat $(DEVICE_PATH)/keymint.prop >> $(TARGET_RECOVERY_ROOT_OUT)/prop.default

include vendor/twrp/config/BoardConfigSoong.mk
