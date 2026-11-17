"""Lo comun a las pruebas unitarias."""

from collections.abc import Iterator

import pytest

from kuntur.antifraude import fachada as antifraude
from kuntur.cuentas import fachada as cuentas


@pytest.fixture(autouse=True)
def _sin_antifraude() -> Iterator[None]:
    """``crear_app`` configura antifraude y la vigilancia de cuentas para todo el proceso (E03
    §7.3). Una prueba que crea la app no debe dejarlos puestos para la siguiente, que usa una
    sesion falsa y no tiene Redis."""
    yield
    antifraude.configurar(None)
    cuentas.registrar_vigilancia(None)
