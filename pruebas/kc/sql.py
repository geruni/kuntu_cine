"""SQL de solo lectura (V03 §1: `postgresql://kuntur_lectura@localhost:5432/kuntur`).

V03 lo reserva para los invariantes, pero dos criterios lo piden expresamente: CA-RF-CLI-20-3
("por SQL, `cuenta` no tiene correo ni nombre") y la mitad "el usuario de la aplicacion no
puede hacer UPDATE ni DELETE" de CA-RF-ADM-03-2.

Como `make invariantes`, se entra por `docker compose exec db psql`. El rol `kuntur_lectura`
de V03 §1 aun no existe (duda 6 y duda nueva): si falta, se usa `kuntur` con
`default_transaction_read_only=on`, de modo que ninguna consulta pueda escribir.
"""

from __future__ import annotations

import subprocess
from functools import cache

from kc import config


def _psql(usuario: str, sql: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "docker", "compose", "exec", "-T", "-e", "PGOPTIONS=-c default_transaction_read_only=on",
            "db", "psql", "-U", usuario, "-d", "kuntur", "-At", "-F", "\t", "-v", "ON_ERROR_STOP=1", "-c", sql,
        ],
        cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=60,
    )


@cache
def usuario_lectura() -> str:
    r = _psql("kuntur_lectura", "SELECT 1")
    return "kuntur_lectura" if r.returncode == 0 else "kuntur"


def filas(sql: str) -> list[list[str]]:
    """Ejecuta `sql` en una transaccion de solo lectura; devuelve las filas como texto."""
    r = _psql(usuario_lectura(), sql)
    assert r.returncode == 0, f"psql fallo: {r.stderr.strip()}\n  {sql}"
    return [linea.split("\t") for linea in r.stdout.splitlines() if linea != ""]


def literal(texto: str) -> str:
    """Literal SQL seguro para un identificador que la prueba ya conoce (uuid, codigo)."""
    return "'" + texto.replace("'", "''") + "'"
