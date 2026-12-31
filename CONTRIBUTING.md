# Contributing

Thank you for your interest in contributing to the **EgisTec EH575 (`1c7a:0575`)** Linux driver project! Because this project involves both hardware reverse engineering and sensitive biometric data, all contributions must strictly follow the rules below.

---

## 1. Clean-Room Development Policy (Required)

- **Never** submit, paste, or reference code derived from decompiled vendor binaries, proprietary DLLs, or Ghidra/IDA dumps.
- Driver changes in [`libfprint-eh575`](https://github.com/OverLoardPro/libfprint-eh0575) must be derived solely from:
  - [`docs/PROTOCOL.md`](docs/PROTOCOL.md)
  - The Python protocol prototype (`open-fprintd-eh575/egis_driver/egis_driver.py`)
  - Sanitized USB captures in `wireshark/sanitized/`
  - Direct black-box testing on EH575 hardware

---

## 2. Biometric Privacy Policy (Required)

Fingerprint images cannot be rotated or revoked like a password. **Never commit raw biometric data to either repository.**

Forbidden files (also enforced in `.gitignore` and CI):
- Raw USB captures containing non-zero bulk-IN image frames (`wireshark/raw/`, unsanitized `.pcapng` or Wireshark `.txt` exports)
- Enrolled templates or numpy dumps (`*.npy`, `*.npz`)
- Local evaluation datasets (`dataset/`, `~/eh575-dataset*`, `*.pgm`)
- Decompiled vendor output (`ghidra_dumps/`)

### Contributing USB Captures

Before committing any USB capture to `wireshark/sanitized/`, sanitize and verify it so every device-to-host bulk payload ≥ 64 bytes is overwritten with zeros:

```bash
python3 tools/sanitize_capture.py --audit my_capture.pcapng
python3 tools/sanitize_capture.py -o wireshark/sanitized my_capture.pcapng
python3 tools/sanitize_capture.py --verify wireshark/sanitized/my_capture.pcapng
```

### Contributing `umockdev` Tests

Any `umockdev` regression capture added under `libfprint-eh575/tests/egis0575/` **must** be recorded using a finger that is never used for authentication.

---

## 3. Repository Scope & Fork Commit Hygiene

- **`python-egistec-eh575` (this hub repo):** Protocol documentation, sanitized captures, RE/dataset tools, and distribution packaging (`packaging/libfprint-eh575/`). The legacy Python daemon under `open-fprintd-eh575/` is **frozen at v0.2.8** — only critical security fixes or packaging/documentation updates are accepted there.
- **`libfprint-eh575` (native C/C++ fork):**
  - Keep changes organized into separate, rebase-ready commits on top of upstream `libfprint` release tags:
    1. SIGFM matcher backend (`libfprint/sigfm/`, core plumbing, `tests/test-sigfm.c`, `examples/sigfm-eval.c`)
    2. `egis0575` driver (`libfprint/drivers/egis0575.{c,h}`, meson/hwdb registration)
    3. `tests/egis0575/` `umockdev` regression test
  - Preserve full `libfprint-2.so.2` ABI compatibility so stock `fprintd` works without rebuilding or forking `fprintd`.

---

## 4. Verification Checklist Before Opening a PR

### In `python-egistec-eh575`

```bash
python3 -B -m unittest discover -s tests -v
python3 -B tools/sanitize_capture.py --verify wireshark/sanitized/*.pcapng wireshark/sanitized/*.txt
bash -n tools/capture_dataset.sh install-stable.sh build-srpm.sh
```

### In `libfprint-eh575`

```bash
meson setup build -Ddrivers=default -Ddoc=false -Dgtk-examples=false -Dinstalled-tests=false
meson compile -C build
meson test -C build --suite unit-tests --print-errorlogs
meson test -C build udev-hwdb egis0575 --print-errorlogs
```

If you modify SIGFM parameters or `egis0575` image processing, also verify FRR/FAR on a private multi-finger local dataset with `examples/sigfm-eval` and report the summary metrics (never the images) in your PR description.
