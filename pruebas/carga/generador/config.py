"""Direcciones y secretos del entorno de prueba (V03 §1-2).

Copia minima de `pruebas/kc/config.py`: el generador vive en su propio entorno
de `uv` (aiohttp + uvloop) y no depende de httpx.
"""

from __future__ import annotations

import os
import ssl
import subprocess
from functools import cache
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]

BASE = os.environ.get("KC_URL_PUBLICA", "https://localhost:8443").rstrip("/")
API = f"{BASE}/api/v1"
PRUEBA = f"{BASE}/api/prueba"
# La pasarela es externa en produccion: el navegador tokeniza contra ella, no
# contra nuestro proxy. Por eso se usa el simulador directo (V03 §1).
SIMULADOR = os.environ.get("KC_URL_SIMULADOR", "http://localhost:9000").rstrip("/")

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
def variable(clave: str) -> str | None:
    return os.environ.get(clave) or _leer_env(clave)


def clave_prueba() -> str:
    valor = variable("KC_CLAVE_PRUEBA")
    if not valor:
        raise RuntimeError("Defina KC_CLAVE_PRUEBA o ejecute make preparar")
    return valor


def clave_pasarela() -> str:
    valor = variable("KC_PASARELA_CLAVE_PUBLICA")
    if not valor:
        raise RuntimeError("Falta KC_PASARELA_CLAVE_PUBLICA (make preparar)")
    return valor


def contexto_tls() -> ssl.SSLContext | bool:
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
