"""Dinero en centimos enteros (E09 §1).

Todo monto es ``int`` de centimos; los calculos intermedios usan ``Decimal``. ``float`` no se acepta
en ninguna entrada: un ``float`` ya perdio precision antes de llegar aqui.
"""

import re
from decimal import ROUND_HALF_UP, Decimal

from kuntur.plataforma.errores import ErrorDeNegocio

# ASCII: sin la bandera, \d acepta digitos de otros alfabetos e int() los convierte.
PATRON_TEXTO = re.compile(r"^\d{1,7}\.\d{2}$", re.ASCII)  # E07 §1
TASA_IGV = Decimal("1.18")  # S-08

Numero = int | Decimal


def _a_decimal(x: Numero) -> Decimal:
    # bool es subclase de int y float no es exacto: ambos son errores de programacion.
    if isinstance(x, bool) or not isinstance(x, int | Decimal):
        raise TypeError(f"se esperaba int o Decimal, llego {type(x).__name__}")
    return Decimal(x)


def redondear_centimo(x: Numero) -> int:
    """Entero mas cercano; el empate sube (E09 §1.3)."""
    return int(_a_decimal(x).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def redondear_050(x: Numero) -> int:
    """Multiplo de 50 centimos mas cercano; el empate sube (E09 §1.2, S-04)."""
    return int((_a_decimal(x) / 50).quantize(Decimal(1), rounding=ROUND_HALF_UP)) * 50


def separar_igv(total_centimos: int) -> tuple[int, int]:
    """Devuelve ``(base, igv)`` con ``base + igv == total`` (E09 §1.4, S-08)."""
    base = redondear_centimo(_a_decimal(total_centimos) / TASA_IGV)
    return base, total_centimos - base


def a_texto(centimos: int) -> str:
    """``1850`` → ``"18.50"`` (E07 §1)."""
    if isinstance(centimos, bool) or not isinstance(centimos, int):
        raise TypeError("los centimos son un entero")
    if centimos < 0:
        raise ValueError("el formato de E07 §1 no admite montos negativos")
    texto = f"{centimos // 100}.{centimos % 100:02d}"
    if not PATRON_TEXTO.match(texto):
        raise ValueError("monto fuera del rango de E07 §1")
    return texto


def desde_texto(texto: str, campo: str = "monto") -> int:
    """``"18.50"`` → ``1850``. Todo texto que no cumpla E07 §1 es ``VALIDACION`` (E09 §1.5)."""
    if not isinstance(texto, str) or not PATRON_TEXTO.match(texto):
        raise ErrorDeNegocio(
            "VALIDACION",
            "El monto debe tener la forma 18.50.",
            errores=[{"campo": campo, "mensaje": "Formato de monto invalido"}],
        )
    enteros, decimales = texto.split(".")
    return int(enteros) * 100 + int(decimales)
