# Patch device boot image

Open Actions → **Patch device boot image** → Run workflow. Keep the workflow
branch on main and enter the name of the device dump branch. That is the only
workflow input. For required files and supported boot layouts see
[generic-patches](https://github.com/RectifyData/test/tree/generic-patches).

The dump branch must include boot.img, device.json and a device build adapter.
A matching kernel source commit is mandatory: an arbitrary compiled boot.img
cannot safely receive these C source patches directly. The workflow produces
boot-patched.img only after successful build and repack checks, and publishes
an experimental GitHub prerelease. No device flashing is automated.
