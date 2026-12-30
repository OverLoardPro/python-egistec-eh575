#!/usr/bin/env bash
# Capture a private local dataset of PGM scans for offline SIGFM accuracy testing.
# Usage: sudo ./tools/capture_dataset.sh <libfprint_build_dir> <finger_name> [count=30] [dataset_dir=dataset]
#
# NOTE: Never commit dataset/ to git! It is listed in .gitignore.

set -euo pipefail

if [[ $# -lt 2 ]]; then
    echo "Usage: sudo $0 <libfprint_build_dir> <finger_name> [count=30] [dataset_dir=dataset]" >&2
    exit 2
fi

BUILD_DIR="$1"
FINGER="$2"
COUNT="${3:-30}"
DATASET_DIR="${4:-dataset}"
OUT_DIR="${DATASET_DIR}/${FINGER}"
IMG_CAPTURE="${BUILD_DIR}/examples/img-capture"

if [[ ! -x "$IMG_CAPTURE" ]]; then
    echo "Error: $IMG_CAPTURE not found or not executable" >&2
    exit 1
fi

mkdir -p "$OUT_DIR"
chmod 700 "$DATASET_DIR" "$OUT_DIR"

echo "Capturing ${COUNT} scans for '${FINGER}' into ${OUT_DIR}/"
echo "Vary finger position slightly between presses (as in real daily use)."

for i in $(seq -w 1 "$COUNT"); do
    target="${OUT_DIR}/${i}.pgm"
    if [[ -f "$target" ]]; then
        echo "[${i}/${COUNT}] Skipping existing ${target}"
        continue
    fi
    echo -n "[${i}/${COUNT}] Press ${FINGER} on sensor... "
    rm -f finger.pgm
    if "$IMG_CAPTURE" >/dev/null 2>&1 && [[ -f finger.pgm ]]; then
        mv finger.pgm "$target"
        chmod 600 "$target"
        echo "saved ${target}"
    else
        echo "FAILED (retry)"
        rm -f finger.pgm
    fi
    sleep 0.3
done

echo "Done! Run offline evaluation once you have >= 2 fingers:"
echo "  ${BUILD_DIR}/examples/sigfm-eval ${DATASET_DIR}"
