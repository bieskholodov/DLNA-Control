#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.1.0}"
STAGE="$ROOT/build/package"
OUT="$ROOT/dist"
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/lib/dlna-control" "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/scalable/apps" "$OUT"
rm -f "$OUT"/*.deb
install -m 0644 "$ROOT/src/dlna_control.py" "$STAGE/usr/lib/dlna-control/dlna_control.py"
install -m 0644 "$ROOT/src/tray.py" "$STAGE/usr/lib/dlna-control/tray.py"
cat > "$STAGE/usr/bin/dlna-control" <<'LAUNCHER'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/dlna-control/dlna_control.py "$@"
LAUNCHER
chmod 0755 "$STAGE/usr/bin/dlna-control"
install -m 0644 "$ROOT/assets/com.bieskholodov.DLNAControl.desktop" "$STAGE/usr/share/applications/com.bieskholodov.DLNAControl.desktop"
install -m 0644 "$ROOT/assets/com.bieskholodov.DLNAControl.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/com.bieskholodov.DLNAControl.svg"
install -m 0644 "$ROOT/packaging/debian/control" "$STAGE/DEBIAN/control"
sed -i "s/^Version:.*/Version: $VERSION/" "$STAGE/DEBIAN/control"
dpkg-deb --root-owner-group --build "$STAGE" "$OUT/dlna-control_${VERSION}_all.deb"
dpkg-deb --info "$OUT/dlna-control_${VERSION}_all.deb"
echo "Built: $OUT/dlna-control_${VERSION}_all.deb"
