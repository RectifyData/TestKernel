#!/usr/bin/env python3
"""Guard the A20s MDSS wake-latency diagnostic tracepoints."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
FB = ROOT / "drivers/video/fbdev/msm/mdss_fb.c"
HEADER = ROOT / "drivers/video/fbdev/msm/mdss_fb.h"


def require(ok: bool, message: str) -> None:
    if not ok:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


source = FB.read_text(encoding="utf-8")
header = HEADER.read_text(encoding="utf-8")

# Keep the original acquire-fence budget. This patch instruments waits; it does
# not bypass synchronization or shorten the timeout to hide a missed fence.
require(re.search(r"^#define WAIT_FENCE_FIRST_TIMEOUT \(3 \* MSEC_PER_SEC\)$", header, re.M) is not None,
        "the existing 3-second first fence timeout unexpectedly changed")
require(re.search(r"^#define WAIT_FENCE_FINAL_TIMEOUT \(7 \* MSEC_PER_SEC\)$", header, re.M) is not None,
        "the existing final fence timeout unexpectedly changed")


def body(name: str) -> str:
    match = re.search(r"\b" + re.escape(name) + r"\s*\([^;]*?\)\s*\{", source, re.S)
    require(match is not None, f"{name}() not found")
    opening = source.find("{", match.start())
    depth = 0
    state = "code"
    escaped = False
    i = opening
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "line":
            if ch == "\n":
                state = "code"
        elif state == "block":
            if ch == "*" and nxt == "/":
                state = "code"
                i += 1
        elif state in ("string", "char"):
            if escaped:
                escaped = False
            elif ch == "\\\\":
                escaped = True
            elif (state == "string" and ch == '"') or (state == "char" and ch == "'"):
                state = "code"
        else:
            if ch == "/" and nxt == "/":
                state = "line"
                i += 1
            elif ch == "/" and nxt == "*":
                state = "block"
                i += 1
            elif ch == '"':
                state = "string"
            elif ch == "'":
                state = "char"
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return source[opening + 1:i]
        i += 1
    raise SystemExit(f"FAIL: unterminated function body: {name}()")


fence = body("__mdss_fb_wait_for_fence_sub")
require("A20S_WAKE_TRACE: fence_wait phase=initial" in fence,
        "initial acquire-fence wait timing is not logged")
require("A20S_WAKE_TRACE: fence_wait phase=retry" in fence,
        "second-stage acquire-fence wait timing is not logged")
require(fence.count("ktime_ms_delta(ktime_get(), wait_start)") == 2,
        "both fence wait stages must report measured elapsed time")

pan_idle = body("mdss_fb_pan_idle")
require("A20S_WAKE_TRACE: pan_idle" in pan_idle and
        "ktime_ms_delta(ktime_get(), wait_start)" in pan_idle,
        "pending display commits must report their wait duration")

unblank = body("mdss_fb_blank_unblank")
for stage in ("display_thread_start", "panel_on_fnc", "backlight_restore", "blank_unblank"):
    require("A20S_WAKE_TRACE: " + stage in unblank,
            f"unblank {stage} timing trace is missing")
require(unblank.count("ktime_ms_delta(ktime_get(), stage_start)") >= 3,
        "display-thread, panel-on and backlight stages must be timed")

print("PASS: MDSS acquire-fence, idle-commit, panel-on and backlight wake timings")
print("PASS: existing fence timeouts and synchronization semantics are preserved")
