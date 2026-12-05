#!/usr/bin/env python3
"""Regression check for FocalTech's panel-specific SPI probe filter."""

from pathlib import Path

source_path = Path("drivers/input/touchscreen/focaltech_touch_n9/focaltech_core.c")
source = source_path.read_text(encoding="utf-8")

probe_start = source.find("static int fts_ts_probe(struct spi_device *spi)")
if probe_start < 0:
    raise SystemExit("FAIL: fts_ts_probe() was not found")

probe_end = source.find("static int fts_ts_remove(", probe_start)
if probe_end < 0:
    raise SystemExit("FAIL: fts_ts_probe() boundary was not found")

probe = source[probe_start:probe_end]
filter_start = probe.find('cmdline_fts_tp = strstr(saved_command_line,"ft8006p_");')
filter_end = probe.find("spi->mode = SPI_MODE_1;", filter_start)
if filter_start < 0 or filter_end < 0:
    raise SystemExit("FAIL: FocalTech panel filter could not be isolated")

panel_filter = probe[filter_start:filter_end]
checks = {
    "NULL-safe command-line logging": (
        'cmdline_fts_tp ? cmdline_fts_tp : "(absent)"' in panel_filter
    ),
    "missing FocalTech panel token returns -ENODEV": (
        panel_filter.count("return -ENODEV;") == 2
    ),
    "panel mismatch is not misreported as allocation failure": (
        "return -ENOMEM;" not in panel_filter
    ),
    "panel matching remains restricted to the supported Tianma variant": (
        'strncmp(module_name,"tianma_hdp_video",strlen("tianma_hdp_video"))' in panel_filter
    ),
}
failed = [name for name, passed in checks.items() if not passed]
for name, passed in checks.items():
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")
if failed:
    raise SystemExit("FocalTech probe regression checks failed: " + ", ".join(failed))
print("FocalTech panel-probe regression checks passed.")
