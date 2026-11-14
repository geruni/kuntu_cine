"""La pasarela falsa de las unitarias cumple la bateria de contrato del puerto."""

import pytest

from pruebas.contrato.falsa import PasarelaFalsa, PreparadorFalso
from pruebas.contrato.pasarela import CASOS, IDS, Caso


@pytest.mark.parametrize("caso", CASOS, ids=IDS)
async def test_contrato(caso: Caso) -> None:
    pasarela = PasarelaFalsa()
    await caso(pasarela, PreparadorFalso(pasarela))
