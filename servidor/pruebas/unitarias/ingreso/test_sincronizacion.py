"""Sincronizacion de lo aceptado sin conexion (E09 §10.3, RN-39, S-31). Sin base de datos."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kuntur.ingreso import dominio

ESTADOS = ["vigente", "usada", "anulada", "en_reventa", "vencida", None]
TIPOS = ["ingreso", "salida", "reingreso"]


@pytest.mark.parametrize(
    ("estado", "conflicto", "cambio"),
    [
        ("vigente", "ninguno", "usada"),
        ("usada", "duplicada", None),
        ("anulada", "entrada_no_vigente", None),
        ("en_reventa", "entrada_no_vigente", None),
        ("vencida", "entrada_no_vigente", None),
        (None, "entrada_no_vigente", None),
    ],
)
@pytest.mark.parametrize("fuera", [False, True])
def test_ingreso_por_estado(
    estado: str | None, conflicto: str, cambio: str | None, fuera: bool
) -> None:
    d = dominio.decidir_sincronizada("ingreso", estado, fuera)
    assert (d.conflicto, d.cambio, d.aforo) == (conflicto, cambio, (1, 0, 0))


@pytest.mark.parametrize(
    ("tipo", "fuera", "cambio"),
    [
        ("salida", False, "salida"),
        ("salida", True, None),  # ya estaba fuera: no cambia, pero la salida cuenta
        ("reingreso", True, "reingreso"),
        ("reingreso", False, None),
    ],
)
def test_salida_y_reingreso_de_una_usada(tipo: str, fuera: bool, cambio: str | None) -> None:
    d = dominio.decidir_sincronizada(tipo, "usada", fuera)  # type: ignore[arg-type]
    assert (d.conflicto, d.cambio) == ("ninguno", cambio)
    assert d.aforo == dominio.AFORO_POR_TIPO[tipo]  # type: ignore[index]


@pytest.mark.parametrize("estado", ["anulada", "en_reventa", "vencida", None])
@pytest.mark.parametrize("tipo", ["salida", "reingreso"])
def test_salida_y_reingreso_de_una_no_vigente_marcan_conflicto(
    tipo: str, estado: str | None
) -> None:
    d = dominio.decidir_sincronizada(tipo, estado, True)  # type: ignore[arg-type]
    assert (d.conflicto, d.cambio) == ("entrada_no_vigente", None)


@given(st.sampled_from(TIPOS), st.sampled_from(ESTADOS), st.booleans())
def test_nunca_se_rechaza_y_el_aforo_se_mueve_siempre(
    tipo: str, estado: str | None, fuera: bool
) -> None:
    """RN-39 y S-31: toda aceptada mueve exactamente un contador, con o sin conflicto."""
    d = dominio.decidir_sincronizada(tipo, estado, fuera)  # type: ignore[arg-type]
    assert sum(d.aforo) == 1 and d.aforo == dominio.AFORO_POR_TIPO[tipo]  # type: ignore[index]
    # Solo una vigente se vuelve usada; solo una usada cambia ``fuera``.
    if d.cambio == "usada":
        assert estado == "vigente"
    elif d.cambio is not None:
        assert estado == "usada"
