# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Lic. Walter R. Elias
"""Descubrimiento de equipos con carpetas compartidas (SMB) en la red local.

No depende de que Windows se anuncie en la red: escanea las subredes locales
buscando el puerto 445 (SMB) y le pide a cada equipo su nombre durante el
saludo NTLM, que no requiere usuario ni contraseña.
"""

import concurrent.futures as cf
import ipaddress
import json
import os
import re
import socket
import subprocess

INTERFACES_IGNORADAS = ("lo", "virbr", "docker", "br-", "veth", "tailscale", "tun", "wg", "vmnet")
PUERTO_SMB = 445


def _interfaces():
    """Devuelve [(ip_local, red)] de las interfaces físicas con IPv4."""
    try:
        salida = subprocess.run(["ip", "-j", "-4", "addr", "show", "up"],
                                capture_output=True, text=True, timeout=5).stdout
        datos = json.loads(salida or "[]")
    except Exception:
        return []
    res = []
    for itf in datos:
        nombre = itf.get("ifname", "")
        if nombre.startswith(INTERFACES_IGNORADAS):
            continue
        for a in itf.get("addr_info", []):
            if a.get("family") != "inet":
                continue
            local = a["local"]
            prefijo = max(int(a["prefixlen"]), 22)  # no escanear redes enormes
            res.append((local, ipaddress.ip_network(f"{local}/{prefijo}", strict=False)))
    return res


def ips_locales():
    return {ip for ip, _ in _interfaces()}


def _puerto_abierto(ip, timeout=0.4):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, PUERTO_SMB))
        return True
    except OSError:
        return False
    finally:
        s.close()


def escanear_ips():
    """IPs de la red local (excepto este equipo) con SMB abierto."""
    propias = set()
    candidatas = []
    for local, red in _interfaces():
        propias.add(local)
        candidatas.extend(str(h) for h in red.hosts())
    candidatas = [ip for ip in dict.fromkeys(candidatas) if ip not in propias]
    with cf.ThreadPoolExecutor(max_workers=128) as ex:
        abiertas = [ip for ip, ok in zip(candidatas, ex.map(_puerto_abierto, candidatas)) if ok]
    return abiertas


_RE_NB = re.compile(r"AvNbComputerName\s*:\s*'([^']*)'")
_RE_DNS = re.compile(r"AvDnsComputerName\s*:\s*'([^']*)'")


def nombre_de_ip(ip):
    """Nombre del equipo según su propio saludo SMB (sin iniciar sesión)."""
    try:
        p = subprocess.run(["smbclient", "-L", f"//{ip}", "-N", "-d10", "-t", "4"],
                           capture_output=True, text=True, timeout=10,
                           env={**os.environ, "LC_ALL": "C"})
    except Exception:
        return None
    texto = p.stdout + p.stderr
    m = _RE_DNS.search(texto)
    if m and m.group(1):
        return m.group(1)
    m = _RE_NB.search(texto)
    if m and m.group(1):
        return m.group(1)
    return None


def resolver_nombre(nombre, timeout=4):
    """IP de un nombre por los métodos del sistema (DNS, LLMNR, mDNS) o None."""
    with cf.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(socket.getaddrinfo, nombre, PUERTO_SMB, socket.AF_INET, socket.SOCK_STREAM)
        try:
            return fut.result(timeout=timeout)[0][4][0]
        except Exception:
            return None


def es_ip(texto):
    try:
        ipaddress.ip_address(texto)
        return True
    except ValueError:
        return False


def descubrir():
    """Lista de equipos encontrados: [{'nombre': str|None, 'ip': str}]."""
    ips = escanear_ips()
    with cf.ThreadPoolExecutor(max_workers=16) as ex:
        nombres = list(ex.map(nombre_de_ip, ips))
    propio = socket.gethostname().split(".")[0].lower()
    equipos = []
    for ip, nombre in zip(ips, nombres):
        if nombre and nombre.lower() == propio:
            continue
        equipos.append({"nombre": nombre, "ip": ip})
    equipos.sort(key=lambda e: ((e["nombre"] or "~").lower(), e["ip"]))
    return equipos


if __name__ == "__main__":
    for e in descubrir():
        print(e)
