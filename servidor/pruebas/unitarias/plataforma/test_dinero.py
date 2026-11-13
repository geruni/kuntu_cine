"""Redondeos y formato de E09 §1."""

from decimal import Decimal

import pytest

from kuntur.plataforma import dinero
from kuntur.plataforma.errores import ErrorDeNegocio


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        (0, 0),
        (1824, 1800),
        (1825, 1850),  # empate: sube (S-04)
        (1826, 1850),
        (1874, 1850),
        (1875, 1900),  # empate: sube
        (Decimal("1824.99"), 1800),
        (Decimal("1825.00"), 1850),
        (Decimal("24.999"), 0),
        (Decimal("25"), 50),
        (1850, 1850),
    ],
)
def test_redondear_050(entrada: int | Decimal, esperado: int) -> None:
    assert dinero.redondear_050(entrada) == esperado


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        (Decimal("1567.49"), 1567),
        (Decimal("1567.5"), 1568),  # empate: sube
        (Decimal("1567.51"), 1568),
        (1567, 1567),
    ],
)
def test_redondear_centimo(entrada: int | Decimal, esperado: int) -> None:
    assert dinero.redondear_centimo(entrada) == esperado


@pytest.mark.parametrize(
    ("total", "base", "igv"),
    [
        (1850, 1568, 282),  # 1850 / 1.18 = 1567.796… → 1568
        (1180, 1000, 180),
        (100, 85, 15),  # 84.745… → 85
        (59, 50, 9),  # 50.0 exacto
        (0, 0, 0),
    ],
)
def test_separar_igv(total: int, base: int, igv: int) -> None:
    assert dinero.separar_igv(total) == (base, igv)
    assert sum(dinero.separar_igv(total)) == total


def test_separar_igv_suma_siempre_el_total() -> None:
    for total in range(0, 20001, 7):
        b, i = dinero.separar_igv(total)
        assert b + i == total
        assert b == dinero.redondear_centimo(Decimal(total) / Decimal("1.18"))


@pytest.mark.parametrize(
    ("texto", "centimos"), [("18.50", 1850), ("0.00", 0), ("9999999.99", 999999999)]
)
def test_texto_ida_y_vuelta(texto: str, centimos: int) -> None:
    assert dinero.desde_texto(texto) == centimos
    assert dinero.a_texto(centimos) == texto


@pytest.mark.parametrize(
    "texto", ["18.5", "18", "18,50", "-1.00", "18.500", " 18.50", "12345678.00", "1e3", "", "۱۸.۵۰"]
)
def test_texto_invalido_es_validacion(texto: str) -> None:
    with pytest.raises(ErrorDeNegocio) as exc:
        dinero.desde_texto(texto, campo="precio")
    assert exc.value.codigo == "VALIDACION"
    assert exc.value.datos["errores"][0]["campo"] == "precio"


def test_float_no_se_acepta() -> None:
    with pytest.raises(TypeError):
        dinero.redondear_050(18.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        dinero.redondear_centimo(True)
    with pytest.raises(TypeError):
        dinero.a_texto(18.5)  # type: ignore[arg-type]


def test_a_texto_rechaza_negativos_y_desbordes() -> None:
    with pytest.raises(ValueError, match="negativos"):
        dinero.a_texto(-1)
    with pytest.raises(ValueError, match="rango"):
        dinero.a_texto(1_000_000_000)
