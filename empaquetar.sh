#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Lic. Walter R. Elias
# Genera dist/valkiria-net_<versión>_all.deb
set -euo pipefail
cd "$(dirname "$0")"

VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' valkiria_net.py)"
[ -n "$VERSION" ] || { echo "No encuentro VERSION en valkiria_net.py" >&2; exit 1; }
APP_ID="io.github.waltereliasfiuner.ValkiriaNet"
MANTENEDOR="Walter R. Elias <waltereliasfiuner@users.noreply.github.com>"
RAIZ="$(mktemp -d)"
trap 'rm -rf "$RAIZ"' EXIT

install -Dm644 valkiria_net.py      "$RAIZ/usr/share/valkiria-net/valkiria_net.py"
install -Dm644 descubrimiento.py    "$RAIZ/usr/share/valkiria-net/descubrimiento.py"
install -Dm755 data/activar-llmnr   "$RAIZ/usr/lib/valkiria-net/activar-llmnr"
install -Dm644 "data/$APP_ID.policy" "$RAIZ/usr/share/polkit-1/actions/$APP_ID.policy"
install -Dm644 "data/$APP_ID.metainfo.xml" "$RAIZ/usr/share/metainfo/$APP_ID.metainfo.xml"
install -Dm644 "data/$APP_ID.svg"   "$RAIZ/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg"
for t in 48 128 256; do
    mkdir -p "$RAIZ/usr/share/icons/hicolor/${t}x${t}/apps"
    rsvg-convert -w $t -h $t "data/$APP_ID.svg" -o "$RAIZ/usr/share/icons/hicolor/${t}x${t}/apps/$APP_ID.png" 2>/dev/null \
        || inkscape "data/$APP_ID.svg" -w $t -h $t -o "$RAIZ/usr/share/icons/hicolor/${t}x${t}/apps/$APP_ID.png" 2>/dev/null
    chmod 644 "$RAIZ/usr/share/icons/hicolor/${t}x${t}/apps/$APP_ID.png"
done
mkdir -p "$RAIZ/usr/share/applications"
sed "s|@EXEC@|valkiria-net|" "data/$APP_ID.desktop.in" > "$RAIZ/usr/share/applications/$APP_ID.desktop"
chmod 644 "$RAIZ/usr/share/applications/$APP_ID.desktop"

install -dm755 "$RAIZ/usr/bin"
cat > "$RAIZ/usr/bin/valkiria-net" <<'EOF'
#!/bin/sh
exec python3 /usr/share/valkiria-net/valkiria_net.py "$@"
EOF
chmod 755 "$RAIZ/usr/bin/valkiria-net"

DOC="$RAIZ/usr/share/doc/valkiria-net"
install -Dm644 README.md "$DOC/README.md"
cat > "$DOC/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: valkiria-net
Upstream-Contact: Lic. Walter R. Elias
Source: https://github.com/waltereliasfiuner/valkiria-net

Files: *
Copyright: 2026 Lic. Walter R. Elias
License: GPL-3+

License: GPL-3+
 This program is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.
 .
 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.
 .
 On Debian systems, the complete text of the GNU General Public
 License version 3 can be found in "/usr/share/common-licenses/GPL-3".
EOF
chmod 644 "$DOC/copyright"
printf 'valkiria-net (%s) stable; urgency=medium\n\n  * Versión %s.\n\n -- %s  %s\n' \
    "$VERSION" "$VERSION" "$MANTENEDOR" "$(date -R)" | gzip -9n > "$DOC/changelog.gz"
chmod 644 "$DOC/changelog.gz"

mkdir -p "$RAIZ/DEBIAN"
TAMANO="$(du -sk --exclude=DEBIAN "$RAIZ" | cut -f1)"
cat > "$RAIZ/DEBIAN/control" <<EOF
Package: valkiria-net
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Installed-Size: $TAMANO
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.5), smbclient, gvfs-backends, iproute2, pkexec | policykit-1
Maintainer: $MANTENEDOR
Homepage: https://github.com/waltereliasfiuner/valkiria-net
Description: explorador de carpetas compartidas de la red local
 Valkiria Net encuentra los equipos con carpetas compartidas (SMB) de la red
 local sin depender de NetBIOS ni de WS-Discovery, por lo que también ve a
 los equipos con Windows 11. Lista sus carpetas, las abre en el gestor de
 archivos y guarda favoritos que funcionan aunque cambie la IP del equipo.
EOF
cat > "$RAIZ/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
    command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
fi
EOF
cat > "$RAIZ/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
EOF
chmod 755 "$RAIZ/DEBIAN/postinst" "$RAIZ/DEBIAN/postrm"

find "$RAIZ" -type d -exec chmod 755 {} +
mkdir -p dist
SALIDA="dist/valkiria-net_${VERSION}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "$RAIZ" "$SALIDA" >/dev/null
echo "$SALIDA"
