#!/usr/bin/env python3
"""Static regression checks for the A20s WCNSS and IPA/RMNET paths."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


def function_body(source, name):
    """Return one C function body while ignoring braces in comments/strings."""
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


wcnss = (ROOT / "drivers/soc/qcom/wcnss/wcnss_wlan.c").read_text(encoding="utf-8")
wcnss_vreg = (ROOT / "drivers/soc/qcom/wcnss/wcnss_vreg.c").read_text(encoding="utf-8")
wcnss_header = (ROOT / "include/linux/wcnss_wlan.h").read_text(encoding="utf-8")
qmi = (ROOT / "drivers/platform/msm/ipa/ipa_v2/ipa_qmi_service.c").read_text(encoding="utf-8")
rmnet = (ROOT / "drivers/platform/msm/ipa/ipa_v2/rmnet_ipa.c").read_text(encoding="utf-8")
qmi_header = (ROOT / "drivers/platform/msm/ipa/ipa_v2/ipa_qmi_service.h").read_text(encoding="utf-8")
dxe = (ROOT / "drivers/net/wireless/ath/wcn36xx/dxe.c").read_text(encoding="utf-8")
wcn36xx_header = (ROOT / "drivers/net/wireless/ath/wcn36xx/wcn36xx.h").read_text(encoding="utf-8")
main = (ROOT / "drivers/net/wireless/ath/wcn36xx/main.c").read_text(encoding="utf-8")

# WCNSS GPIO and pinctrl state handling.
gpio = function_body(wcnss, "wcnss_pronto_gpios_config")
require("wcnss_pinctrl_set_state(enable)" in gpio,
        "WCNSS must select active/sleep pinctrl state from the enable flag")
require("if (!gpio_is_valid(gpio))" in gpio,
        "WCNSS must validate OF GPIOs before requesting them")
require(gpio.index("if (!gpio_is_valid(gpio))") < gpio.index("gpio_request(gpio"),
        "WCNSS must reject invalid GPIOs before gpio_request()")
require("else if (gpio_is_valid(gpio))" in gpio,
        "WCNSS must not gpio_free() invalid GPIO numbers")

pinctrl = function_body(wcnss, "wcnss_pinctrl_set_state")
require("return IS_ERR(pin_state) ? PTR_ERR(pin_state) : -EINVAL;" in pinctrl,
        "WCNSS must return an error for a NULL pinctrl state")

# The A20s vendor CNSS daemon uses the CLD80211 generic-netlink family.
config = (ROOT / "arch/arm64/configs/a20s_eur_open_defconfig").read_text(encoding="utf-8")
require(re.search(r'^CONFIG_LOCALVERSION="-perf-22853213"for setting in (
    "CONFIG_WCNSS_CORE=y",
    "CONFIG_WCNSS_CORE_PRONTO=y",
    "CONFIG_WCNSS_MEM_PRE_ALLOC=y",
    "CONFIG_CLD_LL_CORE=y",
    "CONFIG_CNSS_UTILS=y",
    "CONFIG_CNSS_GENL=y",
):
    require(re.search(r"^" + re.escape(setting) + r"$", config, re.M) is not None,
            f"A20s vendor Wi-Fi stack requires {setting}")
genl = (ROOT / "drivers/net/wireless/cnss_genl/cnss_nl.c").read_text(encoding="utf-8")
require('"cld80211"' in genl and "genl_register_family_with_ops_groups" in genl,
        "CNSS_GENL must register the CLD80211 netlink family")

# WCNSS character-device and probe unwind paths.
cdev = function_body(wcnss, "wcnss_cdev_register")
require("IS_ERR(penv->node_class)" in cdev and cdev.count("IS_ERR(dev)") == 2,
        "WCNSS must check class_create/device_create error pointers")
require(cdev.count("ret = cdev_add(") == 2 and cdev.count("if (ret)") >= 4,
        "WCNSS must preserve the real cdev_add/registration error")
probe = function_body(wcnss, "wcnss_wlan_probe")
require("wcnss_remove_sysfs(&pdev->dev)" in probe and
        "subsys_notif_unregister_notifier" in probe and "penv = NULL;" in probe,
        "WCNSS probe failures must unwind notifier, sysfs, and global state")
init = function_body(wcnss, "wcnss_wlan_init")
require(init.count("platform_driver_register(") == 3 and
        init.count("if (ret)") >= 4,
        "WCNSS init must check each platform driver and PM notifier registration")
remove = function_body(wcnss, "wcnss_wlan_remove")
require(remove.index("subsystem_put(penv->pil)") < remove.index("wcnss_cdev_unregister"),
        "WCNSS remove must release its PIL reference before tearing down the device")
node_open = function_body(wcnss, "wcnss_node_open")
require("WCNSS startup failed: %d" in node_open and "return rc;" in node_open and
        "return -EFAULT;" not in node_open,
        "WCNSS must expose the real firmware/power-up error to wcnss-service")
require("mutex_lock(&penv->init_lock);" in node_open and
        "mutex_unlock(&penv->init_lock);" in node_open,
        "concurrent opens must serialize the first WCNSS startup")
probe = function_body(wcnss, "wcnss_wlan_probe")
require("mutex_init(&penv->init_lock);" in probe,
        "WCNSS startup mutex must be initialised before cdev registration")

# WCNSS startup is retryable after a failed userspace-triggered bring-up.
trigger = function_body(wcnss, "wcnss_trigger_config")
require("ret = wcnss_parse_voltage_regulator" in trigger and
        "goto fail;" in trigger,
        "WCNSS regulator parsing errors must propagate to the caller")
require(trigger.index("ret = wcnss_parse_voltage_regulator") <
        trigger.index("penv->triggered = 1;") and
        trigger.count("penv->triggered = 1;") == 1,
        "WCNSS must not mark startup complete before regulator validation")
require("devres_open_group" in trigger and "devres_close_group" in trigger and
        "devres_release_group" in trigger,
        "WCNSS startup must roll back resources from a failed attempt")
require(trigger.index("if (penv->triggered)") < trigger.index("devres_open_group"),
        "WCNSS successful repeated opens must not leak a new devres group")
vreg_reset = function_body(wcnss_vreg, "wcnss_reset_vreg_state")
require("pronto_vregs[i].regulator = NULL;" in vreg_reset and
        "iris_vregs[i].regulator = NULL;" in vreg_reset and
        "msm_wcnss_base = NULL;" in vreg_reset,
        "WCNSS retry must clear regulator and global MMIO references")
vreg_parse = function_body(wcnss_vreg, "wcnss_parse_voltage_regulator")
require("wcnss_reset_vreg_state();" in vreg_parse and
        "pronto_vregs[vreg_i].regulator = NULL;" in vreg_parse and
        "iris_vregs[vreg_i].regulator = NULL;" in vreg_parse,
        "optional/missing regulator lookups must not leave stale error pointers")
require("void wcnss_reset_vreg_state(void);" in wcnss_header and
        "wcnss_reset_vreg_state();" in trigger,
        "WCNSS startup cleanup must reset vreg state after releasing devres")
require(trigger.rindex("devres_release_group(&pdev->dev, devres_group)") <
        trigger.index("wcnss_reset_vreg_state();"),
        "WCNSS must release managed regulator handles before clearing cached references")
require("if (wakeup_source_initialized)" in trigger,
        "WCNSS must not trash an uninitialized wakeup source")
require("penv->triggered = 0;" in trigger and "penv = NULL;" not in trigger,
        "WCNSS failure must reset startup state without orphaning its cdev context")
require("subsys_notif_register_notifier" in trigger and
        "penv->wcnss_notif_hdle = NULL;" in trigger,
        "WCNSS retry must re-register its subsystem notifier safely")

# IPA filter replacement/deletion must use metadata for the installed rule,
# not the mutable cache populated by the next modem request.
require("q6_ul_filter_rule_ip[MAX_NUM_Q6_RULE]" in qmi_header and
        "q6_ul_filter_rule_installed[MAX_NUM_Q6_RULE]" in qmi_header,
        "IPA context is missing installed-rule deletion metadata")
copy_rules = function_body(rmnet, "copy_ul_filter_rule_to_ipa")
require("!rule_req || !rule_hdl || !ipa_qmi_ctx" in copy_rules,
        "IPA rule-copy entry point must validate all pointers")
require("num_q6_rule > MAX_NUM_Q6_RULE" in copy_rules,
        "IPA rule-copy entry point must reject oversized lists before copying")
require("memset(&ipa_qmi_ctx->q6_ul_filter_rule[i], 0" in copy_rules,
        "IPA rule-copy must clear stale optional attributes")
require("An absent optional list means" in copy_rules and
        "Received empty UL filter list from modem" in copy_rules,
        "IPA must preserve the valid empty-list/clear-rules request")

add_rules = function_body(rmnet, "wwan_add_ul_flt_rule_to_ipa")
require("add_ret = ipa2_add_flt_rule(" in add_rules and
        "q6_ul_filter_rule_ip[i] =" in add_rules and
        "q6_ul_filter_rule_installed[i] = true" in add_rules,
        "IPA must store IP family and handle only for successfully installed rules")
require("req->install_status = retval ? IPA_QMI_RESULT_FAILURE_V01" in add_rules,
        "IPA modem notification must report partial hardware-install failure")
require("if (!ipa_qmi_ctx->q6_ul_filter_rule_installed[i])" in add_rules and
        "req->filter_index_list_len++" in add_rules,
        "IPA modem notification must include only successfully installed rules")
require("if (installed_count)\n\t\ta7_ul_flt_set = true;" in add_rules,
        "partial IPA installs must remain tracked for later cleanup")

del_rules = function_body(rmnet, "wwan_del_ul_flt_rule_to_ipa")
require("q6_ul_filter_rule_installed[i]" in del_rules and
        "param->ip = ipa_qmi_ctx->q6_ul_filter_rule_ip[i]" in del_rules,
        "IPA deletion must use the saved IP family of each installed handle")
require("q6_ul_filter_rule_installed[i] = false" in del_rules,
        "IPA deletion must clear installed-state only after successful deletion")

update_mux = function_body(rmnet, "wwan_update_mux_channel_prop")
require("filter_ret" in update_mux and
        "return filter_ret ? filter_ret : ret;" in update_mux,
        "IPA mux update must not overwrite a filter-install failure")

install_handler = function_body(qmi, "handle_install_filter_rule_req")
require("resp.resp.result = IPA_QMI_RESULT_FAILURE_V01;" in install_handler and
        "IPA_QMI_ERR_MALFORMED_MSG_V01" in install_handler,
        "IPA QMI must report malformed filter lists as failures")
require("send_rc = qmi_send_resp_from_cb(" in install_handler and
        "return send_rc;" in install_handler and "return install_rc;" in install_handler,
        "IPA QMI must preserve response-send and rule-install errors")
dispatch = function_body(qmi, "ipa_a5_svc_req_cb")
require(re.search(
    r"case QMI_IPA_INSTALL_FILTER_RULE_REQ_V01:.*?if \(!rc\)\s*rc = wwan_update_mux_channel_prop\(\);",
    dispatch, re.S) is not None,
    "IPA dispatcher must update mux properties only after a successful response/install path")

# WCN36xx DXE must abort on any ring/buffer allocation failure. It must
# allocate and map all RX resources before programming or enabling channels.
dxe_init = function_body(dxe, "wcn36xx_dxe_init")
require(dxe_init.count("ret = wcn36xx_dxe_init_descs(") == 4 and
        dxe_init.count("if (ret)\n\t\tgoto out_err;") == 7,
        "DXE init must check all four coherent descriptor-ring allocations and both RX buffer rings")
require(dxe_init.count("ret = wcn36xx_dxe_ch_alloc_skb(") == 2,
        "DXE init must check both RX skb/DMA ring allocations")
require(dxe_init.index("wcn36xx_dxe_request_irqs(wcn)") <
        dxe_init.index("WCN36XX_DXE_CH_NEXT_DESC_ADDR_RX_L"),
        "DXE IRQs must be installed before RX channels are programmed")
irq = function_body(dxe, "wcn36xx_dxe_request_irqs")
require("wcn->tx_irq_requested = true;" in irq and
        "wcn->rx_irq_requested = true;" in irq and
        "wcn->tx_irq_requested = false;" in irq and
        "wcn->rx_irq_requested = false;" in irq,
        "DXE IRQ acquisition and unwind must track ownership")
free_descs = function_body(dxe, "wcn36xx_dxe_free_descs")
require("dma_free_coherent(" in free_descs and
        "wcn_ch->cpu_addr = NULL;" in free_descs,
        "DXE coherent descriptor rings must be freed and cleared")
deinit = function_body(dxe, "wcn36xx_dxe_deinit")
require("if (wcn->tx_irq_requested)" in deinit and
        "if (wcn->rx_irq_requested)" in deinit and
        deinit.index("wcn36xx_dxe_ch_free_skbs(wcn, &wcn->dxe_rx_l_ch)") <
        deinit.index("wcn36xx_dxe_free_descs(wcn->dev, &wcn->dxe_rx_l_ch)"),
        "DXE deinit must free only owned IRQs and unmap RX buffers before descriptors")
require("tx_irq_requested;" in wcn36xx_header and
        "rx_irq_requested;" in wcn36xx_header,
        "WCN36xx must track ownership for both IRQs")
start = function_body(main, "wcn36xx_start")
require("wcn36xx_dxe_deinit(wcn);" in start and
        start.index("wcn36xx_dxe_deinit(wcn)") < start.index("wcn36xx_dxe_free_ctl_blks(wcn)"),
        "WCN36xx start failure must unwind partial DXE init before freeing control blocks")

print("PASS: WCN36xx DXE allocation checks, IRQ ownership, and partial-init cleanup")
print("PASS: WCNSS pinctrl, GPIO, character-device, probe, and registration error paths")
print("PASS: IPA filter replacement, deletion metadata, partial-install reporting, and QMI errors")
, config, re.M) is not None,
        "kernel vermagic must match the vendor pronto_wlan.ko release")
require(re.search(r"^# CONFIG_LOCALVERSION_AUTO is not set$", config, re.M) is not None,
        "automatic localversion suffixes must be disabled for vendor module compatibility")
for setting in (
    "CONFIG_WCNSS_CORE=y",
    "CONFIG_WCNSS_CORE_PRONTO=y",
    "CONFIG_WCNSS_MEM_PRE_ALLOC=y",
    "CONFIG_CLD_LL_CORE=y",
    "CONFIG_CNSS_UTILS=y",
    "CONFIG_CNSS_GENL=y",
):
    require(re.search(r"^" + re.escape(setting) + r"$", config, re.M) is not None,
            f"A20s vendor Wi-Fi stack requires {setting}")
genl = (ROOT / "drivers/net/wireless/cnss_genl/cnss_nl.c").read_text(encoding="utf-8")
require('"cld80211"' in genl and "genl_register_family_with_ops_groups" in genl,
        "CNSS_GENL must register the CLD80211 netlink family")

# WCNSS character-device and probe unwind paths.
cdev = function_body(wcnss, "wcnss_cdev_register")
require("IS_ERR(penv->node_class)" in cdev and cdev.count("IS_ERR(dev)") == 2,
        "WCNSS must check class_create/device_create error pointers")
require(cdev.count("ret = cdev_add(") == 2 and cdev.count("if (ret)") >= 4,
        "WCNSS must preserve the real cdev_add/registration error")
probe = function_body(wcnss, "wcnss_wlan_probe")
require("wcnss_remove_sysfs(&pdev->dev)" in probe and
        "subsys_notif_unregister_notifier" in probe and "penv = NULL;" in probe,
        "WCNSS probe failures must unwind notifier, sysfs, and global state")
init = function_body(wcnss, "wcnss_wlan_init")
require(init.count("platform_driver_register(") == 3 and
        init.count("if (ret)") >= 4,
        "WCNSS init must check each platform driver and PM notifier registration")
remove = function_body(wcnss, "wcnss_wlan_remove")
require(remove.index("subsystem_put(penv->pil)") < remove.index("wcnss_cdev_unregister"),
        "WCNSS remove must release its PIL reference before tearing down the device")
node_open = function_body(wcnss, "wcnss_node_open")
require("WCNSS startup failed: %d" in node_open and "return rc;" in node_open and
        "return -EFAULT;" not in node_open,
        "WCNSS must expose the real firmware/power-up error to wcnss-service")
require("mutex_lock(&penv->init_lock);" in node_open and
        "mutex_unlock(&penv->init_lock);" in node_open,
        "concurrent opens must serialize the first WCNSS startup")
probe = function_body(wcnss, "wcnss_wlan_probe")
require("mutex_init(&penv->init_lock);" in probe,
        "WCNSS startup mutex must be initialised before cdev registration")

# WCNSS startup is retryable after a failed userspace-triggered bring-up.
trigger = function_body(wcnss, "wcnss_trigger_config")
require("ret = wcnss_parse_voltage_regulator" in trigger and
        "goto fail;" in trigger,
        "WCNSS regulator parsing errors must propagate to the caller")
require(trigger.index("ret = wcnss_parse_voltage_regulator") <
        trigger.index("penv->triggered = 1;") and
        trigger.count("penv->triggered = 1;") == 1,
        "WCNSS must not mark startup complete before regulator validation")
require("devres_open_group" in trigger and "devres_close_group" in trigger and
        "devres_release_group" in trigger,
        "WCNSS startup must roll back resources from a failed attempt")
require(trigger.index("if (penv->triggered)") < trigger.index("devres_open_group"),
        "WCNSS successful repeated opens must not leak a new devres group")
vreg_reset = function_body(wcnss_vreg, "wcnss_reset_vreg_state")
require("pronto_vregs[i].regulator = NULL;" in vreg_reset and
        "iris_vregs[i].regulator = NULL;" in vreg_reset and
        "msm_wcnss_base = NULL;" in vreg_reset,
        "WCNSS retry must clear regulator and global MMIO references")
vreg_parse = function_body(wcnss_vreg, "wcnss_parse_voltage_regulator")
require("wcnss_reset_vreg_state();" in vreg_parse and
        "pronto_vregs[vreg_i].regulator = NULL;" in vreg_parse and
        "iris_vregs[vreg_i].regulator = NULL;" in vreg_parse,
        "optional/missing regulator lookups must not leave stale error pointers")
require("void wcnss_reset_vreg_state(void);" in wcnss_header and
        "wcnss_reset_vreg_state();" in trigger,
        "WCNSS startup cleanup must reset vreg state after releasing devres")
require(trigger.rindex("devres_release_group(&pdev->dev, devres_group)") <
        trigger.index("wcnss_reset_vreg_state();"),
        "WCNSS must release managed regulator handles before clearing cached references")
require("if (wakeup_source_initialized)" in trigger,
        "WCNSS must not trash an uninitialized wakeup source")
require("penv->triggered = 0;" in trigger and "penv = NULL;" not in trigger,
        "WCNSS failure must reset startup state without orphaning its cdev context")
require("subsys_notif_register_notifier" in trigger and
        "penv->wcnss_notif_hdle = NULL;" in trigger,
        "WCNSS retry must re-register its subsystem notifier safely")

# IPA filter replacement/deletion must use metadata for the installed rule,
# not the mutable cache populated by the next modem request.
require("q6_ul_filter_rule_ip[MAX_NUM_Q6_RULE]" in qmi_header and
        "q6_ul_filter_rule_installed[MAX_NUM_Q6_RULE]" in qmi_header,
        "IPA context is missing installed-rule deletion metadata")
copy_rules = function_body(rmnet, "copy_ul_filter_rule_to_ipa")
require("!rule_req || !rule_hdl || !ipa_qmi_ctx" in copy_rules,
        "IPA rule-copy entry point must validate all pointers")
require("num_q6_rule > MAX_NUM_Q6_RULE" in copy_rules,
        "IPA rule-copy entry point must reject oversized lists before copying")
require("memset(&ipa_qmi_ctx->q6_ul_filter_rule[i], 0" in copy_rules,
        "IPA rule-copy must clear stale optional attributes")
require("An absent optional list means" in copy_rules and
        "Received empty UL filter list from modem" in copy_rules,
        "IPA must preserve the valid empty-list/clear-rules request")

add_rules = function_body(rmnet, "wwan_add_ul_flt_rule_to_ipa")
require("add_ret = ipa2_add_flt_rule(" in add_rules and
        "q6_ul_filter_rule_ip[i] =" in add_rules and
        "q6_ul_filter_rule_installed[i] = true" in add_rules,
        "IPA must store IP family and handle only for successfully installed rules")
require("req->install_status = retval ? IPA_QMI_RESULT_FAILURE_V01" in add_rules,
        "IPA modem notification must report partial hardware-install failure")
require("if (!ipa_qmi_ctx->q6_ul_filter_rule_installed[i])" in add_rules and
        "req->filter_index_list_len++" in add_rules,
        "IPA modem notification must include only successfully installed rules")
require("if (installed_count)\n\t\ta7_ul_flt_set = true;" in add_rules,
        "partial IPA installs must remain tracked for later cleanup")

del_rules = function_body(rmnet, "wwan_del_ul_flt_rule_to_ipa")
require("q6_ul_filter_rule_installed[i]" in del_rules and
        "param->ip = ipa_qmi_ctx->q6_ul_filter_rule_ip[i]" in del_rules,
        "IPA deletion must use the saved IP family of each installed handle")
require("q6_ul_filter_rule_installed[i] = false" in del_rules,
        "IPA deletion must clear installed-state only after successful deletion")

update_mux = function_body(rmnet, "wwan_update_mux_channel_prop")
require("filter_ret" in update_mux and
        "return filter_ret ? filter_ret : ret;" in update_mux,
        "IPA mux update must not overwrite a filter-install failure")

install_handler = function_body(qmi, "handle_install_filter_rule_req")
require("resp.resp.result = IPA_QMI_RESULT_FAILURE_V01;" in install_handler and
        "IPA_QMI_ERR_MALFORMED_MSG_V01" in install_handler,
        "IPA QMI must report malformed filter lists as failures")
require("send_rc = qmi_send_resp_from_cb(" in install_handler and
        "return send_rc;" in install_handler and "return install_rc;" in install_handler,
        "IPA QMI must preserve response-send and rule-install errors")
dispatch = function_body(qmi, "ipa_a5_svc_req_cb")
require(re.search(
    r"case QMI_IPA_INSTALL_FILTER_RULE_REQ_V01:.*?if \(!rc\)\s*rc = wwan_update_mux_channel_prop\(\);",
    dispatch, re.S) is not None,
    "IPA dispatcher must update mux properties only after a successful response/install path")

# WCN36xx DXE must abort on any ring/buffer allocation failure. It must
# allocate and map all RX resources before programming or enabling channels.
dxe_init = function_body(dxe, "wcn36xx_dxe_init")
require(dxe_init.count("ret = wcn36xx_dxe_init_descs(") == 4 and
        dxe_init.count("if (ret)\n\t\tgoto out_err;") == 7,
        "DXE init must check all four coherent descriptor-ring allocations and both RX buffer rings")
require(dxe_init.count("ret = wcn36xx_dxe_ch_alloc_skb(") == 2,
        "DXE init must check both RX skb/DMA ring allocations")
require(dxe_init.index("wcn36xx_dxe_request_irqs(wcn)") <
        dxe_init.index("WCN36XX_DXE_CH_NEXT_DESC_ADDR_RX_L"),
        "DXE IRQs must be installed before RX channels are programmed")
irq = function_body(dxe, "wcn36xx_dxe_request_irqs")
require("wcn->tx_irq_requested = true;" in irq and
        "wcn->rx_irq_requested = true;" in irq and
        "wcn->tx_irq_requested = false;" in irq and
        "wcn->rx_irq_requested = false;" in irq,
        "DXE IRQ acquisition and unwind must track ownership")
free_descs = function_body(dxe, "wcn36xx_dxe_free_descs")
require("dma_free_coherent(" in free_descs and
        "wcn_ch->cpu_addr = NULL;" in free_descs,
        "DXE coherent descriptor rings must be freed and cleared")
deinit = function_body(dxe, "wcn36xx_dxe_deinit")
require("if (wcn->tx_irq_requested)" in deinit and
        "if (wcn->rx_irq_requested)" in deinit and
        deinit.index("wcn36xx_dxe_ch_free_skbs(wcn, &wcn->dxe_rx_l_ch)") <
        deinit.index("wcn36xx_dxe_free_descs(wcn->dev, &wcn->dxe_rx_l_ch)"),
        "DXE deinit must free only owned IRQs and unmap RX buffers before descriptors")
require("tx_irq_requested;" in wcn36xx_header and
        "rx_irq_requested;" in wcn36xx_header,
        "WCN36xx must track ownership for both IRQs")
start = function_body(main, "wcn36xx_start")
require("wcn36xx_dxe_deinit(wcn);" in start and
        start.index("wcn36xx_dxe_deinit(wcn)") < start.index("wcn36xx_dxe_free_ctl_blks(wcn)"),
        "WCN36xx start failure must unwind partial DXE init before freeing control blocks")

print("PASS: WCN36xx DXE allocation checks, IRQ ownership, and partial-init cleanup")
print("PASS: WCNSS pinctrl, GPIO, character-device, probe, and registration error paths")
print("PASS: IPA filter replacement, deletion metadata, partial-install reporting, and QMI errors")
