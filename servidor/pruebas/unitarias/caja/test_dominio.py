"""Arqueo de caja sin base de datos (E09 §17.2; RN-46; CA-RF-TAQ-04-2)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kuntur.caja import dominio
from kuntur.caja.dominio import Movimiento


def test_el_ejemplo_de_CA_RF_TAQ_04_2() -> None:
    """Fondo 200, ventas 36 + 18 en efectivo y 36 en Yape, reembolso de 18 en efectivo → 236.
    ``ventas`` va en bruto (duda 51 de la verificadora)."""
    movs = [
        Movimiento("venta", "efectivo", 3600),
        Movimiento("venta", "efectivo", 1800),
        Movimiento("venta", "yape", 3600),
        Movimiento("reembolso", "efectivo", dominio.monto_de("reembolso", 1800)),
    ]
    a = dominio.arquear(20000, movs)
    assert a.ventas == {"efectivo": 5400, "yape": 3600, "tarjeta": 0}
    assert a.reembolsos_efectivo == 1800
    assert a.efectivo_esperado == 23600


def test_la_diferencia_de_tarifa_entra_al_efectivo_pero_no_a_ventas() -> None:
    a = dominio.arquear(0, [Movimiento("diferencia_tarifa", "efectivo", 550)])
    assert a.efectivo_esperado == 550 and a.ventas["efectivo"] == 0
    b = dominio.arquear(0, [Movimiento("diferencia_tarifa", "tarjeta", 550)])
    assert b.efectivo_esperado == 0


def test_signo_de_los_movimientos_y_de_la_diferencia() -> None:
    assert dominio.monto_de("venta", 100) == 100
    assert dominio.monto_de("reembolso", 100) == -100
    with pytest.raises(ValueError):
        dominio.monto_de("venta", 0)
    assert dominio.con_signo(-600) == "-6.00"
    assert dominio.con_signo(150) == "1.50"
    assert dominio.con_signo(0) == "0.00"


@given(
    st.integers(0, 10**6),
    st.lists(
        st.tuples(
            st.sampled_from(["venta", "reembolso", "diferencia_tarifa"]),
            st.sampled_from(dominio.MEDIOS),
            st.integers(1, 10**5),
        ),
        max_size=30,
    ),
)
def test_esperado_es_fondo_mas_efectivo_menos_reembolsos(fondo: int, crudos: list) -> None:  # type: ignore[type-arg]
    movs = [Movimiento(t, m, dominio.monto_de(t, c)) for t, m, c in crudos]
    a = dominio.arquear(fondo, movs)
    entra = sum(c for t, m, c in crudos if m == "efectivo" and t != "reembolso")
    sale = sum(c for t, m, c in crudos if m == "efectivo" and t == "reembolso")
    assert a.efectivo_esperado == fondo + entra - sale
    assert a.reembolsos_efectivo == sale
    assert sum(a.ventas.values()) == sum(c for t, _, c in crudos if t == "venta")
