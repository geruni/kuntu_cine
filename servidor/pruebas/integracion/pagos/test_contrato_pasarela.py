"""La bateria de contrato del puerto contra el adaptador de ``KC_PASARELA`` (CA-RNF-COM-02-1).

Hoy solo existe ``simulada``. ``PasarelaMercadoPago`` (T-059) debe pasar esta misma bateria
agregando aqui su ``Preparador``, sin tocar los casos.
"""

import os
from collections.abc import AsyncIterator

import pytest

from kuntur.pagos.adaptadores.simulada import PasarelaSimulada
from kuntur.pagos.puertos import PasarelaPagos
from pruebas.contrato.pasarela import CASOS, IDS, Caso, Preparador

from .conftest import SECRETA, SECRETO_WEBHOOK, PreparadorSimulado, Simulador


@pytest.fixture
async def adaptador(simulador: Simulador) -> AsyncIterator[tuple[PasarelaPagos, Preparador]]:
    nombre = os.environ.get("KC_PASARELA", "simulada")
    if nombre != "simulada":
        pytest.skip(f"sin adaptador para KC_PASARELA={nombre} (T-059)")
    simulador.reiniciar()
    pasarela = PasarelaSimulada(simulador.url, SECRETA, SECRETO_WEBHOOK)
    try:
        yield pasarela, PreparadorSimulado(simulador)
    finally:
        await pasarela.cerrar()


@pytest.mark.parametrize("caso", CASOS, ids=IDS)
async def test_contrato(caso: Caso, adaptador: tuple[PasarelaPagos, Preparador]) -> None:
    await caso(*adaptador)


async def test_otra_clave_secreta_no_cobra(simulador: Simulador) -> None:
    from kuntur.plataforma.errores import ErrorDeProveedor

    pasarela = PasarelaSimulada(simulador.url, "no-es-la-clave", SECRETO_WEBHOOK)
    try:
        with pytest.raises(ErrorDeProveedor) as exc:
            await pasarela.crear_cargo(
                clave_idempotencia="k",
                monto_centimos=100,
                medio="tarjeta",
                token=simulador.token_tarjeta("aprobado"),
                referencia="KC-X",
            )
        assert exc.value.reintentable is False
    finally:
        await pasarela.cerrar()
