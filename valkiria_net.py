#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Lic. Walter R. Elias
"""Valkiria Net: explora la red, abre carpetas compartidas y guarda favoritos."""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import descubrimiento as desc  # noqa: E402

APP_ID = "io.github.waltereliasfiuner.ValkiriaNet"
VERSION = "1.2.0"
REPO = "https://github.com/waltereliasfiuner/valkiria-net"
CONFIG = Path(GLib.get_user_config_dir()) / "valkiria-net" / "config.json"
CONFIG_VIEJA = Path(GLib.get_user_config_dir()) / "unidades-red" / "config.json"
AYUDANTE_LLMNR = "/usr/lib/valkiria-net/activar-llmnr"  # instalado por el paquete .deb
CONF_LLMNR = "/etc/systemd/resolved.conf.d/llmnr.conf"

MOTIVO_LLMNR = (
    "LLMNR es el método que usa Windows para que los equipos se encuentren "
    "<b>por su nombre</b> en la red local (por ejemplo «Valkiria»). Con LLMNR activo, "
    "tus favoritos siguen funcionando aunque cambie la IP del otro equipo.\n\n"
    "Para activarlo hay que crear el archivo <tt>" + CONF_LLMNR + "</tt> y reiniciar "
    "el servicio de resolución de nombres (systemd-resolved). Como esos cambios afectan "
    "a todo el sistema, <b>a continuación se te va a pedir tu contraseña de "
    "administrador</b>. No se modifica nada más."
)


def spinner(**kw):
    """Adw.Spinner (libadwaita ≥ 1.6) o Gtk.Spinner en versiones anteriores."""
    if hasattr(Adw, "Spinner"):
        return Adw.Spinner(**kw)
    return Gtk.Spinner(spinning=True, **kw)


def llmnr_activo():
    """True si systemd-resolved tiene LLMNR activado globalmente (o no se puede saber)."""
    try:
        salida = subprocess.run(["resolvectl", "status"], capture_output=True, text=True,
                                timeout=5, env={**os.environ, "LC_ALL": "C"}).stdout
    except Exception:
        return True
    for linea in salida.splitlines():
        if "Protocols:" in linea:  # la primera es la sección Global
            return "+LLMNR" in linea
    return True


def activar_llmnr():
    """Activa LLMNR pidiendo permisos con polkit. Devuelve (ok, mensaje)."""
    if os.path.exists(AYUDANTE_LLMNR):
        cmd = ["pkexec", AYUDANTE_LLMNR]
    else:
        cmd = ["pkexec", "/bin/sh", "-c",
               "mkdir -p /etc/systemd/resolved.conf.d && "
               f"printf '[Resolve]\\nLLMNR=yes\\n' > {CONF_LLMNR} && "
               "systemctl restart systemd-resolved"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 0:
        return True, ""
    if p.returncode in (126, 127):
        return False, "Se canceló el pedido de contraseña."
    return False, (p.stderr or p.stdout).strip() or f"error {p.returncode}"


# ---------------------------------------------------------------- configuración

def cargar_config():
    try:
        origen = CONFIG if CONFIG.exists() else CONFIG_VIEJA  # migra desde «Unidades de red»
        datos = json.loads(origen.read_text())
    except Exception:
        datos = {}
    datos.setdefault("favoritos", [])
    datos.setdefault("equipos", [])  # equipos agregados a mano
    return datos


def guardar_config(datos):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, indent=2, ensure_ascii=False))
    tmp.replace(CONFIG)


def gestores_de_archivos():
    """Gestores de archivos instalados; el predeterminado del sistema va primero."""
    predet = Gio.AppInfo.get_default_for_type("inode/directory", False)
    lista = []
    for app in Gio.AppInfo.get_all_for_type("inode/directory"):
        cats = app.get_categories() if isinstance(app, Gio.DesktopAppInfo) else None
        if cats and "FileManager" in cats.split(";"):
            lista.append(app)
    if predet and predet.get_id() not in [a.get_id() for a in lista]:
        lista.insert(0, predet)
    lista.sort(key=lambda a: (not (predet and a.get_id() == predet.get_id()), a.get_name().lower()))
    return lista


