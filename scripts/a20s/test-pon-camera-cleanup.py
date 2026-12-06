#!/usr/bin/env python3
"""Regression checks for A20s multi-PMIC and camera resource lifetimes."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


def function_body(source, name):
    """Extract a C function body while respecting comments and strings."""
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
flash = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/flash/msm_flash.c").read_text(encoding="utf-8")
flash_header = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/flash/msm_flash.h").read_text(encoding="utf-8")
sensor = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/msm_sensor_driver.c").read_text(encoding="utf-8")
dt_util = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/io/msm_camera_dt_util.c").read_text(encoding="utf-8")
eeprom = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/eeprom/msm_eeprom.c").read_text(encoding="utf-8")
actuator = (ROOT / "drivers/media/platform/msm/camera_v2/sensor/actuator/msm_actuator.c").read_text(encoding="utf-8")

# PON: primary PMIC owns the single global Samsung sysfs device.
pon_probe = function_body(pon, "qpnp_pon_probe")
pon_remove = function_body(pon, "qpnp_pon_remove")
pon_destroy = function_body(pon, "qpnp_pon_sec_powerkey_destroy")
require("if (sys_reset_dev == pon)" in pon_probe,
        "only the primary/system-reset PMIC may create sec_powerkey")
require("mutex_lock(&sec_powerkey_lock)" in pon_probe and "IS_ERR_OR_NULL(sec_powerkey_dev)" in pon_probe,
        "sec_powerkey creation must be serialized and check error pointers")
require("qpnp_get_cfg(pon, PON_RESIN)" in pon_probe and
        "qpnp_get_cfg(pon, PON_KPDPWR)" in pon_probe,
        "secondary PON devices must dispatch only configured key lines")
require("qpnp_pon_sec_powerkey_destroy()" in pon_remove and "sys_reset_dev = NULL" in pon_remove,
        "primary PON removal must destroy the global device and clear its owner")
require("device_remove_file(sec_powerkey_dev" in pon_destroy and
        "sec_device_destroy(sec_powerkey_dev->devt)" in pon_destroy,
        "sec_powerkey teardown must remove its attribute and device")

# Camera calibration sysfs: read-only permissions and complete module lifetime.
require("DEVICE_ATTR(dcam_cal, 0444, show_dcam_cal, NULL)" in sensor,
        "dcam_cal must not advertise write permission without a store callback")
dcam_create = function_body(sensor, "samsung_dcam_cal_node_create")
dcam_destroy = function_body(sensor, "samsung_dcam_cal_node_destroy")
sensor_exit = function_body(sensor, "msm_sensor_driver_exit")
require("IS_ERR(dcam_class)" in dcam_create and "IS_ERR(dcam_device)" in dcam_create,
        "dcam_cal creation must check class and device error pointers")
require("device_remove_file(dcam_device" in dcam_destroy and
        "device_destroy(dcam_class" in dcam_destroy and "class_destroy(dcam_class)" in dcam_destroy,
        "dcam_cal teardown must remove file, device and class")
require("samsung_dcam_cal_node_destroy()" in sensor_exit,
        "sensor module exit must destroy dcam_cal")

# Flash controller and sysfs node must have the same lifetime.
flash_store = function_body(flash, "store_rear_flash")
flash_create = function_body(flash, "samsung_flash_level_node_create")
flash_destroy = function_body(flash, "samsung_flash_level_node_destroy")
flash_remove = function_body(flash, "msm_flash_platform_remove")
flash_probe = function_body(flash, "msm_flash_platform_probe")
source_parser = function_body(flash, "msm_flash_get_pmic_source_info")
require("dev_get_drvdata(dev)" in flash_store and "kstrtoint(buf" in flash_store,
        "rear_flash writes must resolve and validate the controller attached to their device")
require("mutex_lock(flash_ctrl->flash_mutex)" in flash_store,
        "rear_flash stores must serialize with normal flash operations")
require("device_create(level_class, NULL, 0, flash_ctrl" in flash_create,
        "rear_flash device must hold the live controller in drvdata")
require("device_remove_file(level_device" in flash_destroy and
        "device_destroy(level_class" in flash_destroy and "class_destroy(level_class)" in flash_destroy,
        "rear_flash teardown must remove its sysfs file, device and class")
require("samsung_flash_level_node_destroy(flash_ctrl)" in flash_remove,
        "flash remove must destroy the sysfs node before freeing controller state")
require("msm_sd_unregister(&flash_ctrl->msm_sd)" in flash_remove and
        "media_entity_cleanup(&flash_ctrl->msm_sd.sd.entity)" in flash_remove,
        "flash remove must unregister its subdevice and media entity")
require("msm_torch_destroy_classdev(flash_ctrl)" in flash_remove and
        "msm_flash_put_dt_data(flash_ctrl)" in flash_remove,
        "flash remove must release torch devices, DT triggers and GPIO data")
require("msm_sd_register(&flash_ctrl->msm_sd)" in flash_probe and
        "if (rc)" in flash_probe and "goto err_probe;" in flash_probe,
        "flash probe must unwind failed media/subdevice/class-device registration")
require(".remove = msm_flash_platform_remove" in flash and
        "msm_flash_platform_remove(pdev);" in flash_probe,
        "driver unbind and failed probe must share the same teardown")
require("my_flash_ctrl" not in flash and "static struct led_trigger *torch_trigger" not in flash,
        "global flash controller and trigger pointers must be removed")
require("container_of(led_cdev, struct msm_flash_torch_led, cdev)" in flash and
        "torch_led->trigger" in flash,
        "each torch classdev must use its own trigger")
require("led_classdev_unregister(&fctrl->torch_led[i].cdev)" in flash,
        "torch LEDs must be unregistered before controller release")
require(source_parser.count("led_trigger_register_simple(") == 3 and
        "if (!fctrl->switch_trigger)" in source_parser and
        "if (!fctrl->flash_trigger[i])" in source_parser and
        "if (!fctrl->torch_trigger[i])" in source_parser,
        "switch, flash and torch LED trigger registrations must check the pointer-return result")
require("led_trigger_unregister_simple(trigger)" in flash,
        "DT-created LED triggers must be released on partial probe failure and remove")
require("torch_leds_registered" in flash_header and
        "media_entity_initialized" in flash_header and
        "subdev_registered" in flash_header,
        "flash controller must track partial initialization for safe unwind")

# EEPROM allocation failures and multi-bus registration must propagate and unwind.
eeprom_dt = function_body(eeprom, "msm_eeprom_get_dt_data")
eeprom_init = function_body(eeprom, "msm_eeprom_init_module")
require(re.search(
    r"if \(!gpio_array\) \{\s*rc = -ENOMEM;\s*goto ERROR3;",
    eeprom_dt, re.S) is not None,
    "EEPROM GPIO-array allocation failure must not return success")
require("goto err_platform;" in eeprom_init and "goto err_spi;" in eeprom_init and
        "spi_unregister_driver(&msm_eeprom_spi_driver)" in eeprom_init and
        "platform_driver_unregister(&msm_eeprom_platform_driver)" in eeprom_init,
        "EEPROM module init must unwind platform/SPI registrations on later failure")

# Actuator probe: GPIO helper returns zero on success; populated gconf means GPIOs exist.
actuator_probe = function_body(actuator, "msm_actuator_platform_probe")
actuator_init = function_body(actuator, "msm_actuator_init_module")
require("if (rc < 0)" in actuator_probe and
        "if (msm_actuator_t->gconf)" in actuator_probe and
        "if (rc <= 0)" not in actuator_probe,
        "actuator probe must distinguish absent optional GPIOs from GPIO parse errors")
require("invalid CCI master" in actuator_probe and "rc = -EINVAL;" in actuator_probe,
        "out-of-range actuator CCI master must fail with -EINVAL")
require("media_entity_pads_init(" in actuator_probe and
        "msm_sd_register(&msm_actuator_t->msm_sd)" in actuator_probe and
        "media_entity_cleanup(&msm_actuator_t->msm_sd.sd.entity)" in actuator_probe,
        "actuator media setup must check and unwind its subdevice registration")
require("platform_driver_unregister(&msm_actuator_platform_driver)" in actuator_init and
        "if (rc)" in actuator_init,
        "actuator module init must unwind platform driver on I2C registration failure")

# Camera GPIO parsing must reject invalid indexes and free partial allocations.
gpio_req = function_body(dt_util, "msm_camera_get_dt_gpio_req_tbl")
gpio_init = function_body(dt_util, "msm_camera_init_gpio_pin_tbl")
require(re.search(
    r"if \(val_array\[i\] >= gpio_array_size\) \{\s*.*?rc = -EINVAL;\s*goto ERROR2;",
    gpio_req, re.S) is not None,
    "out-of-range GPIO request indexes must free the request table and return -EINVAL")
require(re.search(
    r'of_property_read_u32\(of_node, "qcom,gpio-vio".*?else if \(val >= gpio_array_size\) \{\s*.*?rc = -EINVAL;\s*goto ERROR;',
    gpio_init, re.S) is not None,
    "out-of-range qcom,gpio-vio indexes must not be reported as success")

print("PASS: primary/secondary PON ownership, input dispatch and teardown")
print("PASS: dcam_cal read-only permissions and module teardown")
print("PASS: flash sysfs ownership, per-controller torch callbacks, trigger cleanup and probe/remove unwind")
