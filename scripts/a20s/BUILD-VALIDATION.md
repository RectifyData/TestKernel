# A20s build validation

Experimental software MOPS emulation is enabled by default; use a20s.mops=0 to disable it. The 108 non-MTE encodings are implemented, but architectural fault/restart correctness and hardware boot are not certified. SETG/MTE is unsupported. No CPU capabilities are advertised artificially. SVE/SVE2 and SME are disabled.

KernelSU Next and the existing 3 GiB ZRAM backing cap are unchanged. ZRAM requires explicit backing storage; see ZRAM-WRITEBACK.md. This build's SELinux bring-up profile is permissive. Runtime manager detection is not verified. Raw Image files are not boot.img images. Check installer-status.txt before flashing and retain a recovery image.
