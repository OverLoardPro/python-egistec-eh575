# Changelog

All notable changes to the **EgisTec EH575 (`1c7a:0575`)** Linux driver project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0] - 2026-12-31 — Feature-Complete Native `libfprint-eh575`

Designates the native C `libfprint` driver (`egis0575`) and SIGFM matcher stack in [`libfprint-eh575`](https://github.com/OverLoardPro/libfprint-eh0575) (`v1.94.100-eh575.1`) as **feature-complete**, replacing the legacy Python `open-fprintd-eh575` daemon stack.

### Added
- **Native `libfprint-eh575` fork (`v1.94.100-eh575.1`):**
  - Clean-room `FpImageDevice` driver (`egis0575`) for USB ID `1c7a:0575` with full `103×52` (5356-byte) split-transfer readout, `FPI_IMAGE_COLORS_INVERTED` ridge polarity, mandatory per-session empty-sensor background calibration (2–4 frames), 3×3 median bad-pixel filtering, 4×2 tile coverage gating (excluding the center 4-quadrant mux seam), 5-frame touch settling, partial-scan retry reporting (`FP_DEVICE_RETRY_CENTER_FINGER`), and 2× bilinear upscaling (`206×104`).
  - Optional **SIGFM** matcher backend (`libfprint/sigfm/`) using CLAHE preprocessing, border/background/saturated-seam masking, OpenCV 4/5 SIFT + RootSIFT bidirectional matching, 4-DOF rigid-similarity RANSAC, and spatial inlier deduplication while keeping full `libfprint-2.so.2` ABI compatibility with stock `fprintd`.
  - Verified hardware benchmark (5 fingers × 30 scans, 20-template holdout split, threshold `13`; shipped with `30` enrollment stages): **0.00% FAR** across 9,000 pairwise and 600 multi-template impostors, **~4% clean / 6.0% raw FRR** (genuine median score `44`), plus live `fprintd`, `pam_fprintd`, `sudo`, desktop lock screen, and suspend/resume validation.
  - Unit tests (`tests/test-sigfm.c`), offline accuracy evaluator (`examples/sigfm-eval.c`), and `umockdev` USB capture regression test (`tests/egis0575/`).
- **Clean-room USB protocol specification:** `docs/PROTOCOL.md` covering framing, opcodes, init/capture sequences, hardware variance/polarity/mux-seam findings, and coverage-gated capture strategy.
- **Distribution packaging:** Reproducible Arch Linux (`packaging/libfprint-eh575/PKGBUILD`, `.SRCINFO`, `.install`) and Fedora/COPR (`packaging/libfprint-eh575/libfprint-eh575.spec`) manifests pinned to `v1.94.100-eh575.1`.
- **Developer & privacy tooling:** `tools/capture_dataset.sh` for local private PGM capture, GitHub Actions CI workflows on both repositories, and `CONTRIBUTING.md`.

### Changed
- Reorganized `libfprint-eh575` (`egis0575` branch) into clean, rebase-ready commits separated by subsystem (SIGFM backend, `egis0575` driver, `umockdev` test, CI/docs) on top of upstream `v1.94.100`.
- Overhauled `README.md` with benchmark metrics, Arch/Fedora/source installation instructions, PAM usage tips, migration steps, troubleshooting, and completed roadmap status.

---

## [0.2.8] - 2026-12-31 — Legacy Python Stack Security Release & Freeze

Final release of the legacy Python `open-fprintd-eh575` stack before freezing it in favor of native `libfprint-eh575`.

### Security
- Restricted `io.github.uunicorn.Fprint.Device.Egis.conf` D-Bus policy and added runtime root-sender verification on every `egis-bridge` D-Bus method.
- Tightened `70-egis-eh575.rules` udev permissions to `MODE="0600"` (root-only).
- Replaced pickled per-username `.npy` templates with pickle-free, per-UID `.npz` templates at `/var/lib/open-fprintd/egis/<uid>/<finger>.npz`, eliminating username prefix collisions and unsafe deserialization.
- Added root-only template migrator (`egis-migrate-templates`) that safely converts legacy `.npy` files and quarantines malformed or malicious pickles.
- Purged decompiled vendor dumps and raw biometric USB captures from repository history; published zeroed captures in `wireshark/sanitized/` with `tools/sanitize_capture.py`.

### Added
- Unit test suite (`tests/test_security_028.py`) verifying D-Bus policy, udev permissions, UID isolation, pickle rejection, and legacy template migration.

### Deprecated
- Froze `open-fprintd-eh575/` at v0.2.8; superseded by native `libfprint-eh575` with stock `fprintd`.
