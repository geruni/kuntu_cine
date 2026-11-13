"""Calculo de la ultima hora programada de los trabajos de hora fija (E02 §9)."""

from datetime import UTC, datetime, time

import pytest

from kuntur.worker import Diaria, Semanal, Trabajo


async def _nada(_: object) -> None:
    return None


def _utc(texto: str) -> datetime:
    return datetime.fromisoformat(texto).astimezone(UTC)


@pytest.mark.parametrize(
    ("ahora", "esperada"),
    [
        # 03:00 en Lima es 08:00 UTC.
        ("2026-11-12T10:00:00-05:00", "2026-11-12T03:00:00-05:00"),
        ("2026-11-12T03:00:00-05:00", "2026-11-12T03:00:00-05:00"),
        ("2026-11-12T02:59:59-05:00", "2026-11-11T03:00:00-05:00"),
        # Pasada la medianoche UTC sigue siendo el dia anterior en Lima.
        ("2026-11-13T01:00:00+00:00", "2026-11-12T03:00:00-05:00"),
    ],
)
def test_diaria(ahora: str, esperada: str) -> None:
    assert Diaria(time(3, 0)).ultima_hasta(_utc(ahora)) == _utc(esperada)


@pytest.mark.parametrize(
    ("ahora", "esperada"),
    [
        # 2026-11-16 es lunes.
        ("2026-11-16T03:00:00-05:00", "2026-11-16T03:00:00-05:00"),
        ("2026-11-16T02:00:00-05:00", "2026-11-09T03:00:00-05:00"),
        ("2026-11-19T12:00:00-05:00", "2026-11-16T03:00:00-05:00"),
    ],
)
def test_semanal(ahora: str, esperada: str) -> None:
    assert Semanal(0, time(3, 0)).ultima_hasta(_utc(ahora)) == _utc(esperada)


def test_trabajo_tiene_intervalo_o_programacion() -> None:
    with pytest.raises(ValueError):
        Trabajo("x", _nada)
    with pytest.raises(ValueError):
        Trabajo("x", _nada, cada_seg=1, programacion=Diaria(time(3)))
