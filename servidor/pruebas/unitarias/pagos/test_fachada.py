"""El adaptador sale de ``KC_PASARELA`` (E02 §12) y nunca se cambia por otro en silencio."""

import pytest

from kuntur.pagos import fachada as pagos
from kuntur.pagos.adaptadores.simulada import PasarelaSimulada
from kuntur.plataforma.config import Config


def _config(**valores: object) -> Config:
    return Config(**valores)  # type: ignore[arg-type]


async def test_simulada_con_url() -> None:
    servicio = pagos.crear_servicio_pagos(
        _config(pasarela="simulada", pasarela_url="http://simulador:9000"),
        redis=None,
        reloj=None,  # type: ignore[arg-type]
    )
    assert servicio is not None
    assert isinstance(servicio.pasarela, PasarelaSimulada)
    assert servicio.nombre_pasarela == "simulada"
    assert servicio.cortacircuitos.nombre == "pasarela"
    await servicio.cerrar()


def test_sin_url_no_hay_pasarela() -> None:
    assert pagos.crear_servicio_pagos(_config(pasarela_url=""), redis=None, reloj=None) is None  # type: ignore[arg-type]


def test_mercadopago_sin_adaptador_es_error_de_configuracion() -> None:
    with pytest.raises(RuntimeError):
        pagos.crear_pasarela(_config(pasarela="mercadopago", pasarela_url="http://x"))
