<p align="center"><img src="data/io.github.waltereliasfiuner.ValkiriaNet.svg" width="128" alt="Logo de Valkiria Net"></p>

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

### Paquete .deb (recomendado)

Descargá `valkiria-net_<versión>_all.deb` desde la
[página de releases](https://github.com/waltereliasfiuner/valkiria-net/releases/latest) e instalalo
con doble clic, o desde la terminal:

```bash
sudo apt install ./valkiria-net_1.0.0_all.deb
```

`apt` instala solo las dependencias que falten.

### Desde el código, sin empaquetar

```bash
git clone https://github.com/waltereliasfiuner/valkiria-net.git
cd valkiria-net
./instalar.sh
```

Copia la aplicación en `~/.local/share/valkiria-net` y la agrega al menú del usuario.

### LLMNR

LLMNR es el método que usa Windows para que los equipos se encuentren por su nombre en
la red local. Si está desactivado en el sistema, Valkiria Net lo avisa con una barra en la
parte superior de la ventana (y `instalar.sh` lo ofrece durante la instalación). En los dos
casos se explica para qué sirve y se pide la contraseña de administrador en una ventana
(polkit) para:

1. crear `/etc/systemd/resolved.conf.d/llmnr.conf` con `LLMNR=yes`;
2. reiniciar `systemd-resolved`.

Podés rechazarlo: la aplicación igual funciona, pero entonces cada vez que abre un
favorito tiene que volver a buscar el equipo en la red.

## Uso

1. Abrí **Valkiria Net**. Los equipos aparecen solos (⟳ vuelve a buscar).
2. Desplegá un equipo e ingresá el usuario y la contraseña de Windows si te los pide.
3. Tocá ⭐ en las carpetas que uses seguido: quedan arriba, en *Favoritos*.
4. En el menú ☰ → *Abrir carpetas con* elegís el gestor de archivos (Archivos, Dolphin,
   Thunar, Double Commander…).
5. Con **+** podés agregar a mano un equipo por nombre o IP (por ejemplo, uno de otra subred).

Los favoritos se guardan en `~/.config/valkiria-net/config.json`.

## Desinstalación

Si la instalaste con el paquete:

```bash
sudo apt remove valkiria-net
```

Si usaste `instalar.sh`:

```bash
~/.local/share/valkiria-net/desinstalar.sh          # conserva los favoritos
~/.local/share/valkiria-net/desinstalar.sh --todo   # borra también los favoritos
```

La configuración de LLMNR no se quita, porque puede servir a otras aplicaciones.

## Generar el paquete

```bash
./empaquetar.sh     # crea dist/valkiria-net_<VERSION>_all.deb
```

La versión se toma de la constante `VERSION` en `valkiria_net.py`.

## Autoría y licencia

Desarrollado por **Lic. Walter R. Elias**, con el apoyo de la
[Fundación Observar para la Ciencia y la Comunidad](https://www.observar.org.ar) y de
Oro Verde Digital SRL.

Valkiria Net es software libre: podés usarlo, estudiarlo, modificarlo y redistribuirlo
según los términos de la [Licencia Pública General de GNU](LICENSE), versión 3 o
(a tu elección) cualquier versión posterior.
