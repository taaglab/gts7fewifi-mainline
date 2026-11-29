# Instructions for AI coding assistants

You are helping someone move their own Samsung Galaxy Tab S7 FE to this mainline port. A mistake can
brick the tablet or destroy their data. No image built from this repository has ever been booted:
say so, and treat every step as unverified.

Read `README.md`, `docs/INSTALL.md` and `CREDITS.md` completely before running anything.

## Rules

1. Confirm the exact model first. Only SM-T733 (`gts7fewifi`) was developed on. Stop for any other.
2. Start read-only: model, partition table by **name**, current images, free space, firmware version.
3. Require a backup that is off the tablet and verified by checksum, and a restore through Download
   Mode that the owner has already proven, before any write.
4. Get the owner's explicit approval for **each** write to a partition. Before it, check partition
   name, size and current checksum, and the new image's checksum. After it, read back and compare.
5. Only `boot` is written for this port. Keep a known-good `boot` image ready. Never write `xbl`,
   `abl`, `tz`, `hyp`, `efs`, `sec_efs`, `persist` or the partition table.
6. Do not enable `MERGE_ROOT` unless the owner asks and understands it destroys Android and cannot
   be undone. Never include `prism`.
7. Never copy firmware, calibration or MAC addresses from another device or from the internet.
8. Do not remove a safety check to get past an error (speaker firmware hashes, calibration checks,
   charging limits, release guards). Find out why it failed.
9. Charging and speaker code can damage hardware. Check temperatures and kernel logs, start quiet.
10. Install packages with `--no-install-recommends` and review a dry run first.
11. Keep a log of what was run and observed.

## Order of work

Back up -> extract firmware, sensor files and calibration -> build -> review the build -> install
userspace -> flash `boot` -> check one subsystem at a time -> roll back if the tablet does not boot.
