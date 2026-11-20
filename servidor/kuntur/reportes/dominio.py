"""Formato de los reportes CSV (RF-FIN-03, E07 §14). Reglas puras: sin base de datos ni reloj.

UTF-8 con BOM (para que una hoja de calculo en es-PE reconozca la codificacion), separador ``;``
y fin de linea ``\\r\\n`` (RFC 4180). Una celda que empieza con ``=``, ``+``, ``-``, ``@``, un
tabulador o un retorno se escribe con ``'`` delante: una hoja de calculo la tomaria por una formula
(inyeccion de formulas, CA-RF-FIN-03-1). El criterio solo nombra ``=``; los demas son los mismos
disparadores de formula y neutralizarlos es lo mas conservador.
"""

import csv
import io
from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_UP, Decimal

BOM = "\ufeff"
SEPARADOR = ";"
INICIOS_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def celda(valor: object) -> str:
    if valor is None:
        return ""
    texto = str(valor)
    return "'" + texto if texto.startswith(INICIOS_PELIGROSOS) else texto


def a_csv(encabezado: Sequence[str], filas: Iterable[Sequence[object]]) -> bytes:
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=SEPARADOR, lineterminator="\r\n")
    escritor.writerow([celda(c) for c in encabezado])
    for fila in filas:
        escritor.writerow([celda(c) for c in fila])
    return (BOM + salida.getvalue()).encode("utf-8")


def fraccion(parte: int, total: int) -> str:
    """Una ocupacion del panel: ``parte / total`` como texto con 3 decimales, redondeo de E09
    §1.3 (empate hacia arriba). Texto, como el dinero (E07 §1), para no pasar por ``float``.
    ``total`` 0 da ``"0.000"``."""
    if total <= 0:
        return "0.000"
    return str((Decimal(parte) / Decimal(total)).quantize(Decimal("0.001"), ROUND_HALF_UP))
