"""Lee o cambia `fila_max_activos` como gerente (variante de la prueba de estres, V01 §4.6). T-053.

    cd pruebas && uv run python ../guiones/parametro_fila.py            # imprime el valor
    cd pruebas && uv run python ../guiones/parametro_fila.py 20000      # lo cambia e imprime el anterior

Usa `PUT /admin/parametros/fila_max_activos` (la ruta real, con su auditoria) con una sesion de
personal de la API de apoyo. Despues de cambiarlo espera 11 s: la cache de parametros de `api`
dura hasta 10 s (duda 4). No imprime la cookie ni el CSRF.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "pruebas"))

from kc.apoyo import Apoyo  # noqa: E402
from kc.preventas import GERENTE  # noqa: E402

CLAVE = "fila_max_activos"
CACHE_PARAMETROS_SEG = 11


def main() -> None:
    gerente = Apoyo().personal(GERENTE)
    r = gerente.get("/admin/parametros")
    r.raise_for_status()
    actual = next(p["valor"] for p in r.json()["items"] if p["clave"] == CLAVE)
    if len(sys.argv) < 2:
        print(actual)
        return
    nuevo = int(sys.argv[1])
    r = gerente.put(f"/admin/parametros/{CLAVE}", json={"valor": nuevo})
    if r.status_code != 200:
        sys.exit(f"PUT {CLAVE} respondio {r.status_code}")
    time.sleep(CACHE_PARAMETROS_SEG)
    print(f"{CLAVE}: {actual} -> {nuevo}")


if __name__ == "__main__":
    main()
