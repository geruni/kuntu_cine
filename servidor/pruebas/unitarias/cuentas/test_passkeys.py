"""Partes puras de las llaves de acceso (T-015)."""

import base64
import json
from typing import Any

import pytest
from pydantic import ValidationError

from kuntur.cuentas.esquemas import PedidoAccesoPasskey, PedidoRegistroPasskey
from kuntur.cuentas.passkeys import (
    PREFIJO_DESAFIO,
    a_base64url,
    clave_desafio,
    de_base64url,
    desafio_de,
    rp_de,
)


def _datos_cliente(**campos: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(campos).encode()).rstrip(b"=").decode()


def test_rp_id_es_el_dominio_de_kc_url_publica() -> None:
    assert rp_de("https://localhost:8443") == ("localhost", "https://localhost:8443")
    assert rp_de("https://cines.kuntur.pe/") == ("cines.kuntur.pe", "https://cines.kuntur.pe")
    with pytest.raises(ValueError):
        rp_de("localhost")


def test_base64url_ida_y_vuelta_sin_relleno() -> None:
    for datos in (b"", b"a", b"ab", b"abc", bytes(range(40))):
        texto = a_base64url(datos)
        assert "=" not in texto and "+" not in texto and "/" not in texto
        assert de_base64url(texto) == datos


def test_clave_de_redis_del_desafio() -> None:
    assert PREFIJO_DESAFIO == "kc:webauthn:desafio:"
    assert clave_desafio("abc_-") == "kc:webauthn:desafio:abc_-"


def test_desafio_se_lee_de_client_data_json() -> None:
    respuesta = {
        "response": {"clientDataJSON": _datos_cliente(type="webauthn.get", challenge="xyz")}
    }
    assert desafio_de(respuesta) == "xyz"
    malas: list[dict[str, Any]] = [
        {},
        {"response": {}},
        {"response": {"clientDataJSON": "%%%"}},
        {"response": {"clientDataJSON": _datos_cliente(type="webauthn.get")}},
        {"response": {"clientDataJSON": _datos_cliente(challenge=5)}},
        {"response": {"clientDataJSON": a_base64url(b"[1, 2]")}},
    ]
    for mala in malas:
        assert desafio_de(mala) is None


def _respuesta() -> dict[str, object]:
    return {
        "id": "abc",
        "rawId": "abc",
        "type": "public-key",
        "response": {
            "clientDataJSON": "x",
            "authenticatorData": "y",
            "signature": "z",
            "userHandle": None,
        },
        "clientExtensionResults": {},
    }


def test_esquema_usa_los_nombres_de_webauthn_y_rechaza_campos_extra() -> None:
    acceso = PedidoAccesoPasskey.model_validate(_respuesta())
    assert acceso.credencial()["rawId"] == "abc"
    assert "nombre" not in acceso.credencial()
    registro = PedidoRegistroPasskey.model_validate({**_respuesta(), "nombre": "Mi celular"})
    assert registro.nombre == "Mi celular" and "nombre" not in registro.credencial()
    with pytest.raises(ValidationError):
        PedidoAccesoPasskey.model_validate({**_respuesta(), "otro": 1})
    with pytest.raises(ValidationError):
        PedidoAccesoPasskey.model_validate({**_respuesta(), "type": "password"})
    with pytest.raises(ValidationError):
        PedidoRegistroPasskey.model_validate(_respuesta())  # falta el nombre
