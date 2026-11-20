"""Reglas puras del pronostico (E09 §15)."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest

from kuntur.pronostico import dominio

LIMA = dominio.ZONA


@pytest.mark.parametrize(
    ("ahora", "jueves"),
    [
        ("2026-11-16T03:00", "2026-11-19"),  # lunes: la siguiente empieza este jueves
        ("2026-11-18T23:59", "2026-11-19"),  # miercoles
        ("2026-11-19T00:00", "2026-11-26"),  # jueves: empieza la actual, la siguiente es la otra
        ("2026-11-22T12:00", "2026-11-26"),  # domingo
    ],
)
def test_semana_siguiente(ahora: str, jueves: str) -> None:
    assert dominio.semana_siguiente(datetime.fromisoformat(ahora).replace(tzinfo=LIMA)) == (
        date.fromisoformat(jueves)
    )


def test_semana_siguiente_en_hora_de_lima() -> None:
    # Jueves 02:00 UTC = miercoles 21:00 en Lima: todavia es la semana anterior.
    assert dominio.semana_siguiente(datetime.fromisoformat("2026-11-19T02:00+00:00")) == date(
        2026, 11, 19
    )


@pytest.mark.parametrize(
    ("hora", "franja"),
    [(time(11), 0), (time(14), 0), (time(15), 1), (time(17), 1), (time(19), 2), (time(23), 2)],
)
def test_franja(hora: time, franja: int) -> None:
    assert dominio.franja(hora) == franja


def test_semanas_desde_estreno() -> None:
    assert dominio.semanas_desde_estreno(date(2026, 11, 20), date(2026, 11, 20)) == 0
    assert dominio.semanas_desde_estreno(date(2026, 11, 26), date(2026, 11, 20)) == 0
    assert dominio.semanas_desde_estreno(date(2026, 11, 27), date(2026, 11, 20)) == 1
    assert dominio.semanas_desde_estreno(date(2026, 11, 1), date(2026, 11, 20)) == 0  # preventa


def test_lo_guardado_respeta_las_columnas() -> None:
    assert dominio.ocupacion_guardada(1.2) == Decimal("1.000")
    assert dominio.ocupacion_guardada(-0.1) == Decimal("0.000")
    assert dominio.ocupacion_guardada(0.2345) == Decimal("0.235")  # el empate sube
    oc = dominio.ocupacion_guardada(0.2345)
    assert dominio.entradas_esperadas(oc, 150) == Decimal("35.3")  # 35,25 → 35,3
    assert dominio.unidades_guardadas(-3.0) == Decimal("0.0")
