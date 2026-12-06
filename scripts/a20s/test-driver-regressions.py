#!/usr/bin/env python3
"""Static regression checks for A20s PON and Samsung camera sysfs lifetimes."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


def function_body(source, name):
    """Extract one C function body while ignoring comments and string literals."""
    match = re.search(r"\b" + re.escape(name) + r"\s*\([^;]*?\)\s*\{", source, re.S)
    require(match is not None, f"{name}() is missing")
    opening = source.find("{", match.start())
    depth = 0
    state = "code"
    escaped = False
    i = opening
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "line_comment":
            if ch == "\n":
                state = "code"
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "code"
                i += 1
        elif state in ("string", "char"):
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif (state == "string" and ch == '"') or (state == "char" and ch == "'"):
                state = "code"
        else:
            if ch == "/" and nxt == "/":
                state = "line_comment"
                i += 1
            elif ch == "/" and nxt == "*":
                state = "block_comment"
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


pon = (ROOT / "drivers/input/misc/qpnp-power-on.c").read_text(encoding="utf-8")
sensor = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/msm_sensor_driver.c").read_text(encoding="utf-8")
flash = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/flash/msm_flash.c").read_text(encoding="utf-8")

# PON singleton class-device ownership and multi-PMIC-safe event dispatch.
probe = function_body(pon, "qpnp_pon_probe")
remove = function_body(pon, "qpnp_pon_remove")
powerkey_destroy = function_body(pon, "qpnp_pon_sec_powerkey_destroy")
require(len(re.findall(r"sec_device_create\\(8,\\s*pon,\\s*\\"sec_powerkey\\"\\)", pon)) == 1,
        "PON must have a single guarded Samsung sec_powerkey creation site")
require(pon.count('device_create(sec_class, NULL, 8, pon,') == 1,
        "PON must have a single guarded non-Samsung sec_powerkey creation site")
require(re.search(r"if \(sys_reset\)\s*\{[\s\S]*?sec_powerkey_dev\s*=\s*(?:sec_device_create|device_create)", probe) is not None,
        "only the system-reset PMIC may create sec_powerkey")
require("qpnp_get_cfg(pon, PON_RESIN)" in probe and
        "qpnp_get_cfg(pon, PON_KPDPWR)" in probe,
        "synthetic key dispatch must be guarded by the PON config")
require("twm_notifier_registered" in probe and
        "qpnp_misc_twm_notifier_unregister" in probe,
        "PON error unwind must unregister an installed TWM notifier")
require("if (sys_reset && sys_reset_dev == pon)" in probe,
        "PON probe failure must clear only its own system-reset pointer")
require("qpnp_pon_sec_powerkey_destroy();" in remove and
        "sys_reset_dev = NULL;" in remove,
        "PON remove must destroy the global node and clear its owner")
require("device_remove_file(sec_powerkey_dev" in powerkey_destroy,
        "PON teardown must remove the attribute before destroying its device")
require("of_node_put(pon->pbs_dev_node)" in remove,
        "PON remove must release its parsed PBS phandle")

# dcam_cal is read-only and correctly owns device_create() resources.
require("static DEVICE_ATTR(dcam_cal, 0444, show_dcam_cal, NULL);" in sensor,
        "dcam_cal must not advertise write permission without a store callback")
dcam_create = function_body(sensor, "samsung_dcam_cal_node_create")
dcam_destroy = function_body(sensor, "samsung_dcam_cal_node_destroy")
sensor_init = function_body(sensor, "msm_sensor_driver_init")
sensor_exit = function_body(sensor, "msm_sensor_driver_exit")
require("IS_ERR(dcam_class)" in dcam_create and "IS_ERR(dcam_device)" in dcam_create,
        "dcam class/device creation must check ERR_PTR results")
require("kzalloc(sizeof(struct device)" not in dcam_create and
        "kfree(dcam_device)" not in dcam_create,
        "dcam_cal must not allocate/free a device owned by device_create()")
require("device_unregister(dcam_device)" in dcam_destroy and
        "class_destroy(dcam_class)" in dcam_destroy,
        "dcam_cal teardown must unregister its device and class")
require("platform_driver_unregister(&msm_sensor_platform_driver);" in sensor_init,
        "sensor init must unwind platform registration when I2C registration fails")
require("samsung_dcam_cal_node_destroy();" in sensor_exit,
        "sensor module exit must remove the dcam_cal node")

# rear_flash is robust to ERR_PTR, failed parsing, absent controller, and teardown.
flash_create = function_body(flash, "samsung_flash_level_node_create")
flash_destroy = function_body(flash, "samsung_flash_level_node_destroy")
flash_store = function_body(flash, "store_rear_flash")
flash_probe = function_body(flash, "msm_flash_platform_probe")
flash_exit = function_body(flash, "msm_flash_exit_module")
require("IS_ERR(level_class)" in flash_create and "IS_ERR(level_device)" in flash_create,
        "flash class/device creation must check ERR_PTR results")
require("kzalloc(sizeof(struct device)" not in flash_create and
        "kfree(level_device)" not in flash_create,
        "rear_flash must not manually allocate/free a device_create()-owned object")
require("device_unregister(level_device)" in flash_destroy and
        "class_destroy(level_class)" in flash_destroy,
        "rear_flash teardown must unregister the device and class")
require("kstrtoint(buf, 0, &temp)" in flash_store and
        "if (!my_flash_ctrl)" in flash_store,
        "rear_flash store must validate input and reject a missing controller")
require(flash_probe.index("my_flash_ctrl = flash_ctrl;") <
        flash_probe.index("samsung_flash_level_node_create();"),
        "publish the flash controller before the sysfs callback is exposed")
require("samsung_flash_level_node_destroy();" in flash_exit,
        "flash module exit must remove the rear_flash node")

print("PASS: PON singleton ownership, optional key dispatch, and notifier/phandle cleanup")
print("PASS: dcam_cal permissions, device lifetime, and sensor registration unwind")
print("PASS: rear_flash error handling, validated input, and teardown")
