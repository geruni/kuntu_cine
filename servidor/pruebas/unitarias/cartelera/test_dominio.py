"""Clase de precio de una sala y aviso de menores (RN-18)."""

from kuntur.cartelera import dominio


def test_clase_de_sala() -> None:
    assert dominio.clase_de_sala("prime") == "prime"
    assert dominio.clase_de_sala("regular") == "regular"
    assert dominio.clase_de_sala("3d") == "regular"


def test_aviso_de_menores_solo_en_apt() -> None:
    assert dominio.aviso_menores("APT")
    assert dominio.aviso_menores("M14") is None
    assert dominio.aviso_menores("M18") is None
