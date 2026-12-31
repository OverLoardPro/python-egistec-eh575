#!/usr/bin/env bash
# Capture a private local dataset of PGM scans for offline SIGFM accuracy testing.
# Usage: sudo bash tools/capture_dataset.sh <libfprint_build_dir> <finger_name> [count=30] [dataset_dir=dataset]
#
# NOTE: Never commit dataset/ to git! It is listed in .gitignore.

set -euo pipefail

if [[ $# -lt 2 ]]; then
    echo "Usage: sudo bash $0 <libfprint_build_dir> <finger_name> [count=30] [dataset_dir=dataset]" >&2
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
    if [[ -s "$target" ]]; then
        echo "[${i}/${COUNT}] Skipping existing ${target}"
        continue
    fi
    consec_failures=0
    while true; do
        echo -n "[${i}/${COUNT}] Press ${FINGER} on sensor... "
        rm -f "$target"
        # Upstream libfprint examples/img-capture always exits with EXIT_FAILURE
        # even after writing the PGM, so check file creation instead of $?.
        log_output=$("$IMG_CAPTURE" "$target" 2>&1 || true)
        if [[ -s "$target" ]]; then
            chmod 600 "$target"
            echo "saved ${target}"
            break
        else
            consec_failures=$((consec_failures + 1))
            echo "FAILED (attempt ${consec_failures})"
            # Surface warnings/errors from img-capture instead of hiding them
            err_lines=$(printf '%s\n' "$log_output" | grep -iE 'WARNING|CRITICAL|ERROR|busy|claim|failed|No devices' | tail -n 5 || true)
            if [[ -n "$err_lines" ]]; then
                printf '%s\n' "$err_lines" | sed 's/^/    /'
            else
                printf '%s\n' "$log_output" | tail -n 5 | sed 's/^/    /'
            fi
            rm -f "$target"
            if [[ $consec_failures -ge 3 ]]; then
                echo "Aborting after 3 consecutive failures. Is open-fprintd or fprintd holding the sensor?" >&2
                exit 1
            fi
            sleep 0.5
        fi
    done
    sleep 0.2
done

echo "Done! Run offline evaluation once you have >= 2 fingers:"
echo "  sudo ${BUILD_DIR}/examples/sigfm-eval ${DATASET_DIR}"
