#!/usr/bin/env python3
"""Guard FT8006P DSI/touch reset GPIO ownership on all error paths."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / "drivers/video/fbdev/msm/mdss_dsi_panel.c").read_text(
    encoding="utf-8"
)

match = re.search(
    r"int mdss_dsi_ft_panel_reset\\s*\\([^)]*\\)\\s*\\{(?P<body>.*?)"
    r"\\n\\}\\s*\\n//-bug 600732",
    source,
    re.S,
)
if not match:
    raise SystemExit("FAIL: cannot locate mdss_dsi_ft_panel_reset()")

body = match.group("body")
checks = {
    "tracks display-reset GPIO ownership": "rst_gpio_requested = true;" in body,
    "tracks touch-reset GPIO ownership": "tp_rst_gpio_requested = true;" in body,
    "enable failures converge on cleanup": "goto enable_error;" in body,
    "enable cleanup releases touch reset": re.search(
        r"enable_error:.*?if \\(tp_rst_gpio_requested\\).*?gpio_free\\(ctrl_pdata->wt_tp_rst_gpio\\)",
        body, re.S) is not None,
    "enable cleanup releases display reset": re.search(
        r"enable_error:.*?if \\(rst_gpio_requested\\).*?gpio_free\\(ctrl_pdata->rst_gpio\\)",
        body, re.S) is not None,
    "disable failures converge on cleanup": "goto disable_error;" in body,
    "disable cleanup releases display reset": re.search(
        r"disable_error:.*?gpio_free\\(ctrl_pdata->rst_gpio\\)",
        body, re.S) is not None,
    "successful enable retains display reset ownership": re.search(
        r"/\\* Keep the display reset GPIO requested while the panel is on. \\*/\\s*return 0;",
        body) is not None,
}
for label, ok in checks.items():
    print(("PASS: " if ok else "FAIL: ") + label)
if not all(checks.values()):
    raise SystemExit(1)
