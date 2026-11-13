"""Direcciones y secretos del entorno de prueba (V03 §1)."""

from __future__ import annotations

import os
import ssl
import subprocess
from functools import cache
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]

BASE = os.environ.get("KC_URL_PUBLICA", "https://localhost:8443").rstrip("/")
API = f"{BASE}/api/v1"
PRUEBA = f"{BASE}/api/prueba"
SIMULADOR = os.environ.get("KC_URL_SIMULADOR", "http://localhost:9000").rstrip("/")
MAILPIT = os.environ.get("KC_URL_MAILPIT", "http://localhost:8025").rstrip("/")

# V03 §3.5
CONTRASENA_PERSONAL = "Kuntur-Prueba-2026!"
TOTP_SEMILLA = "JBSWY3DPEHPK3PXP"

ZONA_LIMA = "America/Lima"


def _leer_env(clave: str) -> str | None:
    archivo = RAIZ_REPO / ".env"
    if not archivo.exists():
        return None
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        if linea.startswith(f"{clave}="):
            return linea.split("=", 1)[1].strip().strip('"').strip("'")
    return None


@cache
def clave_prueba() -> str:
    """Valor de la cabecera X-KC-Clave-Prueba (V03 §2)."""
    valor = os.environ.get("KC_CLAVE_PRUEBA") or _leer_env("KC_CLAVE_PRUEBA")
    if not valor:
        raise RuntimeError("Defina KC_CLAVE_PRUEBA o ejecute make preparar")
    return valor


@cache
def verificar_tls() -> ssl.SSLContext | bool:
    """Certificado raiz de mkcert si existe; si no, sin verificar (solo local)."""
    ruta = os.environ.get("KC_CA_RAIZ")
    if not ruta:
        try:
            raiz = subprocess.run(
                ["mkcert", "-CAROOT"], capture_output=True, text=True, check=True
            ).stdout.strip()
            ruta = str(Path(raiz) / "rootCA.pem")
        except (OSError, subprocess.CalledProcessError):
            ruta = ""
    if ruta and Path(ruta).exists():
        return ssl.create_default_context(cafile=ruta)
    return False


@cache
def variable(clave: str) -> str | None:
    """Variable de entorno o, si falta, su valor en `.env` (E02 §12)."""
    return os.environ.get(clave) or _leer_env(clave)
