#!/usr/bin/env python3
"""Static regression checks for the A20s MDSS non-linear brightness map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
FB = (ROOT / "drivers/video/fbdev/msm/mdss_fb.c").read_text(encoding="utf-8")
PANEL = (ROOT / "drivers/video/fbdev/msm/mdss_dsi_panel.c").read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


def section(source, start, end):
    begin = source.find(start)
    require(begin >= 0, f"missing source section: {start}")
    finish = source.find(end, begin + len(start))
    require(finish >= 0, f"missing end marker after: {start}")
    return source[begin:finish]


forward = section(FB, "static u32 mdss_fb_brightness_to_bl_level",
                  "static u32 mdss_fb_bl_level_to_brightness")
require("pinfo->brightness_max" in forward and "pinfo->bl_max" in forward,
        "Forward conversion must validate panel ranges")
require("pinfo->blmap_size > 0" in forward and "map_size - 1" in forward and
        "map_index = min_t(u32, map_index, map_size - 1)" in forward,
        "Forward conversion must scale and bound indices for any map size")
require("div_u64" in forward and "pinfo->blmap[map_index]" in forward and
        "clamp_t(s64" in forward,
        "Forward conversion must use a bounded, clamped lookup")
require("if (!brightness)" in forward and "if (!bl_level)" in forward,
        "Forward conversion must preserve zero and the visible non-zero minimum")

inverse = section(FB, "static u32 mdss_fb_bl_level_to_brightness",
                  "static int lcd_backlight_registered")
require("pinfo->blmap[i]" in inverse and "best_delta" in inverse and
        "best_index" in inverse,
        "Inverse conversion must search the non-linear map")
require("div_u64" in inverse and "map_size - 1" in inverse,
        "Inverse conversion must scale the nearest map index back to brightness")
require("MDSS_BL_TO_BRIGHT" in inverse,
        "Inverse conversion must preserve the linear fallback")

setter = section(FB, "static void mdss_fb_set_bl_brightness",
                 "static enum led_brightness mdss_fb_get_bl_brightness")
getter = section(FB, "static enum led_brightness mdss_fb_get_bl_brightness",
                 "static struct led_classdev backlight_led")
backlight_core = section(FB, "void mdss_fb_set_backlight",
                         "void mdss_fb_update_backlight")
require("mdss_fb_brightness_to_bl_level" in setter,
        "LED brightness setter must use the shared forward map")
require("mdss_fb_bl_level_to_brightness" in getter,
        "LED brightness getter must invert the same non-linear map")
require("if (!IS_CALIB_MODE_BL(mfd))" in setter and
        "mfd->ext_bl_ctrl" not in setter and
        "mdss_fb_set_backlight(mfd, bl_lvl)" in setter,
        "Framework brightness writes must not be dropped while Adaptive Display is active")
require("(*mfd->mdp.ad_calc_bl)(mfd, temp, &temp" in backlight_core,
        "Adaptive Display attenuation must remain in the normal MDSS backlight path")

registration = section(FB, "Android exposes a single lcd-backlight control.",
                       "mdss_fb_init_panel_modes")
require("mfd->panel.type != WRITEBACK_PANEL" in registration and
        "led_classdev_register(&pdev->dev, &backlight_led)" in registration,
        "The global Android backlight must bind to a physical panel, not an earlier writeback framebuffer")

probe_pos = FB.find("static int mdss_fb_probe")
require(probe_pos >= 0 and
        "mdss_fb_brightness_to_bl_level" in FB[probe_pos:probe_pos + 5000],
        "Probe's initial panel value must match the registered LED brightness")
commit_pos = FB.find("if (commit_v1->flags & MDP_COMMIT_UPDATE_BRIGHTNESS)")
require(commit_pos >= 0 and
        "mdss_fb_brightness_to_bl_level" in FB[commit_pos:commit_pos + 300],
        "MDP atomic brightness updates must use the same map")
require('"ss,blmap-size"' in PANEL and '"ss,blmap"' in PANEL,
        "Panel DT lookup-table parsing must remain intact")


def forward_index(brightness, brightness_max, map_size):
    brightness = min(brightness, brightness_max)
    return (brightness * (map_size - 1) + brightness_max // 2) // brightness_max


def inverse_index(index, brightness_max, map_size):
    if map_size == 1:
        return 1
    return (index * brightness_max + (map_size - 1) // 2) // (map_size - 1)


for maximum, size in ((255, 256), (4095, 64), (100, 7), (255, 1)):
    indices = [forward_index(level, maximum, size) for level in range(maximum + 1)]
    require(indices[0] == 0 and indices[-1] == size - 1,
            f"Map endpoints must match for max={maximum}, size={size}")
    require(all(0 <= index < size for index in indices),
            f"Forward index must remain bounded for max={maximum}, size={size}")
    for index in range(1, size):
        recovered = inverse_index(index, maximum, size)
        require(0 < recovered <= maximum,
                f"Inverse map index {index} must recover a visible brightness")

print("PASS: bounded lookup indexing for full and reduced map sizes")
print("PASS: map-aware inverse lookup and linear fallback")
print("PASS: setter/getter/probe/MDP commit share conversion helpers")
