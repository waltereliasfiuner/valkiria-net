# Valkiria Net

Aplicación gráfica para Linux (GTK4 / libadwaita) que encuentra las carpetas compartidas
de la red local (Windows, Samba, NAS), las abre en el gestor de archivos y guarda favoritos.
No hace falta escribir rutas ni conocer la IP de ningún equipo.

## Por qué existe

Los exploradores de red habituales (Archivos, Smb4K, Gigolo) dependen de que los equipos
se anuncien en la red. Windows 11 ya no usa NetBIOS y a menudo tampoco responde a
WS-Discovery, por eso suelen aparecer vacíos aunque haya carpetas compartidas.

Valkiria Net no depende de esos anuncios:

- **Descubrimiento:** busca en la red local los equipos con el puerto SMB (445) abierto
  y le pide a cada uno su nombre durante el saludo NTLM, sin usuario ni contraseña.
  Tarda alrededor de un segundo en una red /24.
- **Favoritos por nombre, no por IP:** al abrir un favorito resuelve el nombre del equipo
  (DNS, LLMNR o mDNS). Si no responde, lo vuelve a buscar en la red por su nombre real.
  Funciona aunque la IP cambie por DHCP.
- **Contraseñas:** las pide el diálogo estándar de GNOME, que permite guardarlas en el llavero.

## Requisitos

Ubuntu 24.04 o posterior (u otra distribución con GNOME), con:

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 smbclient gvfs-backends
```

## Instalación

```bash
git clone https://github.com/waltereliasfiuner/valkiria-net.git
cd valkiria-net
./instalar.sh
```

El instalador copia la aplicación en `~/.local/share/valkiria-net` y la agrega al menú
de aplicaciones como **Valkiria Net**.

Si **LLMNR** no está activo en el sistema, el instalador explica para qué sirve y pide
la contraseña de administrador en una ventana (polkit) para:

1. crear `/etc/systemd/resolved.conf.d/llmnr.conf` con `LLMNR=yes`;
2. reiniciar `systemd-resolved`.

LLMNR es el método que usa Windows para que los equipos se encuentren por su nombre en
la red local. Podés rechazarlo: la aplicación igual funciona, pero entonces cada vez que
abre un favorito tiene que volver a buscar el equipo en la red.

## Uso

1. Abrí **Valkiria Net**. Los equipos aparecen solos (⟳ vuelve a buscar).
2. Desplegá un equipo e ingresá el usuario y la contraseña de Windows si te los pide.
3. Tocá ⭐ en las carpetas que uses seguido: quedan arriba, en *Favoritos*.
4. Con **+** podés agregar a mano un equipo por nombre o IP (por ejemplo, uno de otra subred).

Los favoritos se guardan en `~/.config/valkiria-net/config.json`.

## Desinstalación

```bash
~/.local/share/valkiria-net/desinstalar.sh          # conserva los favoritos
~/.local/share/valkiria-net/desinstalar.sh --todo   # borra también los favoritos
```

La configuración de LLMNR no se quita, porque puede servir a otras aplicaciones.
