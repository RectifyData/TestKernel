#!/usr/bin/env python3
"""Guard ILITEK resume handling in the framebuffer notifier."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / "drivers/input/touchscreen/ili9881h/ilitek_plat_qcom.c").read_text(
    encoding="utf-8"
)

match = re.search(
    r"static int ilitek_plat_notifier_fb\s*\([^)]*\)\s*\{(?P<body>.*?)"
    r"\n\}\s*\n\s*#else",
    source,
    re.S,
)
if not match:
    raise SystemExit("FAIL: cannot locate ilitek_plat_notifier_fb()")

body = match.group("body")
checks = {
    "suspends on the selected blank phase": re.search(
        r"if \(TP_SUSPEND_PRIO\).*?FB_EARLY_EVENT_BLANK.*?"
        r"ilitek_tddi_sleep_handler\(TP_SUSPEND\)",
        body,
        re.S,
    ) is not None,
    "resumes on normal framebuffer blank events": re.search(
        r"case FB_BLANK_UNBLANK:.*?if \(event == FB_EVENT_BLANK\)\s*"
        r"ilitek_tddi_sleep_handler\(TP_RESUME\)",
        body,
        re.S,
    ) is not None,
    "resume callback is not commented out": "//\t\t\t\tilitek_tddi_sleep_handler(TP_RESUME)" not in body,
}
for label, ok in checks.items():
    print(("PASS: " if ok else "FAIL: ") + label)
if not all(checks.values()):
    raise SystemExit(1)
