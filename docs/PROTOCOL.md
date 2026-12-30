# EgisTec EH575 (`1c7a:0575`) USB Protocol Specification

This document describes the wire protocol observed for the **EgisTec EH575** USB fingerprint sensor (`1c7a:0575`). It is derived solely from the working Python prototype (`open-fprintd-eh575/egis_driver/egis_driver.py`) and the sanitized USB captures under `wireshark/` (`wireshark/1-6.json`, `wireshark/sanitized/*.pcapng`). It serves as the reference specification for the native C `libfprint` (`egis0575`) driver.

---

## 1. USB Hardware & Descriptors

Observed in `wireshark/1-6.json`:

| Field | Value |
|---|---|
| `idVendor` | `0x1c7a` (LighTuning / Egis Technology) |
| `idProduct` | `0x0575` |
| `bcdDevice` | `0x1072` |
| `bcdUSB` | `0x0200` (USB 2.0 High-Speed) |
| Device / Interface Class | `0xff` (Vendor Specific), Subclass `0xff`, Protocol `0x00` |
| Configuration | `1` (bus-powered, remote wakeup `0xa0`, `bMaxPower = 50` → 100 mA) |

### Endpoints (Interface 0)

| Endpoint | Direction | Transfer Type | Max Packet Size | Role |
|---|---|---|---|---|
| `0x01` | OUT | Bulk | 512 B | Commands and calibration table uploads |
| `0x82` | IN | Bulk | 512 B | Command responses and raw sensor frames |
| `0x83` | IN | Interrupt | 16 B (interval 8) | Unused in observed captures |
| `0x84` | IN | Interrupt | 16 B (interval 8) | Unused in observed captures |

---

## 2. Packet Framing

All command transactions run synchronously over Bulk OUT (`0x01`) and Bulk IN (`0x82`):

- **Host → Device (Request):** starts with the 4-byte ASCII prefix `"EGIS"` (`45 47 49 53`), followed by a 1-byte opcode and opcode-specific arguments.
- **Device → Host (Control Response):** starts with the reversed 4-byte ASCII prefix `"SIGE"` (`53 49 47 45`), followed by echoed address/length fields, a **status byte at offset 6** (`0x01` = success), and optional payload bytes.
- **Device → Host (Image Data):** opcode `0x64` returns raw unsigned 8-bit grayscale pixels with **no** `"SIGE"` header.

> **Capture note on byte 6 of `0x60` requests:** In Windows captures, the 7th byte of a single-register read (`EGIS 60 <reg> <xx>`) carries leftover bytes from the previous command buffer (`fc`, `06`, `66`, `20`, `02`, `03`). The device ignores this byte; new implementations should send `0x00`.

### Observed Opcodes

| Opcode | Request (EP `0x01`) | Response (EP `0x82`) | Meaning |
|---|---|---|---|
| `0x60` | `EGIS 60 <reg> <00>` (7 B) | `SIGE <reg> <val> <status>` (7 B) | Read single register `<reg>` |
| `0x61` | `EGIS 61 <reg> <val>` (7 B) | `SIGE <reg> <val> <status>` (7 B) | Write single register `<reg> = <val>` |
| `0x62` | `EGIS 62 <reg> <len>` (7 B) | `SIGE <reg> <len> <status> <data[len]>` (7 + `len` B) | Burst read `len` registers starting at `<reg>` |
| `0x63` | `EGIS 63 <reg> <len> <data[len]>` (7 + `len` B) | `SIGE <reg> <len> <status> <data[len]>` (7 + `len` B) | Burst write `len` registers starting at `<reg>` |
| `0x64` | `EGIS 64 <len_hi> <len_lo>` (7 B) | `<len>` raw image bytes (no `SIGE` header) | Trigger capture and read `len` bytes (`0x14ec` = 5356 B) |
| `0x71` | `EGIS 71 <addr> <len> <data[len]>` (7 + `len` B) | `SIGE <addr> <len> <status> <data[len]>` (7 + `len` B) | Extended/detect-mode register write (`len = 2` or `6`) |
| `0x73` | `EGIS 73 <len_hi> <len_lo>` (7 B), then raw `<len>` B Bulk OUT | `SIGE <len_hi> <len_lo> <status>` (7 B) | Host → Device bulk data upload (`0x14ec` = 5356 B) |
| `0x97` | `EGIS 97 00 00` (7 B) | `SIGE 00 00 <status>` (7 B) | Soft reset (wait for reg `0x00 == 0xaa`) |

