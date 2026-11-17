"""Reglas puras de las cortesias (E09 §16; RN-20; CB-64)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from kuntur.cortesias import dominio
from kuntur.plataforma.errores import ErrorDeNegocio

F1 = UUID("00000000-0000-7000-8000-000000000001")
F2 = UUID("00000000-0000-7000-8000-000000000002")
A = [UUID(f"00000000-0000-7000-8000-0000000001{i:02d}") for i in range(10)]
AHORA = datetime(2026, 11, 19, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("capacidad", "pct", "cupo"), [(150, 5, 7), (100, 5, 5), (300, 5, 15), (19, 5, 0), (40, 5, 2)]
)
def test_cupo_es_el_piso(capacidad: int, pct: int, cupo: int) -> None:
    assert dominio.cupo(capacidad, pct) == cupo


def test_el_cupo_suma_lo_usado_de_otras_operaciones() -> None:
    assert not dominio.excede_cupo(150, 5, usados=3, nuevos=4)  # 7 de 7
    assert dominio.excede_cupo(150, 5, usados=7, nuevos=1)  # la octava (CA-RF-GER-09-2)
    assert dominio.excede_cupo(150, 5, usados=0, nuevos=8)


def test_masiva_es_mas_que_el_umbral_en_toda_la_operacion() -> None:
    assert not dominio.es_masiva(20, 20)
    assert dominio.es_masiva(21, 20)


def test_normalizar_junta_por_funcion_y_ordena() -> None:
    items = dominio.normalizar_items(
        [dominio.Item(F2, (A[0],)), dominio.Item(F1, (A[1],)), dominio.Item(F2, (A[2],))]
    )
    assert items == [dominio.Item(F1, (A[1],)), dominio.Item(F2, (A[0], A[2]))]


@pytest.mark.parametrize(
    "items",
    [
        [],
        [dominio.Item(F1, ())],
        [dominio.Item(F1, (A[0], A[0]))],
        [dominio.Item(F1, (A[0],)), dominio.Item(F1, (A[0],))],
    ],
)
def test_normalizar_rechaza_vacios_y_repetidos(items: list[dominio.Item]) -> None:
    with pytest.raises(ErrorDeNegocio) as e:
        dominio.normalizar_items(items)
    assert e.value.codigo == "VALIDACION"


def test_tipo_de_entrada_adulto_salvo_silla_de_ruedas() -> None:
    assert dominio.tipo_de_entrada(["adulto", "nino", "discapacidad"]) == "adulto"
    assert dominio.tipo_de_entrada(["discapacidad"]) == "discapacidad"
    with pytest.raises(ErrorDeNegocio):
        dominio.tipo_de_entrada([])


@pytest.mark.parametrize(
    ("estado", "dentro_de", "admite"),
    [
        ("en_venta", 60, True),
        ("programada", 60, True),
        ("en_preventa", 60, True),
        ("en_venta", 0, False),  # ya empezo aunque el trabajo de estados no la movio
        ("en_curso", 60, False),
        ("cancelada", 60, False),
        ("finalizada", 60, False),
    ],
)
def test_admite_cortesias_solo_antes_de_empezar(estado: str, dentro_de: int, admite: bool) -> None:
    inicia = AHORA + timedelta(minutes=dentro_de)
    assert dominio.admite_cortesias(estado, inicia, AHORA) is admite
