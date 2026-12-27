#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Lic. Walter R. Elias
# Desinstala Valkiria Net. Conserva los favoritos salvo que se use --todo.
# La configuración de LLMNR del sistema no se toca (puede servir a otras aplicaciones);
# para quitarla: sudo rm /etc/systemd/resolved.conf.d/llmnr.conf && sudo systemctl restart systemd-resolved
set -euo pipefail
rm -rf "$HOME/.local/share/valkiria-net"
rm -f "$HOME/.local/share/applications/io.github.waltereliasfiuner.ValkiriaNet.desktop"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/io.github.waltereliasfiuner.ValkiriaNet.svg"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
if [ "${1:-}" = "--todo" ]; then
    rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/valkiria-net"
    echo "Valkiria Net y sus favoritos fueron eliminados."
else
    echo "Valkiria Net fue desinstalada. Los favoritos se conservan en ~/.config/valkiria-net (usá --todo para borrarlos)."
fi