Every control response should be verified for:
1. Length ≥ 7 bytes (or exact expected length for the opcode).
2. Prefix equals `"SIGE"` (`53 49 47 45`).
3. Byte 6 (`status`) equals `0x01`.

---

## 3. Frame Geometry

- **Dimensions:** `103 × 52` pixels (`0x67 × 0x34`), 8-bit unsigned grayscale (`uint8`).
- **Frame size:** `103 × 52 = 5356` bytes (`0x14ec`).
- **USB transfer layout:** Request `45 47 49 53 64 14 ec` instructs the sensor to stream `0x14ec` (5356) bytes. On the wire, the host receives this in two Bulk IN transfers: **5120 bytes** (10 × 512 B USB packets) followed by **236 bytes** (a short packet terminating the transfer).
- **Important bug in the Python prototype:** `egis_driver.py` sets `IMG_HEIGHT = 50` (5150 bytes), reads once with a 10000-byte buffer, and discards the trailing 236-byte transfer in a "drain" read, losing the bottom 2 rows of the sensor. The C `libfprint` driver MUST read the full **5356 bytes** (accumulating transfers until 5356 bytes are received or a short packet ends the frame early) and set `img_width = 103`, `img_height = 52`.

---

## 4. Initialization Sequence

### 4.1 Proven Python Prototype Sequence (Milestone 1 Baseline)

The sequence in `open-fprintd-eh575/egis_driver/egis_driver.py` reliably brings the sensor into capture mode on real hardware without uploading a calibration table. It consists of four blocks:

#### Stage A — Pre-reset wake / patch
```text
60 00 06   # read reg 0x00 (expected 0xaa)
60 01 06   # read reg 0x01
60 40 06   # read reg 0x40
61 0a f4   # write reg 0x0a = 0xf4
61 0c 44   # write reg 0x0c = 0x44
61 40 00   # write reg 0x40 = 0x00
60 40 00   # verify reg 0x40 == 0x00
71 02 02 01 0c
61 0c 22
61 0b 03
61 0a fc
60 00 fc   # read reg 0x00
60 01 fc   # read reg 0x01
60 41 fc   # read reg 0x41 (note: Windows captures omit this read)
```

#### Stage B — Soft reset and readiness poll
```text
97 00 00   # soft reset
# Poll reg 0x00 until value == 0xaa (Windows captures take ~12 polls;
# the Python prototype hardcodes 5 reads with 2 ms sleep).
60 00 00   # repeat up to e.g. 30 attempts (2 ms delay) until resp[5] == 0xaa
60 01 00   # read reg 0x01 (observed 0x01)
```

#### Stage C — Core analog/clock configuration
```text
61 0a fd
61 35 02
61 80 00
60 80 00   # read reg 0x80 (observed 0x02)
61 0a fc
63 01 02 0f 03
61 0c 22
61 09 83
63 26 06 06 60 06 05 2f 06
61 0a f4
61 0c 44
61 50 03
60 50 03   # read reg 0x50 (observed 0x82)
```

*(In Windows captures, the 5356-byte `73 14 ec` calibration table upload occurs right here, between `60 50 03` and `60 40 ec` — see Section 6.)*

#### Stage D — Capture window & gain configuration
```text
60 40 ec   # read reg 0x40 (observed 0x00)
61 0c 22
61 0b 03
61 0a fc
60 40 fc   # read reg 0x40 (observed 0x00)
63 09 0b 83 24 00 44 0f 08 20 20 01 05 12
63 26 06 06 60 06 05 2f 06
61 23 00
61 24 33
61 20 00
61 21 66
60 00 66   # read reg 0x00 (observed 0xaa)
60 01 66   # read reg 0x01 (observed 0x00)
```

*(Note: registers `0x20`–`0x24` appear to configure the sensor readout window: `0x21 = 0x66` = `102 = 103 - 1` (`IMG_WIDTH - 1`) and `0x24 = 0x33` = `51 = 52 - 1` (`IMG_HEIGHT - 1`), with start coordinates `0x20 = 0x00` and `0x23 = 0x00`!)*

---

## 5. Per-Frame Re-Arm & Capture Cycle

Before each frame capture, the host re-arms the sensor and triggers a `0x14ec`-byte readout:

