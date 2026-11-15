"""Decision de la puerta en linea (E09 §10.1, RN-36, RN-37, RN-38). Sin base de datos."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kuntur.ingreso import dominio

INICIA = datetime(2026, 11, 19, 19, 30, tzinfo=UTC)
LOL, CUS = uuid4(), uuid4()
FUNCION, OTRA = uuid4(), uuid4()


def _caso(**cambios: object) -> dominio.Caso:
    base = dominio.Caso(
        tipo="ingreso",
        ahora=INICIA - timedelta(minutes=10),
        sede_puerta=LOL,
        funciones_activas=frozenset({FUNCION}),
        funcion_id=FUNCION,
        sede_funcion=LOL,
        ventana_ingreso=dominio.ventana(INICIA, 30, 30),
        termina_en=INICIA + timedelta(minutes=120),
        estado="vigente",
        fuera=False,
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


def test_vigente_en_la_ventana_se_acepta() -> None:
    assert dominio.decidir(_caso()) == (None, "usada")


@pytest.mark.parametrize(
    ("estado", "motivo"),
    [
        ("usada", "ENTRADA_YA_USADA"),
        ("anulada", "ENTRADA_ANULADA"),
        ("en_reventa", "ENTRADA_EN_REVENTA"),
        ("vencida", "ENTRADA_VENCIDA"),
    ],
)
def test_ingreso_por_estado(estado: str, motivo: str) -> None:
    assert dominio.decidir(_caso(estado=estado)) == (motivo, None)


def test_la_sede_va_antes_que_la_funcion_y_que_la_ventana() -> None:
    caso = _caso(sede_funcion=CUS, funciones_activas=frozenset(), ahora=INICIA + timedelta(days=3))
    assert dominio.decidir(caso) == ("OTRA_SEDE", None)


def test_otra_funcion_antes_que_la_ventana_y_el_estado() -> None:
    caso = _caso(
        funciones_activas=frozenset({OTRA}), estado="usada", ahora=INICIA - timedelta(days=1)
    )
    assert dominio.decidir(caso) == ("OTRA_FUNCION", None)


def test_fuera_de_horario_antes_que_el_estado() -> None:
    caso = _caso(estado="anulada", ahora=INICIA - timedelta(minutes=31))
    assert dominio.decidir(caso) == ("FUERA_DE_HORARIO", None)


@pytest.mark.parametrize(
    ("desplazamiento", "dentro"),
    [
        (timedelta(minutes=-30, microseconds=-1), False),
        (timedelta(minutes=-30), True),  # RN-36: el borde de apertura entra
        (timedelta(minutes=30), True),  # y el de cierre tambien
        (timedelta(minutes=30, microseconds=1), False),
    ],
)
def test_bordes_de_la_ventana_rn_36(desplazamiento: timedelta, dentro: bool) -> None:
    motivo, _ = dominio.decidir(_caso(ahora=INICIA + desplazamiento))
    assert (motivo is None) is dentro


def test_salida_y_reingreso_rn_37() -> None:
    assert dominio.decidir(_caso(tipo="salida", estado="usada")) == (None, "salida")
    assert dominio.decidir(_caso(tipo="salida", estado="usada", fuera=True)) == (
        "ENTRADA_NO_INGRESADA",
        None,
    )
    assert dominio.decidir(_caso(tipo="salida")) == ("ENTRADA_NO_INGRESADA", None)
    assert dominio.decidir(_caso(tipo="reingreso", estado="usada", fuera=True)) == (
        None,
        "reingreso",
    )
    assert dominio.decidir(_caso(tipo="reingreso", estado="usada")) == (
        "SIN_SALIDA_REGISTRADA",
        None,
    )


def test_la_salida_no_mira_la_ventana_de_ingreso() -> None:
    caso = _caso(tipo="salida", estado="usada", ahora=INICIA + timedelta(minutes=90))
    assert dominio.decidir(caso) == (None, "salida")


def test_reingreso_solo_hasta_que_termina_la_funcion() -> None:
    termina = INICIA + timedelta(minutes=120)
    en_el_borde = _caso(tipo="reingreso", estado="usada", fuera=True, ahora=termina)
    assert dominio.decidir(en_el_borde) == (None, "reingreso")
    tarde = replace(en_el_borde, ahora=termina + timedelta(seconds=1))
    assert dominio.decidir(tarde) == ("FUERA_DE_HORARIO", None)


def test_ventana_toca_el_horizonte() -> None:
    v = dominio.ventana(INICIA, 30, 30)
    assert v.toca(INICIA - timedelta(hours=6, minutes=30), INICIA - timedelta(minutes=30))
    assert not v.toca(INICIA - timedelta(hours=7), INICIA - timedelta(minutes=31))
    assert v.toca(INICIA + timedelta(minutes=30), INICIA + timedelta(hours=6))
    assert not v.toca(INICIA + timedelta(minutes=31), INICIA + timedelta(hours=6))


def test_alerta_al_90_por_ciento_en_sala_prime() -> None:
    assert not dominio.en_alerta(53, 60, 90)
    assert dominio.en_alerta(54, 60, 90)
    assert dominio.porcentaje(54, 60) == 90
    assert dominio.porcentaje(53, 60) == 88
    assert dominio.porcentaje(0, 0) == 0 and not dominio.en_alerta(0, 0, 90)


@given(st.integers(0, 10_000), st.integers(1, 10_000), st.integers(1, 100))
def test_alerta_es_la_comparacion_exacta(dentro: int, capacidad: int, pct: int) -> None:
    from fractions import Fraction

    assert dominio.en_alerta(dentro, capacidad, pct) == (
        Fraction(dentro, capacidad) >= Fraction(pct, 100)
    )
