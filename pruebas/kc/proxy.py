"""Peticiones crudas al `proxy`: cabeceras, redireccion, TLS, micro-cache y limite
por origen (E10 §8; E11 §2.2, §8; E09 §13; V02 CA-RNF-OPE-06-1, SEG-03-1, SEG-09-1).

Aqui no se usa `http.Usuario`: estas peticiones NO llevan `X-KC-Origen-Simulado`,
para que el limite por origen (la IP del cliente) se mida tal cual.
"""

from __future__ import annotations

import os
import re
import socket
import ssl
import time
import warnings
from typing import Any
from urllib.parse import urlsplit

import httpx

from kc import config

HTTP_PLANO = os.environ.get("KC_URL_HTTP", "http://localhost:8080").rstrip("/")  # E11 §2.1

# E10 §8. CSP: se compara por directiva; connect-src debe incluir 'self' (y puede
# agregar el origen de tokenizacion de la pasarela).
CSP_ESPERADA: dict[str, set[str]] = {
    "default-src": {"'self'"},
    "script-src": {"'self'"},
    "style-src": {"'self'"},
    "img-src": {"'self'", "data:", "blob:"},
    "font-src": {"'self'"},
    "worker-src": {"'self'"},
    "manifest-src": {"'self'"},
    "object-src": {"'none'"},
    "base-uri": {"'self'"},
    "form-action": {"'self'"},
    "frame-ancestors": {"'none'"},
}
CABECERAS_FIJAS = {
    "strict-transport-security": "max-age=31536000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(self), microphone=(), geolocation=()",
    "cross-origin-opener-policy": "same-origin",
}

# E11 §2.2 no fija el nombre de la "cabecera de estado de cache" (duda 61). Se aceptan
# los nombres habituales de nginx y la cabecera estandar Cache-Status (RFC 9211).
CABECERAS_ESTADO_CACHE = ("x-cache-status", "x-cache", "x-kc-cache", "x-proxy-cache", "x-micro-cache", "cache-status")


def cliente(http2: bool = False) -> httpx.Client:
    return httpx.Client(base_url=config.BASE, verify=config.verificar_tls(), timeout=30.0, follow_redirects=False)


def normalizar(valor: str) -> str:
    return re.sub(r"\s+", " ", valor.strip().rstrip(";")).lower()


def directivas_csp(valor: str) -> dict[str, set[str]]:
    resultado: dict[str, set[str]] = {}
    for parte in valor.split(";"):
        trozos = parte.split()
        if trozos:
            resultado[trozos[0].lower()] = set(trozos[1:])
    return resultado


def problemas_de_cabeceras(r: httpx.Response) -> list[str]:
    """Lo que le falta a una respuesta respecto de E10 §8 (vacio = cumple)."""
    faltan: list[str] = []
    for nombre, esperado in CABECERAS_FIJAS.items():
        valor = r.headers.get(nombre)
        if valor is None:
            faltan.append(f"falta {nombre}")
        elif normalizar(valor) != normalizar(esperado):
            faltan.append(f"{nombre}: {valor!r} (se esperaba {esperado!r})")
    csp = r.headers.get("content-security-policy")
    if csp is None:
        faltan.append("falta content-security-policy")
        return faltan
    if "'unsafe-inline'" in csp or "'unsafe-eval'" in csp:
        faltan.append(f"CSP con unsafe-inline o unsafe-eval: {csp}")
    d = directivas_csp(csp)
    for directiva, valores in CSP_ESPERADA.items():
        if d.get(directiva) != valores:
            faltan.append(f"CSP {directiva}: {sorted(d.get(directiva, set()))} (se esperaba {sorted(valores)})")
    connect = d.get("connect-src")
    if not connect or "'self'" not in connect:
        faltan.append(f"CSP connect-src sin 'self': {sorted(connect or [])}")
    return faltan


def estado_cache(r: httpx.Response) -> str | None:
    for nombre in CABECERAS_ESTADO_CACHE:
        if nombre in r.headers:
            return f"{nombre}: {r.headers[nombre]}"
    return None


def es_acierto(r: httpx.Response) -> bool:
    valor = estado_cache(r)
    return bool(valor) and re.search(r"\bhit\b", valor.split(":", 1)[1], re.I) is not None


def un_asset(c: httpx.Client) -> str:
    """Ruta de un archivo de `/assets/` sacada de `index.html`."""
    html = c.get("/").text
    m = re.search(r'(/assets/[^"\']+\.(?:js|css))', html)
    assert m, f"index.html no referencia ningun /assets/*.js o .css: {html[:300]}"
    return m.group(1)


# --- TLS --------------------------------------------------------------------------------------
def probar_tls(version: ssl.TLSVersion) -> tuple[bool, str]:
    """(aceptada, detalle). Fuerza una sola version; baja el nivel de seguridad del
    cliente para que un rechazo sea del servidor y no de nuestro OpenSSL."""
    partes = urlsplit(config.BASE)
    host, puerto = partes.hostname or "localhost", partes.port or 443
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        ctx.minimum_version = version
        ctx.maximum_version = version
    try:
        with socket.create_connection((host, puerto), 10) as s, ctx.wrap_socket(s, server_hostname=host) as t:
            return True, str(t.version())
    except ssl.SSLError as e:
        return False, str(e.reason or e)


ALERTAS_DEL_SERVIDOR = ("ALERT_PROTOCOL_VERSION", "UNSUPPORTED_PROTOCOL", "WRONG_VERSION_NUMBER", "ALERT_HANDSHAKE_FAILURE")
ERRORES_DEL_CLIENTE = ("NO_PROTOCOLS_AVAILABLE", "NO_CIPHERS_AVAILABLE")


# --- rafagas ---------------------------------------------------------------------------------------
def rafaga(ruta: str, cantidad: int = 30, cabeceras: dict[str, str] | None = None) -> tuple[list[httpx.Response], float]:
    """`cantidad` GET seguidos por una sola conexion, lo mas rapido posible.
    Devuelve las respuestas en orden de envio y los segundos que tomo."""
    with cliente() as c:
        # Abre la conexion antes de medir con un archivo estatico: esta fuera de /api/ y no
        # gasta fichas del limite por origen (E11 §2.2). Antes se usaba /api/v1/salud/vivo,
        # que si contaba y corria en uno el primer 429 de la rafaga (duda 227).
        c.get("/manifest.webmanifest")
        t0 = time.monotonic()
        respuestas = [c.get(ruta, headers=cabeceras or {}) for _ in range(cantidad)]
        return respuestas, time.monotonic() - t0


def describir_rafaga(rs: list[httpx.Response]) -> str:
    return " ".join(str(r.status_code) for r in rs)


def retry_after(r: httpx.Response) -> Any:
    return r.headers.get("retry-after")
