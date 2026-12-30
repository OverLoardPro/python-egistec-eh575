#!/usr/bin/env python3
"""Strip fingerprint image payloads from EH575 USB captures.

Raw captures of the sensor contain frames of real fingerprints (biometric
data). This tool keeps everything that matters for protocol work -- packet
order, timing, command bytes, short register responses, transfer lengths --
and overwrites large bulk payloads with zeros of the same length.

Supported inputs:
  * .pcapng  USBPcap captures (link type 249), parsed with the stdlib only.
  * .txt     Wireshark "Export Packet Dissections -> As Plain Text" files;
             long "Leftover Capture Data" hex fields are zeroed.

Usage:
  sanitize_capture.py --audit FILE...            # report payload size histogram
  sanitize_capture.py -o OUTDIR FILE...          # write sanitized copies
  sanitize_capture.py --verify FILE...           # fail if large payloads remain
"""
import argparse
import collections
import os
import re
import struct
import sys

LINKTYPE_USBPCAP = 249
BLOCK_SHB = 0x0A0D0D0A
BLOCK_IDB = 0x00000001
BLOCK_OPB = 0x00000002  # obsolete Packet Block
BLOCK_SPB = 0x00000003
BLOCK_EPB = 0x00000006
BYTE_ORDER_MAGIC = 0x1A2B3C4D

USB_XFER_NAMES = {0: "iso", 1: "intr", 2: "ctrl", 3: "bulk"}

# Payloads at or above this size are treated as image data. EH575 commands are
# <= 18 bytes and register responses <= 13 bytes; image transfers are 5120 and
# 236 bytes (Wireshark text exports truncate them to ~105 bytes).
DEFAULT_THRESHOLD = 64


class CaptureError(Exception):
    pass


# --------------------------------------------------------------------------
# pcapng
# --------------------------------------------------------------------------

def _iter_blocks(buf):
    """Yield (offset, block_type, block_len, endian) for every pcapng block."""
    off = 0
    endian = "<"
    while off < len(buf):
        if len(buf) - off < 12:
            raise CaptureError(f"truncated block header at offset {off}")
        (btype,) = struct.unpack_from("<I", buf, off)  # SHB type is endian-neutral
        if btype == BLOCK_SHB:
            (magic,) = struct.unpack_from("<I", buf, off + 8)
            if magic == BYTE_ORDER_MAGIC:
                endian = "<"
            elif magic == struct.unpack(">I", struct.pack("<I", BYTE_ORDER_MAGIC))[0]:
                endian = ">"
            else:
                raise CaptureError(f"bad byte-order magic at offset {off}")
        (btype, blen) = struct.unpack_from(endian + "II", buf, off)
        if blen < 12 or blen % 4 or off + blen > len(buf):
            raise CaptureError(f"bad block length {blen} at offset {off}")
        (trailer,) = struct.unpack_from(endian + "I", buf, off + blen - 4)
        if trailer != blen:
            raise CaptureError(f"block length mismatch at offset {off}")
        yield off, btype, blen, endian
        off += blen


def _packet_regions(buf):
    """Yield (data_offset, caplen, linktype) for every packet in the capture."""
    interfaces = []
    for off, btype, blen, endian in _iter_blocks(buf):
        if btype == BLOCK_SHB:
            interfaces = []  # interface ids are scoped to a section
        elif btype == BLOCK_IDB:
            (linktype, _reserved, snaplen) = struct.unpack_from(endian + "HHI", buf, off + 8)
            interfaces.append((linktype, snaplen))
        elif btype == BLOCK_EPB:
            (iface, _tsh, _tsl, caplen, _olen) = struct.unpack_from(endian + "IIIII", buf, off + 8)
            yield off + 28, caplen, interfaces[iface][0]
        elif btype == BLOCK_OPB:
            (iface, _drops, _tsh, _tsl, caplen, _olen) = struct.unpack_from(endian + "HHIIII", buf, off + 8)
            yield off + 28, caplen, interfaces[iface][0]
        elif btype == BLOCK_SPB:
            (olen,) = struct.unpack_from(endian + "I", buf, off + 8)
            linktype, snaplen = interfaces[0]
            caplen = min(olen, snaplen) if snaplen else olen
            yield off + 12, caplen, linktype


def _usbpcap_payload(buf, data_off, caplen):
    """Parse a USBPcap pseudo-header (always little-endian).

    Returns (payload_offset, payload_len, endpoint, transfer_type, is_in).
    """
    if caplen < 27:
        return None
    (hdr_len, _irp, _status, _func, info, _bus, _dev, endpoint, transfer, data_len) = \
        struct.unpack_from("<HQIHBHHBBI", buf, data_off)
    if hdr_len > caplen:
        return None
    payload_len = min(data_len, caplen - hdr_len)
    # Direction: the endpoint address bit 7 says IN; the data actually flows
    # device->host only on the completion (info bit 0 = PDO->FDO).
    is_in = bool(endpoint & 0x80)
    return data_off + hdr_len, payload_len, endpoint, transfer, is_in


