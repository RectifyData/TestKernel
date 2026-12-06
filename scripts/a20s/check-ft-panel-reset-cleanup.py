#!/usr/bin/env python3
"""Guard panel reset GPIO ownership and rollback on DSI error paths."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
panel = (ROOT / "drivers/video/fbdev/msm/mdss_dsi_panel.c").read_text(
    encoding="utf-8"
)
core = (ROOT / "drivers/video/fbdev/msm/mdss_dsi.c").read_text(
    encoding="utf-8"
)
header = (ROOT / "drivers/video/fbdev/msm/mdss_dsi.h").read_text(
    encoding="utf-8"
)


def between(source, start, end):
    first = source.find(start)
    if first < 0:
        raise SystemExit("FAIL: cannot locate " + start)
    last = source.find(end, first + len(start))
    if last < 0:
        raise SystemExit("FAIL: cannot locate boundary after " + start)
    return source[first:last]


def function_before_marker(source, start, marker):
    first = source.find(start)
    if first < 0:
        raise SystemExit("FAIL: cannot locate " + start)
    marker_pos = source.find(marker, first + len(start))
    if marker_pos < 0:
        raise SystemExit("FAIL: cannot locate function marker after " + start)
    close = source.rfind("\n}", first, marker_pos)
    if close < 0:
        raise SystemExit("FAIL: cannot locate closing brace before " + marker)
    return source[first:close + 2]


ft = function_before_marker(
    panel,
    "int mdss_dsi_ft_panel_reset(",
    "//-bug 600732, wangcong.wt, modify, 2020/11/11, Modify ft8006p",
)
generic = function_before_marker(
    panel,
    "int mdss_dsi_panel_reset(",
    "//+bug 600732, wangcong.wt, modify, 2020/11/11, Modify ft8006p",
)


request = between(
    panel,
    "static int mdss_dsi_request_gpios(",
    "int mdss_dsi_panel_reset(",
)
release = between(
    panel,
    "static void mdss_dsi_release_panel_gpios(",
    "static int mdss_dsi_request_gpios(",
)
vdd_on = between(
    panel,
    "int mdss_dsi_panel_vdd_gpio_on(",
    "int mdss_dsi_panel_vdd_gpio_off(",
)
vdd_off = between(
    panel,
    "int mdss_dsi_panel_vdd_gpio_off(",
    "static void mdss_dsi_release_panel_gpios(",
)
power_off = between(
    core,
    "static int mdss_dsi_panel_power_off(",
    "static int mdss_dsi_panel_power_on(",
)
power_on = between(
    core,
    "static int mdss_dsi_panel_power_on(",
    "static int mdss_dsi_panel_power_lp(",
)

checks = {
    # FT8006P reset ownership.
    "FT reset tracks display GPIO ownership": "rst_gpio_requested = true;" in ft,
    "FT reset tracks touch GPIO ownership": "tp_rst_gpio_requested = true;" in ft,
    "FT enable failures converge on cleanup": "goto enable_error;" in ft,
    "FT enable cleanup releases touch reset": re.search(
        r"enable_error:.*?if \(tp_rst_gpio_requested\).*?gpio_free\(ctrl_pdata->wt_tp_rst_gpio\)",
        ft, re.S) is not None,
    "FT enable cleanup releases display reset": re.search(
        r"enable_error:.*?if \(rst_gpio_requested\).*?gpio_free\(ctrl_pdata->rst_gpio\)",
        ft, re.S) is not None,
    "FT disable failures converge on cleanup": "goto disable_error;" in ft,
    "FT disable cleanup releases display reset": re.search(
        r"disable_error:.*?gpio_free\(ctrl_pdata->rst_gpio\)",
        ft, re.S) is not None,
    "FT successful enable retains display reset ownership": re.search(
        r"/\* Keep the display reset GPIO requested while the panel is on\. \*/\s*return 0;",
        ft) is not None,

    # Generic panel reset ownership and error unwind.
    "controller tracks panel GPIO ownership": (
        "bool panel_reset_gpios_requested;" in header
        and "bool intf_mux_gpio_requested;" in header
    ),
    "external supply request is tracked": (
        "ctrl_pdata->vdd_ext_gpio_requested = true;" in request
    ),
    "already-owned VDD GPIO is not requested twice": (
        "!ctrl_pdata->vdd_ext_gpio_requested" in request
    ),
    "request unwind has a single VDD error label": (
        request.count("vdd_en_gpio_err:") == 1
    ),
    "successful request records complete GPIO ownership": (
        "ctrl_pdata->panel_reset_gpios_requested = true;" in request
    ),
    "generic reset request failures roll back VDD": (
        "mdss_dsi_panel_vdd_gpio_off(ctrl_pdata, true);" in generic
    ),
    "generic reset direction failures use a cleanup label": (
        "goto enable_error;" in generic and "enable_error:" in generic
    ),
    "generic reset error cleanup releases acquired GPIOs": (
        "mdss_dsi_release_panel_gpios(ctrl_pdata, true);" in generic
    ),
    "generic cleanup releases backlight, display and reset GPIOs": all(
        token in release for token in (
            "gpio_free(ctrl_pdata->bklt_en_gpio)",
            "gpio_free(ctrl_pdata->disp_en_gpio)",
            "gpio_free(ctrl_pdata->rst_gpio)",
        )
    ),
    "generic cleanup releases mode GPIO": (
        "gpio_free(ctrl_pdata->mode_gpio)" in release
    ),
    "generic cleanup powers down and releases VDD safely": (
        "mdss_dsi_panel_vdd_gpio_off(ctrl_pdata, true)" in release
        and "ctrl_pdata->panel_reset_gpios_requested = false;" in release
    ),
    "generic disable is guarded by successful ownership": (
        "if (ctrl_pdata->panel_reset_gpios_requested)" in generic
    ),
    "external mux errors release their request": (
        "ctrl_pdata->intf_mux_gpio_requested = false;" in generic
        and "gpio_free(ctrl_pdata->intf_mux_gpio);" in generic
    ),
    "VDD enable requests ownership before driving the line": (
        "if (!ctrl_pdata->vdd_ext_gpio_requested)" in vdd_on
        and vdd_on.find("gpio_request(") < vdd_on.find("gpio_direction_output(")
        and "ctrl_pdata->vdd_ext_gpio_requested = true;" in vdd_on
    ),
    "VDD enable is idempotent across resume": (
        "if (!ctrl_pdata->vdd_ext_gpio_requested)" in vdd_on
    ),
    "shared VDD helper drives low before release": (
        "gpio_direction_output(ctrl_pdata->vdd_ext_gpio, 0)" in vdd_off
        and "gpio_free(ctrl_pdata->vdd_ext_gpio);" in vdd_off
        and "ctrl_pdata->vdd_ext_gpio_requested = false;" in vdd_off
    ),

    # Full power transition rollback.
    "power-off drives VDD low but retains GPIO ownership": (
        "vdd_rc = mdss_dsi_panel_vdd_gpio_off(ctrl_pdata, false);" in power_off
        and "mdss_dsi_panel_vdd_gpio_off(ctrl_pdata, true);" not in power_off
    ),
    "power-on requests VDD before enabling regulators": (
        "mdss_dsi_panel_vdd_gpio_on(ctrl_pdata)" in power_on
        and power_on.find("mdss_dsi_panel_vdd_gpio_on(ctrl_pdata)")
        < power_on.find("msm_mdss_enable_vreg(")
    ),
    "power-off preserves VDD shutdown failures": (
        "ret = vdd_rc;" in power_off
    ),
    "power-on returns a real VDD setup error before enabling regulators": (
        "failed to enable external panel supply" in power_on
        and "mdss_dsi_panel_vdd_gpio_on(ctrl_pdata)" in power_on
        and power_on.find("mdss_dsi_panel_vdd_gpio_on(ctrl_pdata)")
        < power_on.find("msm_mdss_enable_vreg(")
        and "return ret;" in power_on
    ),
    "power-on failure drives VDD low without dropping ownership": (
        "mdss_dsi_panel_vdd_gpio_off(ctrl_pdata, false);" in power_on
    ),
    "power-on failure rolls back panel regulators": (
        "failed to roll back panel regulators" in power_on
        and "ctrl_pdata->panel_power_data.num_vreg, 0);" in power_on
    ),
}

for label, ok in checks.items():
    print(("PASS: " if ok else "FAIL: ") + label)
if not all(checks.values()):
    raise SystemExit(1)
print("MDSS panel GPIO lifecycle regression checks passed.")
