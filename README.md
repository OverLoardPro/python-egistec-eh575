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

## Installation & Setup Guide

Follow these steps to install `libfprint-eh575`, enroll your fingerprints, and enable fingerprint authentication for `sudo` and your lock screen.

> **Already using legacy `open-fprintd-eh575`?** Remove it first — see [Migrating from Legacy `open-fprintd-eh575`](#migrating-from-legacy-open-fprintd-eh575) below before starting Step 2.

---

### Step 1: Verify Your Sensor Hardware

Confirm your laptop has the EgisTec EH575 sensor (`1c7a:0575`):

```bash
lsusb | grep -i 1c7a:0575
```

You should see output similar to:

```text
Bus 001 Device 003: ID 1c7a:0575 LighTuning Technology Inc. EgisTec EH575
```

---

### Step 2: Install `libfprint-eh575` and Stock `fprintd`

`libfprint-eh575` is a drop-in, ABI-compatible replacement for `libfprint`. Pick the instructions for your distribution:

#### Arch Linux / EndeavourOS / Manjaro

**Option A — Build & install directly from this repository:**

```bash
# Ensure base build tools and git are installed
sudo pacman -S --needed base-devel git

# Clone this repo and build the Arch package
git clone https://github.com/OverLoardPro/python-egistec-eh575.git
cd python-egistec-eh575/packaging/libfprint-eh575
makepkg -si
# If pacman asks to replace stock `libfprint` with `libfprint-eh575`, answer `y`.

# Install stock fprintd
sudo pacman -S --needed fprintd
```

**Option B — From AUR (once published):**

```bash
yay -S libfprint-eh575 fprintd
# or: paru -S libfprint-eh575 fprintd
```

#### Fedora / RHEL-based

```bash
# Install RPM build tools
sudo dnf install -y rpm-build rpmdevtools dnf-plugins-core
rpmdev-setuptree

# Fetch spec, source tarball, and build dependencies
git clone https://github.com/OverLoardPro/python-egistec-eh575.git
cp python-egistec-eh575/packaging/libfprint-eh575/libfprint-eh575.spec ~/rpmbuild/SPECS/
spectool -g -R ~/rpmbuild/SPECS/libfprint-eh575.spec
sudo dnf builddep -y ~/rpmbuild/SPECS/libfprint-eh575.spec

# Build and install (replaces stock libfprint cleanly)
rpmbuild -bb ~/rpmbuild/SPECS/libfprint-eh575.spec
sudo dnf install -y --allowerasing ~/rpmbuild/RPMS/$(uname -m)/libfprint-eh575-[0-9]*.rpm fprintd
```

#### Ubuntu / Debian / Pop!_OS / Linux Mint (Build from Source)

```bash
# 1. Install build dependencies, OpenCV 4, and stock fprintd + PAM module
sudo apt update
sudo apt install -y \
  git meson ninja-build gcc g++ pkg-config \
  libglib2.0-dev libgusb-dev libgudev-1.0-dev libpixman-1-dev \
  libssl-dev libopencv-dev libcairo2-dev \
  gobject-introspection libgirepository1.0-dev udev systemd-dev \
  fprintd libpam-fprintd

# 2. Clone the driver fork and build
git clone -b egis0575 https://github.com/OverLoardPro/libfprint-eh0575.git
cd libfprint-eh0575
meson setup build --prefix=/usr -Ddrivers=default -Ddoc=false -Dgtk-examples=false -Dinstalled-tests=false
meson compile -C build
meson test -C build --suite unit-tests --print-errorlogs

# 3. Install system-wide and reload udev / fprintd
sudo meson install -C build
sudo ldconfig
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=1c7a --attr-match=idProduct=0575
sudo systemctl restart fprintd
```

#### Other Linux Distributions (Generic Source Build)

Install standard `libfprint` build dependencies (`meson >= 0.62`, `ninja`, `gcc`/`g++`, `glib2 >= 2.68`, `libgusb >= 0.2.0`, `libgudev`, `pixman`, `openssl >= 3.0`, `gobject-introspection`, `udev`, `cairo`) plus **OpenCV 4 or 5** (`opencv5` or `opencv4` via `pkg-config`) and stock `fprintd`, then run steps 2–3 from the Ubuntu/Debian section above.

---

### Step 3: Enroll & Verify Your Fingerprints

First confirm that `fprintd` detects the sensor:

```bash
fprintd-list "$USER"
```

You should see `Egis Technology Inc. (aka. LighTuning) EH575` listed under `found 1 devices`.

Now enroll a finger. Because the EH575 is a small `103×52` sensor, enrollment takes **20 presses** (`EGIS0575_ENROLL_STAGES = 20`):

```bash
# Option A: Standard enrollment (default: right-index-finger)
fprintd-enroll

# Option B: Enroll with a live [X/20] progress counter
fprintd-enroll | awk '/enroll-stage-passed/{c++; printf "[%2d/20] %s\n", c, $0; fflush(); next} {print; fflush()}'

# Enroll additional fingers by name (e.g. left-index-finger, right-middle-finger, right-thumb)
fprintd-enroll -f left-index-finger
```

**Tips for the best match rate:**
- Wait a split second after the prompt starts before your first touch so the driver can capture 2 empty background calibration frames (~100 ms).
- Press firmly and squarely across the center of the sensor. If you see `enroll-finger-not-centered`, lift briefly and re-center — that is the partial-graze quality gate working as intended.
- Shift and rotate your finger slightly across the 20 samples to cover how you naturally press it day to day.

Test verification with both your enrolled finger and an unenrolled finger:

```bash
fprintd-verify
```

Your enrolled finger should return `Verify result: verify-match (done)`, and any other finger should return `verify-no-match`.

---

### Step 4: Enable Fingerprint Auth for `sudo` & Lock Screens (PAM)

> **Safety tip:** Before editing `/etc/pam.d/*` manually, keep a second terminal open with an active `sudo -i` root shell so you can easily revert a typo.

#### Ubuntu / Debian
```bash
sudo pam-auth-update
```
Enable **Fingerprint authentication** in the menu and select **OK**.

#### Fedora
```bash
sudo authselect enable-feature with-fingerprint
sudo authselect apply-changes
```

#### Arch Linux
Follow the [Arch Wiki `fprint` guide](https://wiki.archlinux.org/title/Fprint). To enable fingerprint auth for `sudo`, add `auth sufficient pam_fprintd.so` as the first `auth` rule in `/etc/pam.d/sudo`:

```text
#%PAM-1.0
auth      sufficient pam_fprintd.so
auth      include    system-auth
account   include    system-auth
session   include    system-auth
```

You can apply the same `auth sufficient pam_fprintd.so` line to your screen locker / display manager / Polkit PAM files (for example `/etc/pam.d/polkit-1`, `/etc/pam.d/lightdm`, `/etc/pam.d/sddm`, `/etc/pam.d/xfce4-screensaver`, or `/etc/pam.d/kde`). GNOME (`gdm`) supports `fprintd` automatically through **Settings → Users → Fingerprint Login**.

#### Verify `sudo` Integration
Open a **new** terminal window and run:

```bash
sudo -k && sudo true
```

You should be prompted to touch the fingerprint reader (and fall back to your password if it fails or times out).

---

### Uninstalling / Reverting to Stock `libfprint`

- **Arch Linux:** `sudo pacman -S libfprint` (replaces `libfprint-eh575`)
- **Fedora:** `sudo dnf swap libfprint-eh575 libfprint`
- **Source install:** Run `sudo ninja -C build uninstall && sudo ldconfig` inside your `libfprint-eh0575` build directory, then reinstall your distro's `libfprint` package.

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
