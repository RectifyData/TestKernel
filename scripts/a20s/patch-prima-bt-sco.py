#!/usr/bin/env python3
"""Apply the A20s-safe fix for Prima's uninitialized BT SCO adapter pointer."""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit(f"Usage: {sys.argv[0]} /path/to/drivers/staging/prima")

source = Path(sys.argv[1]) / "CORE/HDD/src/wlan_hdd_main.c"
if not source.is_file():
    raise SystemExit(f"Missing Prima source file: {source}")

text = source.read_text(encoding="utf-8")
old_start = """\tif (!mac_ctx) {
\t\thddLog(VOS_TRACE_LEVEL_ERROR, "%s: mac_ctx got NULL", __func__);
\t\treturn -EINVAL;
\t}

\tINIT_COMPLETION(hdd_ctx->sw_pta_comp);
"""
new_start = """\tif (!mac_ctx) {
\t\thddLog(VOS_TRACE_LEVEL_ERROR, "%s: mac_ctx got NULL", __func__);
\t\treturn -EINVAL;
\t}

\tadapter = hdd_get_adapter(hdd_ctx, WLAN_HDD_INFRA_STATION);
\tif (!adapter) {
\t\thddLog(VOS_TRACE_LEVEL_ERROR,
\t\t       "%s: No station adapter for bt sco request", __func__);
\t\treturn -EINVAL;
\t}

\tINIT_COMPLETION(hdd_ctx->sw_pta_comp);
"""
old_late = """\tadapter = hdd_get_adapter(hdd_ctx, WLAN_HDD_INFRA_STATION);
\tif (!adapter) {
\t\thddLog(VOS_TRACE_LEVEL_ERROR,
\t\t       "%s: No station adapter to enable bt sco", __func__);
\t\treturn -EINVAL;
\t}

"""
new_late = ""

if text.count(old_start) == 1 and text.count(old_late) == 1:
    text = text.replace(old_start, new_start, 1).replace(old_late, new_late, 1)
elif text.count(new_start) == 1 and text.count(old_late) == 0:
    pass
else:
    raise SystemExit("Unexpected Prima BT SCO source layout; refusing a partial or duplicate patch")

body_start = text.find("int hdd_process_bt_sco_profile")
body_end = text.find("\n}\n", body_start)
if body_start < 0 or body_end < 0:
    raise SystemExit("Prima BT SCO handler not found after patch")
body = text[body_start:body_end]
if body.find("adapter = hdd_get_adapter") < 0 or body.find("adapter = hdd_get_adapter") > body.find("adapter->sessionId"):
    raise SystemExit("BT SCO adapter initialization still occurs after use")
if body.count("adapter = hdd_get_adapter") != 1:
    raise SystemExit("BT SCO adapter lookup is not unique")
source.write_text(text, encoding="utf-8")
print("Patched Prima BT SCO adapter initialization")
