"""Accesorios de las pruebas de caos (V01 §5). Copia mínima de `aceptacion/conftest.py`: este
directorio no está en `testpaths` y por eso **no** corre con `make probar-aceptacion`; se corre
a mano con `cd pruebas && uv run pytest caos` (detiene y reinicia contenedores)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from kc.apoyo import Apoyo
from kc.simulador import Simulador


@pytest.fixture(scope="session")
def apoyo() -> Iterator[Apoyo]:
    a = Apoyo()
    yield a
    a.http.close()


@pytest.fixture(scope="module")
def base(apoyo: Apoyo) -> Apoyo:
    apoyo.reinicio("base")
    return apoyo


@pytest.fixture
def sim(apoyo: Apoyo) -> Iterator[Simulador]:
    s = Simulador()
    yield s
    try:
        s.sin_fallas()
    finally:
        apoyo.http.delete("/fallas")
        s.cerrar()
