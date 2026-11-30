#!/bin/bash
set -euo pipefail

# --- Configuration ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

RPMBUILD_DIR="${RPMBUILD_DIR:-$HOME/rpmbuild}"
PACKAGE_NAME="open-fprintd-eh575"
SPEC_FILE="open-fprintd-eh575.spec"

if [ ! -f "$SPEC_FILE" ]; then
    echo "Error: $SPEC_FILE not found in $SCRIPT_DIR." >&2
    exit 1
fi

# 1. Extract Current Version
CURRENT_VERSION=$(grep -m 1 "^Version:" "$SPEC_FILE" | awk '{print $2}')
echo "Found spec file: $SPEC_FILE (current version: $CURRENT_VERSION)"

# 2. Prompt for New Version
read -rp "Enter new version number (current is $CURRENT_VERSION): " NEW_VERSION

if [ -z "$NEW_VERSION" ]; then
    echo "Error: Version cannot be empty." >&2
    exit 1
fi

# 3. Cleanup Old Build Artifacts
echo "Cleaning up old artifacts..."
rm -f ./*.rpm ./*.tar.gz
mkdir -p "$RPMBUILD_DIR/SOURCES" "$RPMBUILD_DIR/SPECS"
rm -f "$RPMBUILD_DIR/SOURCES/${PACKAGE_NAME}-"*.tar.gz

# 4. Update Version in Files
echo "Updating version to $NEW_VERSION..."
sed -i "s/^Version:.*/Version:        $NEW_VERSION/" "$SPEC_FILE"

if [ -f "open-fprintd-eh575/setup.py" ]; then
    sed -i "s/version=\".*\"/version=\"$NEW_VERSION\"/" open-fprintd-eh575/setup.py
fi

# 5. Stage Clean Source Tarball (without mutating working tree)
STAGE_DIR=$(mktemp -d)
trap 'rm -rf "$STAGE_DIR"' EXIT

TAR_DIR="${PACKAGE_NAME}-${NEW_VERSION}"
TAR_NAME="${TAR_DIR}.tar.gz"

mkdir -p "$STAGE_DIR/$TAR_DIR"
cp -r open-fprintd-eh575/. "$STAGE_DIR/$TAR_DIR/"
if [ -f "LICENSE" ]; then
    cp LICENSE "$STAGE_DIR/$TAR_DIR/LICENSE"
fi
find "$STAGE_DIR/$TAR_DIR" -name "__pycache__" -type d -exec rm -rf {} +
find "$STAGE_DIR/$TAR_DIR" -name "*.py[cod]" -type f -delete

tar -czvf "$TAR_NAME" -C "$STAGE_DIR" "$TAR_DIR"

# 6. Copy to rpmbuild and Build SRPM
echo "Copying files to $RPMBUILD_DIR..."
cp "$TAR_NAME" "$RPMBUILD_DIR/SOURCES/"
cp "$SPEC_FILE" "$RPMBUILD_DIR/SPECS/"

echo "Building SRPM..."
rpmbuild -bs "$RPMBUILD_DIR/SPECS/$SPEC_FILE"

echo "---------------------------------------"
echo "Success! SRPM generated at:"
find "$RPMBUILD_DIR/SRPMS" -name "${PACKAGE_NAME}-${NEW_VERSION}*.src.rpm"
echo "---------------------------------------"