def en_hilo(funcion, al_terminar, *args):
    """Ejecuta funcion(*args) en segundo plano y al_terminar(resultado) en la interfaz."""
    def trabajo():
        try:
            res = funcion(*args)
        except Exception as e:  # noqa: BLE001
            res = e
        GLib.idle_add(al_terminar, res)
    threading.Thread(target=trabajo, daemon=True).start()


# ---------------------------------------------------------------- ventana

class Ventana(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Valkiria Net")
        self.set_default_size(560, 680)
        self.config = cargar_config()
        self.equipos = {}        # clave (nombre en minúsculas o IP) -> {"nombre", "ip"}
        self.filas_equipo = {}   # clave -> Adw.ExpanderRow
        self.escaneando = False

        self.toasts = Adw.ToastOverlay()
        vista = Adw.ToolbarView()
        cabecera = Adw.HeaderBar()

        self.btn_buscar = Gtk.Button(icon_name="view-refresh-symbolic",
                                     tooltip_text="Buscar equipos en la red")
        self.btn_buscar.connect("clicked", lambda *_: self.buscar())
        cabecera.pack_start(self.btn_buscar)

        btn_agregar = Gtk.Button(icon_name="list-add-symbolic",
                                 tooltip_text="Agregar un equipo por nombre o IP")
        btn_agregar.connect("clicked", lambda *_: self.dialogo_agregar())
        menu = Gio.Menu()
        self.gestores = gestores_de_archivos()
        elegido = self.config.get("gestor")
        if elegido not in [a.get_id() for a in self.gestores]:
            elegido = self.gestores[0].get_id() if self.gestores else ""
        accion = Gio.SimpleAction.new_stateful("gestor", GLib.VariantType.new("s"),
                                               GLib.Variant.new_string(elegido))
        accion.connect("change-state", self.al_elegir_gestor)
        self.add_action(accion)
        submenu = Gio.Menu()
        for app in self.gestores:
            item = Gio.MenuItem.new(app.get_name(), None)
            item.set_action_and_target_value("win.gestor", GLib.Variant.new_string(app.get_id()))
            submenu.append_item(item)
        if self.gestores:
            menu.append_submenu("Abrir carpetas con", submenu)
        menu.append("Acerca de Valkiria Net", "app.acerca")
        cabecera.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                         tooltip_text="Menú principal", primary=True))
        cabecera.pack_end(btn_agregar)
        vista.add_top_bar(cabecera)

        pagina = Adw.PreferencesPage()
        self.grupo_fav = Adw.PreferencesGroup(
            title="Favoritos",
            description="Se abren con un clic aunque cambie la IP del equipo.")
        self.grupo_eq = Adw.PreferencesGroup(
            title="Equipos en la red",
            description="Desplegá un equipo para ver sus carpetas compartidas.")
        self.spinner = spinner(visible=False)
        self.grupo_eq.set_header_suffix(self.spinner)
        pagina.add(self.grupo_fav)
        pagina.add(self.grupo_eq)

        self.toasts.set_child(pagina)
        self.banner = Adw.Banner(title="La búsqueda de equipos por nombre (LLMNR) está desactivada",
                                 button_label="Activar…", revealed=False)
        self.banner.connect("button-clicked", lambda *_: self.dialogo_llmnr())
        vista.add_top_bar(self.banner)
        vista.set_content(self.toasts)
        self.set_content(vista)

        self.filas_fav = []
        self.fila_vacia_eq = None
        self.dibujar_favoritos()
        for e in self.config["equipos"]:
            self.agregar_equipo(e.get("nombre"), e.get("ip"))
        self.buscar()
        en_hilo(llmnr_activo, lambda activo: self.banner.set_revealed(not activo))

    # ------------------------------------------------------------ utilidades

    def dialogo_llmnr(self):
        dlg = Adw.AlertDialog(heading="Activar LLMNR", body=MOTIVO_LLMNR, body_use_markup=True)
        dlg.add_response("cancelar", "Ahora no")
        dlg.add_response("activar", "Activar LLMNR")
        dlg.set_response_appearance("activar", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("activar")

        def listo(res):
            ok, msj = res if not isinstance(res, Exception) else (False, str(res))
            if ok:
                self.banner.set_revealed(False)
                self.aviso("LLMNR activado: los equipos ahora se encuentran por nombre.")
            else:
                self.aviso(f"No se activó LLMNR. {msj}")

        def respuesta(_d, r):
            if r == "activar":
                en_hilo(activar_llmnr, listo)
        dlg.connect("response", respuesta)
        dlg.present(self)

    def aviso(self, texto):
        self.toasts.add_toast(Adw.Toast(title=texto, timeout=4))

    @staticmethod
    def clave(nombre, ip):
        return (nombre or ip).lower()

    def destino(self, equipo):
        """Qué poner en smb://...: el nombre si el sistema lo resuelve, si no la IP."""
        return equipo.get("destino") or equipo.get("ip") or equipo.get("nombre")

    # ------------------------------------------------------------ búsqueda

    def buscar(self):
        if self.escaneando:
            return
        self.escaneando = True
        self.btn_buscar.set_sensitive(False)
        self.spinner.set_visible(True)
        en_hilo(self._descubrir_y_resolver, self.fin_busqueda)

    @staticmethod
    def _descubrir_y_resolver():
        from concurrent.futures import ThreadPoolExecutor
        equipos = desc.descubrir()

        def comprobar(e):
            # Si el nombre se resuelve a la misma IP, usar el nombre en las rutas.
            if e["nombre"] and desc.resolver_nombre(e["nombre"], timeout=2) == e["ip"]:
                e["destino"] = e["nombre"]
        with ThreadPoolExecutor(max_workers=16) as ex:
            list(ex.map(comprobar, equipos))
        return equipos

    def fin_busqueda(self, res):
        self.escaneando = False
        self.btn_buscar.set_sensitive(True)
        self.spinner.set_visible(False)
        if isinstance(res, Exception):
            self.aviso(f"Error al buscar: {res}")
            return
        for e in res:
            self.agregar_equipo(e["nombre"], e["ip"], e.get("destino"))
        self.actualizar_vacio_equipos()
        if not res:
            self.aviso("No se encontraron equipos con carpetas compartidas.")

    def actualizar_vacio_equipos(self):
        if self.equipos and self.fila_vacia_eq:
            self.grupo_eq.remove(self.fila_vacia_eq)
            self.fila_vacia_eq = None
        elif not self.equipos and not self.fila_vacia_eq:
            self.fila_vacia_eq = Adw.ActionRow(title="Ningún equipo encontrado todavía",
                                               subtitle="Tocá ⟳ para buscar o + para agregar uno.")
            self.grupo_eq.add(self.fila_vacia_eq)

    # ------------------------------------------------------------ equipos

    def agregar_equipo(self, nombre, ip, destino=None):
        k = self.clave(nombre, ip)
        if k in self.equipos:
            eq = self.equipos[k]
            eq["ip"] = ip or eq.get("ip")
            if destino:
                eq["destino"] = destino
            self.filas_equipo[k].set_subtitle(eq["ip"] or "")
            return
        eq = {"nombre": nombre, "ip": ip, "destino": destino}
        self.equipos[k] = eq

        fila = Adw.ExpanderRow(title=GLib.markup_escape_text(nombre or ip),
                               subtitle=ip or "")
        fila.add_prefix(Gtk.Image(icon_name="network-server-symbolic"))
        fila.cargado = False
        fila.hijos = []
        fila.connect("notify::expanded", self.al_desplegar, k)
        self.grupo_eq.add(fila)
        self.filas_equipo[k] = fila
        self.actualizar_vacio_equipos()

    def al_desplegar(self, fila, _param, k):
        if fila.get_expanded() and not fila.cargado:
            self.cargar_recursos(k)

    def poner_hijos(self, fila, filas_nuevas):
        for h in fila.hijos:
            fila.remove(h)
        fila.hijos = filas_nuevas
        for h in filas_nuevas:
            fila.add_row(h)

    def cargar_recursos(self, k):
        eq = self.equipos[k]
        fila = self.filas_equipo[k]
        cargando = Adw.ActionRow(title="Conectando…")
        cargando.add_suffix(spinner())
        self.poner_hijos(fila, [cargando])

        raiz = Gio.File.new_for_uri(f"smb://{self.destino(eq)}/")
        op = Gtk.MountOperation.new(self)

        def montado(archivo, resultado):
            try:
                archivo.mount_enclosing_volume_finish(resultado)
            except GLib.Error as e:
                if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.ALREADY_MOUNTED):
                    self.error_recursos(k, e)
                    return
            archivo.enumerate_children_async(
                "standard::name,standard::display-name", Gio.FileQueryInfoFlags.NONE,
                GLib.PRIORITY_DEFAULT, None, enumerado)

        nombres = []

        def enumerado(archivo, resultado):
            try:
                it = archivo.enumerate_children_finish(resultado)
            except GLib.Error as e:
                self.error_recursos(k, e)
                return
            it.next_files_async(100, GLib.PRIORITY_DEFAULT, None, lote)

        def lote(it, resultado):
            try:
                infos = it.next_files_finish(resultado)
            except GLib.Error as e:
                self.error_recursos(k, e)
                return
            if infos:
                nombres.extend(i.get_display_name() for i in infos)
                it.next_files_async(100, GLib.PRIORITY_DEFAULT, None, lote)
            else:
                it.close_async(GLib.PRIORITY_DEFAULT, None, None)
                self.mostrar_recursos(k, nombres)

        raiz.mount_enclosing_volume(Gio.MountMountFlags.NONE, op, None, montado)

    def error_recursos(self, k, error):
        fila = self.filas_equipo[k]
        msj = error.message if isinstance(error, GLib.Error) else str(error)
        f = Adw.ActionRow(title="No se pudieron listar las carpetas",
                          subtitle=GLib.markup_escape_text(msj))
        reintentar = Gtk.Button(label="Reintentar", valign=Gtk.Align.CENTER)
        reintentar.connect("clicked", lambda *_: self.cargar_recursos(k))
        f.add_suffix(reintentar)
        self.poner_hijos(fila, [f])

    def mostrar_recursos(self, k, nombres):
        eq = self.equipos[k]
        fila = self.filas_equipo[k]
        fila.cargado = True
        visibles = sorted((n for n in nombres if not n.endswith("$")), key=str.lower)
        filas = []
        if not visibles:
            filas.append(Adw.ActionRow(title="Este equipo no comparte carpetas visibles"))
        for recurso in visibles:
            f = Adw.ActionRow(title=GLib.markup_escape_text(recurso), activatable=True)
            f.add_prefix(Gtk.Image(icon_name="folder-remote-symbolic"))
            estrella = Gtk.ToggleButton(valign=Gtk.Align.CENTER, css_classes=["flat"])
            self.pintar_estrella(estrella, self.es_favorito(eq, recurso))
            estrella.connect("toggled", self.al_estrella, eq, recurso)
            f.add_suffix(estrella)
            f.connect("activated", lambda _f, r=recurso: self.abrir(self.destino(eq), r))
            filas.append(f)
        self.poner_hijos(fila, filas)

    def dialogo_agregar(self):
        dlg = Adw.AlertDialog(heading="Agregar equipo",
                              body="Escribí el nombre del equipo (por ejemplo Valkiria) o su IP.")
        entrada = Gtk.Entry(placeholder_text="Nombre o IP", activates_default=True)
        dlg.set_extra_child(entrada)
        dlg.add_response("cancelar", "Cancelar")
        dlg.add_response("agregar", "Agregar")
        dlg.set_response_appearance("agregar", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("agregar")

        def respuesta(_d, r):
            texto = entrada.get_text().strip()
            if r == "agregar" and texto:
                self.agregar_manual(texto)
        dlg.connect("response", respuesta)
        dlg.present(self)

    def agregar_manual(self, texto):
        def comprobar(t):
            if desc.es_ip(t):
                return desc.nombre_de_ip(t), t, t
            ip = desc.resolver_nombre(t)
            return t, ip, (t if ip else None)

        def listo(res):
            if isinstance(res, Exception):
                self.aviso(str(res))
                return
            nombre, ip, destino = res
            if not destino:
                self.aviso(f"No encuentro «{texto}» en la red.")
                return
            self.agregar_equipo(nombre, ip, destino)
            guardado = {"nombre": nombre, "ip": ip}
            if guardado not in self.config["equipos"]:
                self.config["equipos"].append(guardado)
                guardar_config(self.config)
            self.aviso(f"Equipo «{nombre or ip}» agregado.")
        en_hilo(comprobar, listo, texto)

    # ------------------------------------------------------------ favoritos

    def es_favorito(self, eq, recurso):
        return self.indice_favorito(eq, recurso) is not None

    def indice_favorito(self, eq, recurso):
        k = self.clave(eq.get("nombre"), eq.get("ip"))
        for i, f in enumerate(self.config["favoritos"]):
            if self.clave(f.get("equipo"), f.get("ip")) == k and f["recurso"].lower() == recurso.lower():
                return i
        return None

    @staticmethod
    def pintar_estrella(boton, activo):
        boton.set_icon_name("starred-symbolic" if activo else "non-starred-symbolic")
        boton.set_tooltip_text("Quitar de favoritos" if activo else "Agregar a favoritos")
        boton.set_active(activo)

    def al_estrella(self, boton, eq, recurso):
        i = self.indice_favorito(eq, recurso)
        if boton.get_active() and i is None:
            self.config["favoritos"].append(
                {"equipo": eq.get("nombre"), "ip": eq.get("ip"), "recurso": recurso})
            self.aviso(f"«{recurso}» agregado a favoritos.")
        elif not boton.get_active() and i is not None:
            self.config["favoritos"].pop(i)
        boton.handler_block_by_func(self.al_estrella)
        self.pintar_estrella(boton, boton.get_active())
        boton.handler_unblock_by_func(self.al_estrella)
        guardar_config(self.config)
        self.dibujar_favoritos()

    def dibujar_favoritos(self):
        for f in self.filas_fav:
            self.grupo_fav.remove(f)
        self.filas_fav = []
        favs = self.config["favoritos"]
        if not favs:
            f = Adw.ActionRow(title="Todavía no hay favoritos",
                              subtitle="Desplegá un equipo y tocá la estrella de una carpeta.")
            self.grupo_fav.add(f)
            self.filas_fav.append(f)
            return
        for fav in favs:
            equipo = fav.get("equipo") or fav.get("ip")
            f = Adw.ActionRow(title=GLib.markup_escape_text(fav["recurso"]),
                              subtitle=GLib.markup_escape_text(f"en {equipo}"),
                              activatable=True)
            f.add_prefix(Gtk.Image(icon_name="folder-remote-symbolic"))
            quitar = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text="Quitar de favoritos", css_classes=["flat"])
            quitar.connect("clicked", lambda _b, fv=fav: self.quitar_favorito(fv))
            f.add_suffix(quitar)
            f.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            f.connect("activated", lambda _f, fv=fav: self.abrir_favorito(fv))
            self.grupo_fav.add(f)
            self.filas_fav.append(f)

    def quitar_favorito(self, fav):
        if fav in self.config["favoritos"]:
            self.config["favoritos"].remove(fav)
            guardar_config(self.config)
        self.dibujar_favoritos()
        # actualizar estrellas visibles
        for k, fila in self.filas_equipo.items():
            if fila.cargado and self.clave(fav.get("equipo"), fav.get("ip")) == k:
                fila.cargado = False
                if fila.get_expanded():
                    self.cargar_recursos(k)

    def abrir_favorito(self, fav):
        """Ubica el equipo aunque haya cambiado de IP y abre la carpeta."""
        nombre, ip_vieja = fav.get("equipo"), fav.get("ip")
        self.aviso(f"Abriendo «{fav['recurso']}»…")

        def ubicar():
            if not nombre:
                return ip_vieja, ip_vieja
            ip = desc.resolver_nombre(nombre, timeout=3)
            if ip:
                return nombre, ip
            # El nombre no se resuelve: ¿sigue en la misma IP?
            if ip_vieja and (desc.nombre_de_ip(ip_vieja) or "").lower() == nombre.lower():
                return ip_vieja, ip_vieja
            # Buscarlo en toda la red.
            for e in desc.descubrir():
                if (e["nombre"] or "").lower() == nombre.lower():
                    return e["ip"], e["ip"]
            return None, None

        def listo(res):
            if isinstance(res, Exception) or not res[0]:
                self.aviso(f"No encuentro el equipo «{nombre or ip_vieja}» en la red. ¿Está encendido?")
                return
            destino, ip = res
            if ip and ip != fav.get("ip"):
                fav["ip"] = ip
                guardar_config(self.config)
            self.abrir(destino, fav["recurso"])
        en_hilo(ubicar, listo)

    # ------------------------------------------------------------ abrir

    def al_elegir_gestor(self, accion, valor):
        accion.set_state(valor)
        self.config["gestor"] = valor.get_string()
        guardar_config(self.config)
        app = self.gestor_elegido()
        if app:
            self.aviso(f"Las carpetas se abrirán con {app.get_name()}.")

    def gestor_elegido(self):
        elegido = self.lookup_action("gestor").get_state().get_string() if self.gestores else ""
        for app in self.gestores:
            if app.get_id() == elegido:
                return app
        return Gio.AppInfo.get_default_for_type("inode/directory", False)

    def abrir(self, destino, recurso):
        uri = f"smb://{destino}/{GLib.Uri.escape_string(recurso, None, False)}/"
        archivo = Gio.File.new_for_uri(uri)
        op = Gtk.MountOperation.new(self)

        def montado(a, resultado):
            try:
                a.mount_enclosing_volume_finish(resultado)
            except GLib.Error as e:
                if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.ALREADY_MOUNTED):
                    self.aviso(f"No se pudo abrir: {e.message}")
                    return
            app = self.gestor_elegido()
            if not app:
                self.aviso("No hay ningún gestor de archivos instalado.")
                return
            # Si el gestor no entiende smb://, GIO le pasa la ruta local de la
            # carpeta montada (/run/user/…/gvfs/…).
            contexto = self.get_display().get_app_launch_context()
            try:
                app.launch([a], contexto)
            except GLib.Error as e:
                self.aviso(f"No se pudo abrir {app.get_name()}: {e.message}")

        archivo.mount_enclosing_volume(Gio.MountMountFlags.NONE, op, None, montado)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        accion = Gio.SimpleAction.new("acerca", None)
        accion.connect("activate", lambda *_: self.acerca())
        self.add_action(accion)
        Gtk.Window.set_default_icon_name(APP_ID)
        # Color de acento: violeta de la Fundación Observar (más claro en modo oscuro).
        from gi.repository import Gdk
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        estilo = Adw.StyleManager.get_default()
        estilo.connect("notify::dark", lambda *_: self.aplicar_acento())
        self.aplicar_acento()

    def aplicar_acento(self):
        texto = "#e09ad8" if Adw.StyleManager.get_default().get_dark() else "#6d0864"
        self.css.load_from_string(
            ":root { --accent-bg-color: #7a0a70; --accent-fg-color: #ffffff; "
            f"--accent-color: {texto}; }}\n"
            "@define-color accent_bg_color #7a0a70;\n"
            "@define-color accent_fg_color #ffffff;\n"
            f"@define-color accent_color {texto};\n")

    def acerca(self):
        dlg = Adw.AboutDialog(
            application_name="Valkiria Net",
            application_icon=APP_ID,
            version=VERSION,
            comments="Encuentra las carpetas compartidas de la red local, las abre con un clic "
                     "y guarda favoritos que funcionan aunque cambie la IP de los equipos.",
            developer_name="Lic. Walter R. Elias",
            developers=["Lic. Walter R. Elias"],
            copyright="© 2026 Lic. Walter R. Elias",
            license_type=Gtk.License.GPL_3_0,
            website=REPO,
            issue_url=REPO + "/issues",
        )
        dlg.add_credit_section("Organizaciones", [
            "Fundación Observar para la Ciencia y la Comunidad https://www.observar.org.ar",
            "Oro Verde Digital SRL",
        ])
        dlg.present(self.props.active_window)

    def do_activate(self):
        ventana = self.props.active_window or Ventana(self)
        ventana.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
