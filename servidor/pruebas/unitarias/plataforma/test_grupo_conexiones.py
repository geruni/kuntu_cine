"""Conexiones de la base por proceso de la API (T-053): el total por replica no crece."""

import pytest

from kuntur.plataforma.bd import CONEXIONES_API_POR_REPLICA, grupo_por_proceso
from kuntur.plataforma.config import Config


def test_con_2_procesos_es_el_grupo_de_siempre() -> None:
    # E11 §2.1: 4 procesos x 15 (10 + 5).
    assert grupo_por_proceso(2) == (10, 5)


@pytest.mark.parametrize("procesos", [1, 2, 3, 4, 6])
def test_el_total_por_replica_no_pasa_el_presupuesto(procesos: int) -> None:
    tamano, desborde = grupo_por_proceso(procesos)
    assert tamano >= 1
    assert procesos * (tamano + desborde) <= CONEXIONES_API_POR_REPLICA


def test_los_procesos_salen_de_web_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEB_CONCURRENCY", "3")
    assert Config().procesos_api == 3  # type: ignore[call-arg]
    monkeypatch.delenv("WEB_CONCURRENCY")
    assert Config().procesos_api == 2  # type: ignore[call-arg]
