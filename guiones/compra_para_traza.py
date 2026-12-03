"""Hace una compra con tarjeta por la API y escribe su ``X-Traza-Id`` (evidencia de OPE-01-1).

    cd pruebas && uv run python ../guiones/compra_para_traza.py

Imprime una linea ``compra_id traza_id``. Con ese ``traza_id`` se busca la traza en Grafana
(Explorar → Tempo) y, desde ella, sus registros (``guiones/capturas_observabilidad.mjs`` lo hace).
Solo funciona en ``local`` y ``prueba`` (usa ``/api/prueba/*``).
"""

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "pruebas"))

from kc.apoyo import Apoyo  # noqa: E402
from kc.asientos import apartar_ok, con_pase, ids  # noqa: E402
from kc.compras import crear_ok, esperar_estado_compra, pagar  # noqa: E402
from kc.http import esperar_estado  # noqa: E402


def main() -> None:
    base = Apoyo()
    base.reinicio("base")
    fn = base.funcion()
    funcion_id = str(fn["funcion_id"])
    (u,) = con_pase(base, funcion_id, prefijo="traza")
    c = crear_ok(u, apartar_ok(u, funcion_id, ids(fn, ["E-1", "E-2"])))
    r, _ = pagar(u, c["id"], "tarjeta")
    esperar_estado(r, 200, 201, 202)
    esperar_estado_compra(base, u, c["id"], ("completada",), maximo_s=30)
    # El outbox.despachar lo corre el worker por su cuenta (cada 1 s): se espera en vez de forzarlo
    # por la API de pruebas, que lo ejecutaria en el proceso de la API y no en el del worker.
    time.sleep(6)
    print(c["id"], r.headers["X-Traza-Id"])


if __name__ == "__main__":
    main()