def scan_pcapng(buf, threshold, include_out=False):
    """Return (histogram, large_regions). large_regions: list of (offset, length).

    Only device->host (IN) payloads are image data. The single 5356-byte
    host->device transfer after `73 14 ec` is the sensor calibration table the
    Windows driver uploads; it is identical across sessions and is kept unless
    include_out is set.
    """
    hist = collections.Counter()
    large = []
    for data_off, caplen, linktype in _packet_regions(buf):
        if linktype != LINKTYPE_USBPCAP:
            hist[("non-usbpcap", linktype, caplen)] += 1
            continue
        parsed = _usbpcap_payload(buf, data_off, caplen)
        if parsed is None:
            continue
        p_off, p_len, ep, xfer, is_in = parsed
        if p_len == 0:
            continue
        key = (USB_XFER_NAMES.get(xfer, str(xfer)), "IN" if is_in else "OUT", f"ep{ep:#04x}", p_len)
        hist[key] += 1
        if xfer in (1, 3) and p_len >= threshold and (is_in or include_out):
            large.append((p_off, p_len))
    return hist, large


def sanitize_pcapng(buf, threshold, include_out=False):
    out = bytearray(buf)
    _, large = scan_pcapng(buf, threshold, include_out)
    for off, length in large:
        out[off:off + length] = bytes(length)
    return bytes(out), len(large)


# --------------------------------------------------------------------------
# Wireshark plain-text exports
# --------------------------------------------------------------------------

_TEXT_HEX = re.compile(r"(Leftover Capture Data(?: \[…\])?:\s*)([0-9a-fA-F]+)")


def scan_text(text, threshold):
    hist = collections.Counter()
    large = 0
    for m in _TEXT_HEX.finditer(text):
        n = len(m.group(2)) // 2
        hist[("text-field", n)] += 1
        if n >= threshold or "[…]" in m.group(1):
            large += 1
    return hist, large


def sanitize_text(text, threshold):
    count = 0

    def repl(m):
        nonlocal count
        hexstr = m.group(2)
        if len(hexstr) // 2 >= threshold or "[…]" in m.group(1):
            count += 1
            return m.group(1) + "0" * len(hexstr)
        return m.group(0)

    return _TEXT_HEX.sub(repl, text), count


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pcapng":
        return "pcapng"
    if ext == ".txt":
        return "text"
    raise CaptureError(f"unsupported file type: {path}")


def _read_text(path):
    with open(path, encoding="utf-8", newline="") as f:  # keep original line endings
        return f.read()


def _remaining_large(path, threshold, include_out=False):
    if _kind(path) == "pcapng":
        buf = open(path, "rb").read()
        _, large = scan_pcapng(buf, threshold, include_out)
        return sum(1 for off, n in large if any(buf[off:off + n]))
    text = _read_text(path)
    return sum(1 for m in _TEXT_HEX.finditer(text)
               if (len(m.group(2)) // 2 >= threshold or "[…]" in m.group(1))
               and set(m.group(2)) - {"0"})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--audit", action="store_true", help="print payload size histogram")
    mode.add_argument("--verify", action="store_true", help="exit 1 if any large payload is non-zero")
    mode.add_argument("-o", "--outdir", help="directory for sanitized copies")
    ap.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                    help=f"payload size (bytes) treated as image data (default {DEFAULT_THRESHOLD})")
    ap.add_argument("--include-out", action="store_true",
                    help="also zero large host->device payloads (the calibration upload)")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args(argv)

    status = 0
    for path in args.files:
        try:
            kind = _kind(path)
            if args.audit:
                if kind == "pcapng":
                    hist, large = scan_pcapng(open(path, "rb").read(), args.threshold, args.include_out)
                    n_large = len(large)
                else:
                    hist, n_large = scan_text(_read_text(path), args.threshold)
                print(f"== {path}: {n_large} payload(s) >= {args.threshold} bytes")
                for key, cnt in sorted(hist.items(), key=lambda kv: (str(kv[0][:-1]), kv[0][-1])):
                    print(f"   {' '.join(map(str, key)):<40} x{cnt}")
            elif args.verify:
                left = _remaining_large(path, args.threshold, args.include_out)
                print(f"{'FAIL' if left else 'OK  '} {path}: {left} non-zero large payload(s)")
                status |= bool(left)
            else:
                os.makedirs(args.outdir, exist_ok=True)
                dst = os.path.join(args.outdir, os.path.basename(path))
                if os.path.abspath(dst) == os.path.abspath(path):
                    raise CaptureError("refusing to overwrite the input file")
                if kind == "pcapng":
                    data, n = sanitize_pcapng(open(path, "rb").read(), args.threshold, args.include_out)
                    open(dst, "wb").write(data)
                else:
                    data, n = sanitize_text(_read_text(path), args.threshold)
                    open(dst, "w", encoding="utf-8", newline="").write(data)
                print(f"{path} -> {dst}: zeroed {n} payload(s)")
        except (CaptureError, OSError, struct.error, IndexError) as e:
            print(f"ERROR {path}: {e}", file=sys.stderr)
            status = 2
    return status


if __name__ == "__main__":
    sys.exit(main())
