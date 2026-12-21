$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/vabc_features.mk)
$(call inherit-product, vendor/twrp/config/common.mk)
$(call inherit-product, device/lokmat/YZL_C30_TFT_JL/device.mk)

PRODUCT_NAME := twrp_YZL_C30_TFT_JL
PRODUCT_DEVICE := YZL_C30_TFT_JL
PRODUCT_BRAND := alps
PRODUCT_MANUFACTURER := alps
PRODUCT_MODEL := APPLLP 9 MAX
