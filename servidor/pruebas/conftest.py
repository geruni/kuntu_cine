"""Configuracion minima para crear la app en pruebas de caja blanca.

Las llaves son de relleno (32 bytes en base64) y nunca son las de un entorno real.
"""

import base64
import os

_LLAVE = base64.b64encode(bytes(range(32))).decode()

for _nombre, _valor in {
    "KC_ENTORNO": "prueba",
    "KC_BD_URL": "postgresql+asyncpg://kuntur:kuntur@127.0.0.1:1/kuntur",
    "KC_REDIS_URL": "redis://127.0.0.1:1/0",
    "KC_CLAVE_DATOS": _LLAVE,
    "KC_CLAVE_INDICE": _LLAVE,
    "KC_CLAVE_SESION": _LLAVE,
    "KC_OTEL_ENDPOINT": "",
}.items():
    os.environ.setdefault(_nombre, _valor)
