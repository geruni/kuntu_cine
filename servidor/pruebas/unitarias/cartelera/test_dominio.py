"""Precio provisional (V03 §3.4) y aviso de menores (RN-18)."""

import pytest

from kuntur.cartelera import dominio


@pytest.mark.parametrize(
    ("zona", "formato", "sala", "centimos"),
    [
        ("lima", "2D", "regular", 1800),
        ("lima", "3D", "3d", 2200),
        ("lima", "2D", "prime", 3500),
        ("provincia", "2D", "regular", 1500),
        ("provincia", "3D", "3d", 1900),
        ("provincia", "2D", "prime", None),
    ],
)
def test_precio_base_de_la_version_1(
    zona: str, formato: str, sala: str, centimos: int | None
) -> None:
    assert dominio.precio_base(zona, formato, sala) == centimos


def test_aviso_de_menores_solo_en_apt() -> None:
    assert dominio.aviso_menores("APT")
    assert dominio.aviso_menores("M14") is None
    assert dominio.aviso_menores("M18") is None
