<div align="center">

# EgisTec EH575 (`1c7a:0575`) Linux Fingerprint Driver

**Native clean-room `libfprint` driver (`egis0575`) + SIGFM geometric matcher for stock `fprintd` & `pam_fprintd`**

[![Status](https://img.shields.io/badge/status-feature--complete-brightgreen?style=flat-square)](#roadmap-status)
[![Hub CI](https://github.com/OverLoardPro/python-egistec-eh575/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/OverLoardPro/python-egistec-eh575/actions/workflows/ci.yml)
[![Driver CI](https://github.com/OverLoardPro/libfprint-eh0575/actions/workflows/ci.yml/badge.svg?branch=egis0575)](https://github.com/OverLoardPro/libfprint-eh0575/actions/workflows/ci.yml)
[![USB ID](https://img.shields.io/badge/USB_ID-1c7a:0575-blue?style=flat-square)](docs/PROTOCOL.md)
[![Release](https://img.shields.io/badge/release-v1.0.0_%2F_v1.94.100--eh575.1-informational?style=flat-square)](CHANGELOG.md)
[![License](https://img.shields.io/badge/license-MIT_%2F_LGPL--2.1+-lightgrey?style=flat-square)](#license)

</div>

---

## Overview & Status

This project provides **feature-complete** native Linux support for the **EgisTec EH575 (ET510)** small-area (`103×52`) capacitive USB fingerprint sensor (`1c7a:0575`).

The native driver lives in **[`OverLoardPro/libfprint-eh0575`](https://github.com/OverLoardPro/libfprint-eh0575)** (rebased cleanly on upstream `libfprint` `v1.94.100`, branch `egis0575`). It is a drop-in, ABI-compatible (`libfprint-2.so.2`) replacement for `libfprint` that works directly with **stock `fprintd`**, **`pam_fprintd`**, `sudo`, desktop lock screens (GNOME, KDE, Xfce), and suspend/resume — without forking `fprintd`.

> **Migration Notice:** The legacy Python/`open-fprintd` daemon stack under `open-fprintd-eh575/` is **frozen at v0.2.8** and superseded by `libfprint-eh575`. Existing users should switch to `libfprint-eh575` + stock `fprintd` and re-enroll their fingers (see [Migrating from Legacy `open-fprintd-eh575`](#migrating-from-legacy-open-fprintd-eh575)).

### Key Capabilities

- **Clean-room `egis0575` `FpImageDevice` driver:** Full `103×52` (5356-byte) split-transfer readout, `FPI_IMAGE_COLORS_INVERTED` ridge polarity, mandatory per-session empty-sensor background calibration, 3×3 median bad-pixel filtering, 4×2 tile coverage gating (excluding the center 4-quadrant mux seam), touch settling, and 2× bilinear upscaling (`206×104`).
- **SIGFM OpenCV SIFT geometric matcher:** Replaces NBIS Bozorth3 (which cannot reliably match `103×52` frames) with CLAHE preprocessing, border/empty-background/saturated-seam masking, OpenCV 4/5 SIFT + RootSIFT bidirectional matching, 4-DOF rigid-similarity RANSAC, and spatial inlier deduplication.
- **Verified end-to-end on real hardware:** Tested with stock `fprintd-enroll` / `fprintd-verify`, `pam_fprintd` (`sudo` and lock screen), suspend/resume, unit tests, and `umockdev` USB capture replay in CI.

---

## Verified Hardware Benchmark

Evaluated offline with `examples/sigfm-eval` on a private 5-finger × 30-scan live hardware dataset (`150` scans, varied daily finger placement) using the shipped driver defaults (**20 enrollment stages**, **`EGIS0575_SIGFM_THRESHOLD = 13`**):

| Evaluation Mode | Genuine Trials | Impostor Trials | Impostor Accept (FAR) | Genuine Reject (FRR) | Score Distribution |
|---|---:|---:|---:|---:|---|
| **1-vs-1 Pairwise** (threshold `13`) | 2,175 | 9,000 | **0.00%** (0 / 9,000) | 72.87% | Impostor max `8`, Genuine max `142` |
| **20-Template Enrollment** (threshold `13`) | 50 | 600 | **0.00%** (0 / 600) | **6.00%** raw / **~4%** clean\* | Impostor max `10`, Genuine median **`44`** (max `144`) |

*\*One of the 3 raw rejected genuine probes (`left-middle/23.pgm`) was a half-empty crosshair scan captured before the center mux-seam exclusion was added to tile gating. Across thresholds `11`–`15`, 20-template FAR remains `0 / 600` (`0.00%`).*

---

## Installation

### Arch Linux (AUR / Local `makepkg`)

Install `libfprint-eh575` (provides and conflicts with `libfprint`) alongside stock `fprintd`:

```bash
# Option A: Build directly from this repository
git clone https://github.com/OverLoardPro/python-egistec-eh575.git
cd python-egistec-eh575/packaging/libfprint-eh575
makepkg -si
sudo pacman -S --needed fprintd

# Option B: From AUR (once published)
yay -S libfprint-eh575 fprintd
```

### Fedora / RHEL (RPM / COPR)

Build an RPM from [`packaging/libfprint-eh575/libfprint-eh575.spec`](packaging/libfprint-eh575/libfprint-eh575.spec) (provides/conflicts `libfprint`) or install from COPR once enabled, then ensure stock `fprintd` is installed:

```bash
sudo dnf install fprintd
```

### Building from Source (Any Linux Distro)

Requires standard `libfprint` build dependencies plus OpenCV (`opencv5` or `opencv4` via `pkg-config`):

```bash
git clone -b egis0575 https://github.com/OverLoardPro/libfprint-eh0575.git
cd libfprint-eh0575
meson setup build -Ddrivers=default -Ddoc=false -Dgtk-examples=false -Dinstalled-tests=false
meson compile -C build
meson test -C build --suite unit-tests --print-errorlogs
sudo meson install -C build
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=1c7a --attr-match=idProduct=0575
```

---

## Usage & PAM Setup

### Enrolling & Verifying with Stock `fprintd`

Each finger uses **20 enrollment stages** (`EGIS0575_ENROLL_STAGES = 20`) to capture slight shifts and rotations across the small `103×52` sensor:

```bash
# Standard enrollment (vary finger position slightly between presses)
fprintd-enroll

# Optional: display a live [X/20] stage counter without forking fprintd
fprintd-enroll | awk '/enroll-stage-passed/{c++; printf "[%2d/20] %s\n", c, $0; fflush(); next} {print; fflush()}'

# Verify your enrolled finger
fprintd-verify
```

### Enabling `pam_fprintd` for `sudo` and Lock Screens

- **Arch Linux:** Follow the [Arch Wiki `fprint` guide](https://wiki.archlinux.org/title/Fprint) — add `auth sufficient pam_fprintd.so` near the top of `/etc/pam.d/sudo` and your display manager / screen locker PAM config (e.g. `lightdm`, `sddm`, `gdm-fingerprint`, `xfce4-screensaver`, `polkit-1`).
- **Fedora:** Run `sudo authselect enable-feature with-fingerprint` (and `sudo authselect apply-changes`).

---

## Migrating from Legacy `open-fprintd-eh575`

If you previously installed the Python `open-fprintd-eh575` stack, remove it before installing `libfprint-eh575` and stock `fprintd`, then re-enroll your fingers:

```bash
# 1. Stop and remove legacy services/package
sudo systemctl disable --now open-fprintd egis-bridge
sudo pacman -R open-fprintd-eh575   # or `sudo dnf remove open-fprintd-eh575`

# 2. Install libfprint-eh575 + stock fprintd (see Installation above)

# 3. Re-enroll and verify
fprintd-enroll
fprintd-verify
```

*(Legacy templates in `/var/lib/open-fprintd/egis/` are not used by stock `fprintd` and may be deleted once migration is complete.)*

---

## Architecture & Repository Layout

This project is split cleanly into two repositories:

| Repository | Purpose | License |
|---|---|---|
| **[`python-egistec-eh575`](https://github.com/OverLoardPro/python-egistec-eh575)** *(this repo)* | Clean-room USB protocol spec (`docs/PROTOCOL.md`), sanitized USB captures, packaging (`PKGBUILD` / `.SRCINFO` / `.spec`), private dataset & capture-sanitization tools, and the frozen legacy Python prototype (`v0.2.8`) | MIT |
| **[`libfprint-eh0575`](https://github.com/OverLoardPro/libfprint-eh0575)** *(branch `egis0575`)* | Native `libfprint` fork on upstream `v1.94.100`, maintained as separate rebase-ready commits: SIGFM backend + tests, `egis0575` driver + hwdb, and `tests/egis0575/` `umockdev` capture test | LGPL-2.1-or-later |

```text
python-egistec-eh575/
├── .github/workflows/ci.yml      # Hub CI: security unit tests & capture privacy verification
├── docs/PROTOCOL.md              # Clean-room EH575 (1c7a:0575) USB protocol specification
├── packaging/libfprint-eh575/    # Arch AUR (PKGBUILD/.SRCINFO/.install) & Fedora COPR (.spec)
├── tools/
│   ├── sanitize_capture.py       # Zeroes bulk-IN fingerprint image payloads in USB captures
│   └── capture_dataset.sh        # Local private PGM dataset capture helper for sigfm-eval
├── wireshark/
│   ├── sanitized/                # Sanitized Windows USBPcap captures (zeroed image payloads)
│   ├── whello_sheet.csv          # Packet summary export (no payloads)
│   └── 1-6.json                  # USB enumeration descriptors (no payloads)
├── tests/test_security_028.py    # Unit tests for legacy v0.2.8 security & template migration
├── open-fprintd-eh575/           # Frozen legacy Python daemon & protocol prototype (v0.2.8)
├── CHANGELOG.md                  # Release history
└── CONTRIBUTING.md               # Clean-room & biometric privacy guidelines
```

---

## Testing & Accuracy Evaluation

### Native Driver & SIGFM Tests (`libfprint-eh575`)

```bash
# Unit tests (test-sigfm, fpi-device, fpi-ssm, fpi-assembling)
meson test -C build --suite unit-tests --print-errorlogs

# Hardware autosuspend DB sync + umockdev USB capture replay
meson test -C build udev-hwdb egis0575 --print-errorlogs
```

### Hub Security & Privacy Verification (`python-egistec-eh575`)

```bash
python3 -B -m unittest discover -s tests -v
python3 -B tools/sanitize_capture.py --verify wireshark/sanitized/*.pcapng wireshark/sanitized/*.txt
```

### Offline FRR/FAR Dataset Evaluation (Local Only)

```bash
sudo systemctl stop fprintd open-fprintd 2>/dev/null || true
for f in right-index right-middle right-thumb left-index left-middle; do
  sudo bash tools/capture_dataset.sh /path/to/libfprint-eh575/build "$f" 30 ~/eh575-dataset
done
/path/to/libfprint-eh575/build/examples/sigfm-eval ~/eh575-dataset
```

---

## Captures, Clean-Room & Privacy Policy

Raw USB captures and PGM datasets contain real fingerprint images that cannot be revoked. Only sanitized captures (where every device-to-host bulk payload ≥ 64 bytes is overwritten with zeros) and `umockdev` recordings taken with a non-authentication finger may be published. Raw captures, `ghidra_dumps/`, `.npy`/`.npz` templates, and `dataset/` directories are git-ignored and blocked by CI.

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for clean-room rules and `sanitize_capture.py` instructions.

---

## Troubleshooting

| Symptom | Cause & Fix |
|---|---|
| `USB error on device 1c7a:0575 : Resource busy [-6]` | Another daemon (`fprintd` / `open-fprintd`) or a crashed `img-capture` still holds the USB interface. Run `sudo systemctl stop fprintd open-fprintd 2>/dev/null \|\| true` and `sudo pkill -9 -f img-capture`. |
| `enroll-finger-not-centered` during enrollment | Expected behavior from the 4×2 tile coverage gate rejecting a partial edge graze or low-contrast touch (`< 6/8` active tiles or low contrast). Lift briefly and press squarely on the sensor. |
| First press right after opening the sensor is ignored | The driver requires 2 empty frames (~100 ms) on open to calibrate per-session background subtraction. Keep your finger off the sensor for a moment when the prompt starts, then press. |
| `tshark: There is no device named "usbmon1"` (when recording tests) | Load the kernel USB monitor module first: `sudo modprobe usbmon`. |

---

## Roadmap Status

All engineering milestones for native EH575 support are complete:

- [x] **Step 1 — Privacy Purge:** History cleaned via `git filter-repo`; sanitized captures published under `wireshark/sanitized/` with automated `--verify` CI checks.
- [x] **Step 2 — Legacy `open-fprintd-eh575` v0.2.8:** Root-only D-Bus/udev policies, per-UID pickle-free `.npz` storage, safe template migrator, and legacy freeze.
- [x] **Step 3 — Clean-Room Protocol Spec:** [`docs/PROTOCOL.md`](docs/PROTOCOL.md) written and updated with M2/M3 hardware findings (polarity, variance ranges, center mux seam).
- [x] **Milestone 1 — Native `egis0575` Driver & `umockdev` Test:** `FpImageDevice` driver running end-to-end with stock `fprintd` and passing `umockdev` capture replay.
- [x] **Milestone 2 — Background Calibration & Accuracy Harness:** Mandatory empty-sensor background subtraction, 3×3 bad-pixel filter, 4×2 coverage gating, and `sigfm-eval` benchmark harness.
- [x] **Milestone 3 — SIGFM Matcher & System Integration:** Separate rebase-ready SIGFM series achieving 0% FAR and ~4% clean FRR, validated across `sudo`, lock screen, and suspend/resume.
- [x] **Milestone 4 — Packaging, CI & Feature-Complete Release:** Reproducible Arch AUR and Fedora COPR manifests pinned to `v1.94.100-eh575.1`, CI pipelines on both repos, and legacy sunset notices.

---

<details>
<summary><strong>Legacy <code>open-fprintd-eh575</code> (Frozen at v0.2.8)</strong></summary>

The legacy Python user-space daemon (`open-fprintd` + `egis-bridge`) remains in `open-fprintd-eh575/` strictly for reference and protocol prototyping (`egis_driver.py`). New users should install `libfprint-eh575` instead.

- **Upgrading to 0.2.8:** Templates moved from `/var/lib/open-fprintd/egis/<user>_<finger>.npy` (pickled) to `/var/lib/open-fprintd/egis/<uid>/<finger>.npz` (pickle-free, per-UID isolated). Package upgrades and `./install-stable.sh` invoke `/opt/egis-driver/egis-migrate-templates` automatically.
- **Manual / Arch / Fedora legacy scripts:** `./install-stable.sh`, root `PKGBUILD` (`makepkg -si`), and `./build-srpm.sh`.
- **Standalone Python frame debugger:**
  ```bash
  sudo systemctl stop egis-bridge fprintd 2>/dev/null || true
  sudo python3 debug_sensor.py   # writes frames to /tmp/egis_debug
  ```

</details>

---

## License

- **This hub repository (`python-egistec-eh575`):** [MIT License](LICENSE)
- **Native driver fork (`libfprint-eh0575`):** [LGPL-2.1-or-later](https://github.com/OverLoardPro/libfprint-eh0575/blob/egis0575/COPYING)
