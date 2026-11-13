"""El reinicio de pruebas tambien reinicia el simulador (V03 §2, E08 §5.4)."""

from typing import Any

import httpx
import pytest

from kuntur.plataforma.config import Config
from kuntur.soporte_pruebas import servicio


def _config(**cambios: Any) -> Config:
    return Config().model_copy(update=cambios)  # type: ignore[call-arg]


@pytest.fixture
def peticiones(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    recibidas: list[httpx.Request] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        recibidas.append(peticion)
        return httpx.Response(200, json={"ok": True})

    original = httpx.AsyncClient

    def cliente(**kwargs: Any) -> httpx.AsyncClient:
        return original(transport=httpx.MockTransport(responder), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", cliente)
    return recibidas


def test_el_gancho_esta_registrado() -> None:
    assert servicio.reiniciar_simulador in servicio.AL_REINICIAR


async def test_llama_al_control_del_simulador(peticiones: list[httpx.Request]) -> None:
    await servicio.reiniciar_simulador(_config(pasarela_url="http://simulador:9000/pasarela/v1"))
    assert [(p.method, str(p.url)) for p in peticiones] == [
        ("POST", "http://simulador:9000/control/reinicio")
    ]


async def test_sin_pasarela_simulada_no_hace_nada(peticiones: list[httpx.Request]) -> None:
    await servicio.reiniciar_simulador(_config(pasarela_url=""))
    await servicio.reiniciar_simulador(
        _config(pasarela="mercadopago", pasarela_url="https://api.mercadopago.com/v1")
    )
    assert peticiones == []


async def test_url_sin_el_sufijo_esperado_falla() -> None:
    with pytest.raises(RuntimeError):
        await servicio.reiniciar_simulador(_config(pasarela_url="http://simulador:9000"))