```text
# 1. Re-arm (skipped before the very first frame right after Stage D in Windows captures)
61 2d 20
60 00 20   # read reg 0x00 (observed 0xaa)
60 01 20   # read reg 0x01 (observed 0x00)

# 2. Prepare capture
63 2c 02 00 57
60 2d 02   # read reg 0x2d (observed 0x47)
62 67 03   # burst read 3 bytes at reg 0x67 (observed e.g. 5d 64 5f; fluctuates slightly per frame)
# (Windows captures also read 60 0f 03 -> 0x20 on the first frame only)
63 2c 02 00 13
60 00 02   # read reg 0x00 (observed 0xab = armed/capture-ready)

# 3. Trigger & read full 103x52 frame
64 14 ec   # request 5356 bytes
<- EP 0x82: 5120 bytes
<- EP 0x82:  236 bytes
```

Notice register `0x00` transitions from `0xaa` (idle ready) to `0xab` right after `63 2c 02 00 13`, confirming the sensor is armed for the `0x64` readout.

---

## 6. Calibration & Differences from Windows Captures

Comparing `egis_driver.py` against `wireshark/sanitized/windows-helllo.pcapng` and `egis0575_1.txt.pcapng` shows four differences to reconcile in Milestone 2:

1. **Reset polling (`60 00 00`):** Windows polls register `0x00` in a loop until the returned value is `0xaa` (12 polls observed in both `egis0575_1` and `windows-helllo`), rather than a fixed count of 5 reads.
2. **Host→Device bulk upload (`73 14 ec`):** Immediately after `60 50 03` in Stage C, the Windows driver sends `EGIS 73 14 ec` followed by a 5356-byte (`103 × 52`) Bulk OUT transfer and receives `SIGE 14 ec 01`. The payload bytes are identical across separate Windows sessions (values clustered in `24..40`, mean `30.9`), consistent with a per-sensor fixed-pattern/offset calibration table. Without it, frames still capture cleanly in the Python prototype, though image uniformity may improve with either this table or host-side background subtraction.
3. **First-frame `60 0f 03` read:** Observed once on the first capture after init (`resp[5] == 0x20`), not repeated on subsequent frames.
4. **Hardware finger-detect mode (`71 45 06 ...`):** Between active capture bursts, Windows writes a different analog block (`63 09 0b 83 f4 03 44 03 0c 17 20 01 0a 72`), switches `63 01 02 0c 03`, sends `71 45 06 00 a3 87 13 00 03`, and polls `60 01 ..` (`reg 0x01`) while idle until a finger event occurs.

---

## 7. Finger Detection & Host-Side Calibration (C Driver Strategy)

- **Milestone 1 (polling):** Use an `FpImageDevice` SSM polling loop modeled on upstream `egis0570`: capture a `103 × 52` frame, compute pixel standard deviation (contrast), and report finger-present when `stddev >= 31.0` (the threshold proven in `egis_driver.py`) and finger-absent after 2 consecutive below-threshold frames. Reuse the triggering frame directly rather than capturing a second frame.
- **Milestone 2 (in-memory session calibration):** On device open (with no finger present), capture an empty-sensor background frame (`103 × 52`) in memory, subtract it from subsequent finger frames (re-centering around mid-gray and clamping to `0..255`), and replace isolated bad pixels (outliers relative to their 3×3 neighborhood) with the local median before passing the image to `libfprint`.

---

## 8. Open Unknowns

The following details are not yet fully understood from the sanitized captures and should be investigated in Milestone 2:

- Exact register map for the 11-byte burst `63 09 0b ...` (gain, VRV/offset, integration time — note the two variants observed: `83 24 00 44 0f 08 20 20 01 05 12` during capture vs `83 f4 03 44 03 0c 17 20 01 0a 72` before detect mode).
- Exact meaning of the 3 bytes returned by `62 67 03` (fluctuates slightly per frame, e.g., `5d 64 5f`, `5d 67 60`, `5d 65 60` — possibly sensor temperature/DC offset or ADC telemetry).
- How the Windows driver derives the 5356-byte `73 14 ec` table on first calibration, and whether omitting it affects FRR once host-side background subtraction is enabled.
- Exact exit condition of the `60 01 ..` hardware detect poll loop (`71 45 06 00 a3 87 13 00 03`) and whether interrupt endpoints `0x83`/`0x84` are ever used on suspend/wakeup.
- Suspend/resume behavior: whether a simple re-run of Stage A–D on resume always recovers the sensor without a USB port reset.
