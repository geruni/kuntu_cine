"""``CorreoHttp`` (T-055, E11 §3): traduce a la API de Brevo sin llamar a la red real."""

import base64
import json

import httpx
import pytest

from kuntur.notificaciones.adaptadores.http import CorreoHttp
from kuntur.notificaciones.puertos import Adjunto
from kuntur.plataforma.errores import ErrorDeProveedor

TOKEN = "token-de-prueba"


def _correo(manejador: httpx.MockTransport) -> CorreoHttp:
    cliente = httpx.AsyncClient(transport=manejador)
    return CorreoHttp(TOKEN, "remitente@ejemplo.pe", cliente=cliente)


async def _enviar(correo: CorreoHttp, adjuntos: list[Adjunto] | None = None) -> None:
    await correo.enviar(
        destino="cliente@ejemplo.pe",
        asunto="Asunto",
        html="<p>hola</p>",
        texto="hola",
        adjuntos=adjuntos or [],
        clave_idempotencia="clave-1",
    )


async def test_envia_el_cuerpo_y_la_llave_en_la_cabecera() -> None:
    vistas: list[httpx.Request] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        vistas.append(peticion)
        return httpx.Response(201, json={"messageId": "x"})

    await _enviar(
        _correo(httpx.MockTransport(responder)), [Adjunto("a.pdf", "application/pdf", b"%PDF")]
    )
    (peticion,) = vistas
    assert peticion.headers["api-key"] == TOKEN
    cuerpo = json.loads(peticion.content)
    assert cuerpo["to"] == [{"email": "cliente@ejemplo.pe"}]
    assert cuerpo["sender"]["email"] == "remitente@ejemplo.pe"
    assert cuerpo["headers"] == {"X-Kuntur-Clave": "clave-1"}
    assert cuerpo["attachment"] == [
        {"name": "a.pdf", "content": base64.b64encode(b"%PDF").decode()}
    ]


@pytest.mark.parametrize(
    ("estado", "reintentable"),
    [(400, False), (401, False), (403, False), (429, True), (500, True), (503, True)],
)
async def test_traduce_los_errores_del_proveedor(estado: int, reintentable: bool) -> None:
    correo = _correo(
        httpx.MockTransport(
            lambda _: httpx.Response(estado, json={"message": "cliente@ejemplo.pe"})
        )
    )
    with pytest.raises(ErrorDeProveedor) as error:
        await _enviar(correo)
    assert error.value.reintentable is reintentable
    # El mensaje del proveedor puede traer el correo: no debe filtrarse.
    assert "ejemplo.pe" not in str(error.value)


async def test_red_caida_es_reintentable() -> None:
    def fallar(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("cliente@ejemplo.pe")

    with pytest.raises(ErrorDeProveedor) as error:
        await _enviar(_correo(httpx.MockTransport(fallar)))
    assert error.value.reintentable is True
    assert error.value.__cause__ is None
    assert "ejemplo.pe" not in str(error.value)


def test_sin_token_o_remitente_no_se_crea() -> None:
    with pytest.raises(ValueError, match="obligatorios"):
        CorreoHttp("", "remitente@ejemplo.pe")
