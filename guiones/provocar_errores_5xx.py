"""Provoca 5xx **del sistema** para la evidencia de CA-RNF-OPE-01-2 (alerta ``ErroresAltos``).

    cd pruebas && uv run python ../guiones/provocar_errores_5xx.py [--minutos 7]

Un 500 del simulador de la pasarela **no** produce un 5xx del sistema: ``cobrar`` lo reintenta y
responde 202 o 503 (E09 §5.4; duda 112 de la verificadora). Para tener 5xx de verdad se usa un punto
de falla que ya existe en E09 §5.6, ``antes_de_cobrar`` con la accion ``abortar``: la peticion
``POST /compras/{id}/pagos`` lanza ``FallaInyectada`` justo despues de registrar el intento y el
sistema responde ``500 ERROR_INTERNO``. Cada vuelta hace un apartado (201), una compra (201) y un
pago (500): un tercio de las peticiones son 5xx, muy por encima del 2 % de ``ErroresAltos``.

Solo funciona en ``local`` y ``prueba`` (usa ``/api/prueba/*``). Al terminar quita la falla.
"""

import argparse
import sys
import time
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "pruebas"))

from kc.apoyo import Apoyo  # noqa: E402
from kc.asientos import apartar_ok, con_pase, ids  # noqa: E402
from kc.compras import crear_ok, fallas, pagar  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--minutos", type=float, default=7.0, help="cuanto sostener los 5xx")
    args = parser.parse_args()

    base = Apoyo()
    base.reinicio("base")  # escenario conocido: las funciones de pruebas anteriores estorban
    fn = base.funcion()
    funcion_id = str(fn["funcion_id"])
    filas = iter("ABCDEFGHI")
    cinco = total = 0
    fallas(base, {"antes_de_cobrar": "abortar"})
    try:
        fin = time.monotonic() + args.minutos * 60
        while time.monotonic() < fin:
            fila = next(filas, None)
            if (
                fila is None
            ):  # otra funcion al acabar las filas (A a I: la J tiene asientos restringidos)
                fn = base.funcion()
                funcion_id = str(fn["funcion_id"])
                filas = iter("ABCDEFGHI")
                continue
            (u,) = con_pase(base, funcion_id, prefijo=f"err5xx-{uuid.uuid4().hex[:4]}")
            c = crear_ok(u, apartar_ok(u, funcion_id, ids(fn, [f"{fila}-1", f"{fila}-2"])))
            r, _ = pagar(u, c["id"], "tarjeta")
            total += 1
            cinco += r.status_code >= 500
    finally:
        fallas(base, {})
    print(f"{total} pagos, {cinco} respondieron 5xx")
    sys.exit(0 if cinco else 1)


if __name__ == "__main__":
    main()
