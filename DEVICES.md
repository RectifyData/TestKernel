# Translator-only device catalog

50 candidate devices mapped to 15 source repositories (14 public LineageOS kernel families and the existing A20s tree). Public family default branches expose the required legacy trap and FPSIMD declarations. This catalog is exclusively for MOPS/SVE/SVE2 translator source selection. It does not define KernelSU Next compatibility, versions or device eligibility. This is not a device build or boot certification. Device mappings are starting points; the actual dump must resolve to an exact source commit. No device-specific source or boot image is downloaded by model alone.

Name the dump branch `codename`, `device/codename`, or `dump/codename`. Optional `device.json` can specify `device` and override `source_repo` for a custom kernel. The translator workflow checks the kernel series, exact commit and configuration. KernelSU Next is resolved independently from the detected kernel version, not the catalog; its own integration requirements still apply. Stock builds without embedded source identifiers require explicit source metadata.

| Device | Codename | Kernel family | Source |
|---|---|---|---|
| Samsung Galaxy A20s | `a20s` | 4.9 | [test](https://github.com/RectifyData/test) |
| Samsung Galaxy S10e (Exynos) | `beyond0lte` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy S10 (Exynos) | `beyond1lte` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy S10+ (Exynos) | `beyond2lte` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy S10 5G (Exynos) | `beyondx` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy Note10 (Exynos) | `d1` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy Note10+ (Exynos) | `d2s` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy Note10+ 5G (Exynos) | `d2x` | 4.14 | [android_kernel_samsung_exynos9820](https://github.com/LineageOS/android_kernel_samsung_exynos9820) |
| Samsung Galaxy A51 4G | `a51` | 4.14 | [android_kernel_samsung_universal9611](https://github.com/LineageOS/android_kernel_samsung_universal9611) |
| Samsung Galaxy M31 | `m31` | 4.14 | [android_kernel_samsung_universal9611](https://github.com/LineageOS/android_kernel_samsung_universal9611) |
| Samsung Galaxy M21 | `m21` | 4.14 | [android_kernel_samsung_universal9611](https://github.com/LineageOS/android_kernel_samsung_universal9611) |
| POCO F1 | `beryllium` | 4.9 | [android_kernel_xiaomi_sdm845](https://github.com/LineageOS/android_kernel_xiaomi_sdm845) |
| Xiaomi Mi 8 | `dipper` | 4.9 | [android_kernel_xiaomi_sdm845](https://github.com/LineageOS/android_kernel_xiaomi_sdm845) |
| Xiaomi Mi 8 Pro | `equuleus` | 4.9 | [android_kernel_xiaomi_sdm845](https://github.com/LineageOS/android_kernel_xiaomi_sdm845) |
| Xiaomi Mi MIX 3 | `perseus` | 4.9 | [android_kernel_xiaomi_sdm845](https://github.com/LineageOS/android_kernel_xiaomi_sdm845) |
| Xiaomi Mi MIX 2S | `polaris` | 4.9 | [android_kernel_xiaomi_sdm845](https://github.com/LineageOS/android_kernel_xiaomi_sdm845) |
| OnePlus 6 | `enchilada` | 4.9 | [android_kernel_oneplus_sdm845](https://github.com/LineageOS/android_kernel_oneplus_sdm845) |
| OnePlus 6T | `fajita` | 4.9 | [android_kernel_oneplus_sdm845](https://github.com/LineageOS/android_kernel_oneplus_sdm845) |
| Google Pixel 3 | `blueline` | 4.9 | [android_kernel_google_msm-4.9](https://github.com/LineageOS/android_kernel_google_msm-4.9) |
| Google Pixel 3 XL | `crosshatch` | 4.9 | [android_kernel_google_msm-4.9](https://github.com/LineageOS/android_kernel_google_msm-4.9) |
| Google Pixel 3a | `sargo` | 4.9 | [android_kernel_google_msm-4.9](https://github.com/LineageOS/android_kernel_google_msm-4.9) |
| Google Pixel 3a XL | `bonito` | 4.9 | [android_kernel_google_msm-4.9](https://github.com/LineageOS/android_kernel_google_msm-4.9) |
| Google Pixel 4 | `flame` | 4.14 | [android_kernel_google_msm-4.14](https://github.com/LineageOS/android_kernel_google_msm-4.14) |
| Google Pixel 4 XL | `coral` | 4.14 | [android_kernel_google_msm-4.14](https://github.com/LineageOS/android_kernel_google_msm-4.14) |
| Google Pixel 4a | `sunfish` | 4.14 | [android_kernel_google_msm-4.14](https://github.com/LineageOS/android_kernel_google_msm-4.14) |
| Xiaomi Mi 9 | `cepheus` | 4.14 | [android_kernel_xiaomi_sm8150](https://github.com/LineageOS/android_kernel_xiaomi_sm8150) |
| Xiaomi Mi 9T Pro / Redmi K20 Pro | `raphael` | 4.14 | [android_kernel_xiaomi_sm8150](https://github.com/LineageOS/android_kernel_xiaomi_sm8150) |
| Xiaomi Mi MIX 3 5G | `andromeda` | 4.14 | [android_kernel_xiaomi_sm8150](https://github.com/LineageOS/android_kernel_xiaomi_sm8150) |
| OnePlus 7 Pro | `guacamole` | 4.14 | [android_kernel_oneplus_sm8150](https://github.com/LineageOS/android_kernel_oneplus_sm8150) |
| OnePlus 7 | `guacamoleb` | 4.14 | [android_kernel_oneplus_sm8150](https://github.com/LineageOS/android_kernel_oneplus_sm8150) |
| OnePlus 7T Pro | `hotdog` | 4.14 | [android_kernel_oneplus_sm8150](https://github.com/LineageOS/android_kernel_oneplus_sm8150) |
| OnePlus 7T | `hotdogb` | 4.14 | [android_kernel_oneplus_sm8150](https://github.com/LineageOS/android_kernel_oneplus_sm8150) |
| OnePlus 7T Pro 5G McLaren | `hotdogg` | 4.14 | [android_kernel_oneplus_sm8150](https://github.com/LineageOS/android_kernel_oneplus_sm8150) |
| Redmi Note 9S | `curtana` | 4.14 | [android_kernel_xiaomi_sm6250](https://github.com/LineageOS/android_kernel_xiaomi_sm6250) |
| Redmi Note 9 Pro (global) | `joyeuse` | 4.14 | [android_kernel_xiaomi_sm6250](https://github.com/LineageOS/android_kernel_xiaomi_sm6250) |
| Redmi Note 9 Pro Max | `excalibur` | 4.14 | [android_kernel_xiaomi_sm6250](https://github.com/LineageOS/android_kernel_xiaomi_sm6250) |
| POCO M2 Pro | `gram` | 4.14 | [android_kernel_xiaomi_sm6250](https://github.com/LineageOS/android_kernel_xiaomi_sm6250) |
| Sony Xperia XZ2 | `akari` | 4.9 | [android_kernel_sony_sdm845](https://github.com/LineageOS/android_kernel_sony_sdm845) |
| Sony Xperia XZ2 Compact | `apollo` | 4.9 | [android_kernel_sony_sdm845](https://github.com/LineageOS/android_kernel_sony_sdm845) |
| Sony Xperia XZ2 Premium | `aurora` | 4.9 | [android_kernel_sony_sdm845](https://github.com/LineageOS/android_kernel_sony_sdm845) |
| ASUS ZenFone 5Z | `z01r` | 4.9 | [android_kernel_asus_sdm845](https://github.com/LineageOS/android_kernel_asus_sdm845) |
| ASUS ROG Phone | `z01qd` | 4.9 | [android_kernel_asus_sdm845](https://github.com/LineageOS/android_kernel_asus_sdm845) |
| ASUS ZenFone 6 | `i01wd` | 4.14 | [android_kernel_asus_sm8150](https://github.com/LineageOS/android_kernel_asus_sm8150) |
| ASUS ROG Phone II | `i001d` | 4.14 | [android_kernel_asus_sm8150](https://github.com/LineageOS/android_kernel_asus_sm8150) |
| LG G7 ThinQ | `judyln` | 4.9 | [android_kernel_lge_sdm845](https://github.com/LineageOS/android_kernel_lge_sdm845) |
| LG V40 ThinQ | `judypn` | 4.9 | [android_kernel_lge_sdm845](https://github.com/LineageOS/android_kernel_lge_sdm845) |
| LG V35 ThinQ | `judypr` | 4.9 | [android_kernel_lge_sdm845](https://github.com/LineageOS/android_kernel_lge_sdm845) |
| LG G8 ThinQ | `alphalm` | 4.14 | [android_kernel_lge_sm8150](https://github.com/LineageOS/android_kernel_lge_sm8150) |
| LG G8s ThinQ | `betalm` | 4.14 | [android_kernel_lge_sm8150](https://github.com/LineageOS/android_kernel_lge_sm8150) |
| LG G8X ThinQ | `flashlmdd` | 4.14 | [android_kernel_lge_sm8150](https://github.com/LineageOS/android_kernel_lge_sm8150) |
