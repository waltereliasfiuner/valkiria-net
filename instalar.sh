#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Lic. Walter R. Elias
# Instala Valkiria Net para el usuario actual, sin empaquetar.
# Alternativa recomendada: el paquete .deb de la página de releases.
# Solo pide permisos de administrador para activar LLMNR, si hace falta.
set -euo pipefail

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
APP_ID="io.github.waltereliasfiuner.ValkiriaNet"
DESTINO="$HOME/.local/share/valkiria-net"
APLICACIONES="$HOME/.local/share/applications"
CONF_LLMNR="/etc/systemd/resolved.conf.d/llmnr.conf"

hay_pantalla() { [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v zenity >/dev/null; }

avisar() {  # avisar <tipo: info|warning|error> <texto>
    if hay_pantalla; then
        zenity --"$1" --title="Valkiria Net" --width=460 --text="$2" 2>/dev/null || true
    else
        echo -e "$2"
    fi
}

# ---------------------------------------------------------------- dependencias
faltan=()
python3 -c 'import gi; gi.require_version("Gtk","4.0"); gi.require_version("Adw","1")' 2>/dev/null \
    || faltan+=("python3-gi gir1.2-gtk-4.0 gir1.2-adw-1")
command -v smbclient >/dev/null || faltan+=("smbclient")
dpkg-query -W -f='${Status}' gvfs-backends 2>/dev/null | grep -q "install ok installed" \
    || faltan+=("gvfs-backends")
if [ ${#faltan[@]} -gt 0 ]; then
    avisar error "Faltan paquetes necesarios. Instalalos con:\n\nsudo apt install ${faltan[*]}\n\ny volvé a ejecutar el instalador."
    exit 1
fi

# ---------------------------------------------------------------- versión anterior
# Valkiria Net se llamaba antes «Unidades de red»: se quita esa instalación.
rm -rf "$HOME/.local/share/unidades-red"
rm -f "$APLICACIONES/ar.local.UnidadesRed.desktop"

# ---------------------------------------------------------------- archivos
mkdir -p "$DESTINO" "$APLICACIONES"
cp "$ORIGEN/valkiria_net.py" "$ORIGEN/descubrimiento.py" "$DESTINO/"
cp "$ORIGEN/desinstalar.sh" "$DESTINO/"
chmod +x "$DESTINO/valkiria_net.py" "$DESTINO/desinstalar.sh"

ICONOS="$HOME/.local/share/icons/hicolor/scalable/apps"
mkdir -p "$ICONOS"
cp "$ORIGEN/data/$APP_ID.svg" "$ICONOS/"
sed "s|@EXEC@|python3 $DESTINO/valkiria_net.py|" "$ORIGEN/data/$APP_ID.desktop.in" > "$APLICACIONES/$APP_ID.desktop"
gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
update-desktop-database "$APLICACIONES" 2>/dev/null || true

# ---------------------------------------------------------------- LLMNR
llmnr_activo() {
    grep -qsE '^\s*LLMNR\s*=\s*(yes|true|1)' "$CONF_LLMNR" /etc/systemd/resolved.conf \
        /etc/systemd/resolved.conf.d/*.conf 2>/dev/null
}

MOTIVO="Valkiria Net necesita activar <b>LLMNR</b> en este equipo.

LLMNR es el método que usa Windows para que los equipos se encuentren <b>por su nombre</b> en la red local (por ejemplo «Valkiria»). Con LLMNR activo, tus favoritos siguen funcionando aunque cambie la IP del otro equipo.

Para activarlo hay que:
  • crear el archivo <tt>$CONF_LLMNR</tt>
  • reiniciar el servicio de resolución de nombres (systemd-resolved)

Esos cambios afectan a todo el sistema, por eso <b>a continuación se te va a pedir tu contraseña de administrador</b>. No se modifica nada más.

¿Querés activarlo ahora?"

COMANDOS="mkdir -p /etc/systemd/resolved.conf.d && printf '[Resolve]\nLLMNR=yes\n' > '$CONF_LLMNR' && systemctl restart systemd-resolved"

estado_llmnr="ya estaba activo"
if ! llmnr_activo; then
    if hay_pantalla; then
        if zenity --question --title="Valkiria Net: permiso de administrador" --width=520 \
                --ok-label="Activar LLMNR" --cancel-label="Ahora no" --text="$MOTIVO" 2>/dev/null; then
            if pkexec /bin/sh -c "$COMANDOS"; then
                estado_llmnr="activado"
            else
                estado_llmnr="no se activó (se canceló o falló la autenticación)"
            fi
        else
            estado_llmnr="no se activó (lo podés activar volviendo a ejecutar el instalador)"
        fi
    else
        echo -e "$(echo "$MOTIVO" | sed -e 's/<[^>]*>//g')"
        read -r -p "[s/N] " r
        if [[ "$r" =~ ^[sS] ]] && sudo /bin/sh -c "$COMANDOS"; then
            estado_llmnr="activado"
        else
            estado_llmnr="no se activó"
        fi
    fi
fi

avisar info "Valkiria Net quedó instalada.\n\nBuscala como «Valkiria Net» en el menú de aplicaciones.\nLLMNR: $estado_llmnr."
