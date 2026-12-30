# python-egistec-eh575 (`open-fprintd-eh575`)

> **Legacy — superseded by `libfprint-eh575`:** The Python/`open-fprintd` daemon stack in `open-fprintd-eh575/` is frozen at **v0.2.8** (security maintenance release) while active driver development moves to a native C `libfprint` driver (`egis0575`) used with stock `fprintd`. `egis_driver.py` remains in this repository as a protocol-prototyping reference alongside `docs/PROTOCOL.md` and sanitized captures.

Experimental Linux user-space driver, OpenCV SIFT/FLANN matcher, and `open-fprintd` D-Bus service/bridge for the **EgisTec EH575 (ET510)** USB fingerprint sensor (`1c7a:0575`).

> **Upgrading to 0.2.8:** Templates moved from `/var/lib/open-fprintd/egis/<user>_<finger>.npy` (pickled) to `/var/lib/open-fprintd/egis/<uid>/<finger>.npz` (pickle-free, per-UID isolated). Package upgrades and `install-stable.sh` run `/opt/egis-driver/egis-migrate-templates` automatically; if a legacy file fails conversion, re-enroll with `fprintd-enroll`.

## Repository Layout

```text
.
├── open-fprintd-eh575/          # Core installable package
│   ├── bin/
│   │   ├── open-fprintd         # D-Bus manager daemon (net.reactivated.Fprint)
│   │   ├── egis-bridge          # Hardware bridge daemon (io.github.uunicorn.Fprint.Device.Egis)
│   │   └── egis-migrate-templates # One-time root-only .npy -> .npz template migrator
│   ├── egis_driver/
│   │   ├── egis_driver.py       # PyUSB sensor driver for 1c7a:0575
│   │   └── fingerprint_matcher.py # SIFT + FLANN + RANSAC template matcher
│   ├── openfprintd/             # open-fprintd manager, device proxy, and Polkit helpers
│   ├── 70-egis-eh575.rules      # udev rule for USB device 1c7a:0575
│   ├── egis-bridge.service      # systemd unit for egis-bridge
│   ├── open-fprintd.service     # systemd unit for open-fprintd
│   ├── io.github.uunicorn.Fprint.Device.Egis.conf # D-Bus policy for bridge service
│   ├── net.reactivated.fprint.policy # Polkit policy
│   └── setup.py
├── debug_sensor.py              # Standalone sensor frame capture debugger
├── install-stable.sh            # Manual installer (installs into /opt/egis-driver)
├── PKGBUILD / .SRCINFO          # Arch Linux packaging
├── open-fprintd-eh575.spec      # Fedora / RPM packaging
├── build-srpm.sh                # Helper script to package tarball and build SRPM
├── docs/
│   └── PROTOCOL.md              # Clean-room EH575 USB protocol specification
├── tools/
│   └── sanitize_capture.py      # Strips fingerprint image payloads from USB captures
└── wireshark/
    ├── sanitized/               # Windows USBPcap captures with image payloads zeroed
    ├── whello_sheet.csv         # Packet summary export (no payloads)
    └── 1-6.json                 # Enumeration packets (no payloads)
```

## Captures & Privacy

Raw captures of this sensor contain images of real fingerprints, which cannot be revoked like a password. Only sanitized captures are published: every device-to-host bulk payload of 64 bytes or more (the 5120 + 236-byte image transfers) is zeroed, while command bytes, short register responses, timing, transfer lengths, and the host's 5356-byte calibration upload (`73 14 ec`) are kept.

To contribute a capture:

```bash
python3 tools/sanitize_capture.py --audit my_capture.pcapng
python3 tools/sanitize_capture.py -o wireshark/sanitized my_capture.pcapng
python3 tools/sanitize_capture.py --verify wireshark/sanitized/my_capture.pcapng
```

Raw captures, decompiled vendor code, and fingerprint datasets are git-ignored and must never be committed.

## Dependencies

* Python 3
* `python-dbus` / `python3-dbus`
* `python-gobject` / `python3-gobject`
* `python-numpy` / `python3-numpy`
* `python-opencv` / `python3-opencv`
* `python-pyusb` / `python3-pyusb`
* `polkit` and `dbus`

## Installation

### Manual Install (`/opt/egis-driver`)

Run from anywhere in the repository:

```bash
./install-stable.sh
```

This installs the executables and Python packages into `/opt/egis-driver`, creates the fingerprint template directory at `/var/lib/open-fprintd/egis` (`0700`), installs the udev/D-Bus/Polkit/systemd configuration files, and enables `open-fprintd.service` and `egis-bridge.service`.

### Arch Linux

```bash
makepkg -si
```

### Fedora / RPM (SRPM)

```bash
./build-srpm.sh
```

## Debugging the Sensor

Stop `egis-bridge` first so it releases the USB device, then run `debug_sensor.py` as root (or a user with USB access):

```bash
sudo systemctl stop egis-bridge
sudo python3 debug_sensor.py
```

Captured frames are saved to `/tmp/egis_debug`.

## License

[MIT](LICENSE)
