#!/usr/bin/env python3
"""Static checks for the A20s Qualcomm Prima/Pronto WLAN integration."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]

def require(ok, message):
    if not ok:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)

gitmodules = (root / ".gitmodules").read_text()
staging_kconfig = (root / "drivers/staging/Kconfig").read_text()
staging_makefile = (root / "drivers/staging/Makefile").read_text()
defconfig = (root / "arch/arm64/configs/a20s_eur_open_defconfig").read_text()
build = (root / "build_kernel.sh").read_text()
workflow = (root / ".github/workflows/a20s-kernel.yml").read_text()
patcher = root / "scripts/a20s/patch-prima-bt-sco.py"
prima = root / "drivers/staging/prima"

require("path = drivers/staging/prima" in gitmodules and
        "vendor_qcom_opensource_wlan_prima.git" in gitmodules,
        "Prima WLAN source submodule is not registered")
require('source "drivers/staging/prima/Kconfig"' in staging_kconfig,
        "Prima Kconfig is not sourced")
require(re.search(r"obj-\$\(CONFIG_PRONTO_WLAN\)\s*\+=\s*prima/", staging_makefile),
        "staging Makefile does not descend into Prima")
require("CONFIG_STAGING=y" in defconfig and "CONFIG_PRONTO_WLAN=m" in defconfig,
        "A20s defconfig does not enable Pronto as a module")
require('drivers/staging/prima' in build and
        'patch-prima-bt-sco.py "$prima_src"' in build and
        'test -s "$out/drivers/staging/prima/wlan.ko"' in build,
        "build script does not fetch, patch and require the Pronto module")
require(patcher.is_file() and "adapter->sessionId" in patcher.read_text(),
        "BT SCO safety patcher is missing")
require("submodules: recursive" in workflow and
        "out/drivers/staging/prima/wlan.ko" in workflow and
        "module_layout_crc" in workflow,
        "CI does not fetch, build and validate the WLAN module")
if not prima.is_dir() or not (prima / "CORE/HDD/src/wlan_hdd_main.c").is_file():
    raise SystemExit("Prima submodule was not checked out")

# Apply the patcher to a temporary copy and verify the changed source without
# modifying the checked-out submodule during this pre-build audit.
with tempfile.TemporaryDirectory() as temp:
    target_root = Path(temp)
    target = target_root / "CORE/HDD/src/wlan_hdd_main.c"
    target.parent.mkdir(parents=True)
    shutil.copy2(prima / "CORE/HDD/src/wlan_hdd_main.c", target)
    subprocess.run([sys.executable, str(patcher), str(target_root)],
                   check=True, stdout=subprocess.PIPE, text=True)
    src = target.read_text()
    start = src.find("int hdd_process_bt_sco_profile")
    end = src.find("\n}\n", start)
    require(start >= 0 and end > start, "BT SCO handler is missing")
    body = src[start:end]
    lookup = body.find("adapter = hdd_get_adapter")
    use = body.find("adapter->sessionId")
    require(lookup >= 0 and use >= 0 and lookup < use,
            "BT SCO adapter is used before initialization")
    require(body.count("adapter = hdd_get_adapter") == 1,
            "BT SCO handler must initialize one station adapter")
print("PASS: A20s Prima/Pronto source wiring and BT SCO initialization checks")
