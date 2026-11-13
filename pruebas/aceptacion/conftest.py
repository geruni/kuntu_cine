"""Accesorios comunes. Cada archivo empieza con `POST /api/prueba/reinicio`
(V01 §3, V03 §1 regla 5) mediante el accesorio `base` (o `vacio`)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from kc.apoyo import Apoyo
from kc.http import Usuario
from kc.simulador import Simulador


@pytest.fixture(scope="session")
def apoyo() -> Iterator[Apoyo]:
    a = Apoyo()
    yield a
    a.http.close()


@pytest.fixture(scope="module")
def base(apoyo: Apoyo) -> Apoyo:
    """Escenario `base` recien cargado, una vez por archivo."""
    apoyo.reinicio("base")
    return apoyo


@pytest.fixture
def base_fresco(apoyo: Apoyo) -> Apoyo:
    """Escenario `base` solo para esta prueba (las que mueven el reloj lejos)."""
    apoyo.reinicio("base")
    return apoyo


@pytest.fixture
def publico() -> Iterator[Usuario]:
    u = Usuario(etiqueta="publico")
    yield u
    u.cerrar()


@pytest.fixture
def sim(apoyo: Apoyo) -> Iterator[Simulador]:
    """Simulador (E08 §5). Al terminar la prueba desactiva las fallas del
    simulador y los puntos de falla de `api` y `worker` (V03 §2 `DELETE /fallas`),
    para que una prueba que falle a mitad no contamine a las siguientes."""
    s = Simulador()
    yield s
    try:
        s.sin_fallas()
    finally:
        apoyo.http.delete("/fallas")
        s.cerrar()
