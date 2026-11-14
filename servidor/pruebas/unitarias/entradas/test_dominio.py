"""Token del QR (E09 §9): formato exacto y verificacion. Un token alterado o firmado con otra
llave no verifica (hecho de T-022)."""

import base64
import json
from uuid import UUID

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hypothesis import given, settings
from hypothesis import strategies as st

from kuntur.entradas import dominio
from kuntur.entradas.dominio import CargaQR, TokenInvalido

CARGA = CargaQR(
    e=UUID("0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071"),
    f=UUID("0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6099"),
    s="LOL",
    l=3,
    a="F-12",
    t="AM",
    d=3,
    i=1795300200,
    m=1795290000,
)


def _par() -> tuple[Ed25519PrivateKey, bytes]:
    privada = Ed25519PrivateKey.generate()
    publica = privada.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return privada, publica


def _b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def test_formato_exacto_de_e09_9_1() -> None:
    privada, publica = _par()
    token = dominio.firmar(CARGA, "k1", privada.sign)
    prefijo, kid, carga, firma = token.split(".")
    assert (prefijo, kid) == ("KC1", "k1")
    assert "=" not in carga and "=" not in firma
    crudo = _b64(carga)
    # JSON compacto, sin espacios, claves en el orden de la tabla.
    assert crudo == (
        b'{"e":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071","f":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6099",'
        b'"s":"LOL","l":3,"a":"F-12","t":"AM","d":3,"i":1795300200,"m":1795290000}'
    )
    assert list(json.loads(crudo)) == ["e", "f", "s", "l", "a", "t", "d", "i", "m"]
    assert len(_b64(firma)) == 64
    # La firma es sobre los bytes ASCII de "KC1.<kid>.<carga>".
    privada.public_key().verify(_b64(firma), f"KC1.k1.{carga}".encode("ascii"))
    assert dominio.verificar(token, {"k1": publica}) == CARGA
    assert 250 <= len(token) <= 320  # ≈ 300 caracteres (QR version 12 o 13)


def test_es_determinista() -> None:
    privada, _ = _par()
    assert dominio.firmar(CARGA, "k1", privada.sign) == dominio.firmar(CARGA, "k1", privada.sign)


def _alterar(token: str, parte: int, nuevo: str) -> str:
    partes = token.split(".")
    partes[parte] = nuevo
    return ".".join(partes)


def test_token_alterado_no_verifica() -> None:
    privada, publica = _par()
    token = dominio.firmar(CARGA, "k1", privada.sign)
    _, _, carga, firma = token.split(".")
    otra_carga = dominio.b64url(_b64(carga).replace(b'"a":"F-12"', b'"a":"F-13"'))
    otra_firma = dominio.b64url(bytes([_b64(firma)[0] ^ 1]) + _b64(firma)[1:])
    for alterado in (
        _alterar(token, 2, otra_carga),
        _alterar(token, 3, otra_firma),
        _alterar(token, 3, firma[:-2]),
        _alterar(token, 3, "no+es+base64url"),
    ):
        with pytest.raises(TokenInvalido) as exc:
            dominio.verificar(alterado, {"k1": publica})
        assert exc.value.motivo == "FIRMA_INVALIDA"


def test_firmado_con_otra_llave_no_verifica() -> None:
    privada, _ = _par()
    _, otra_publica = _par()
    token = dominio.firmar(CARGA, "k1", privada.sign)
    with pytest.raises(TokenInvalido) as exc:
        dominio.verificar(token, {"k1": otra_publica})
    assert exc.value.motivo == "FIRMA_INVALIDA"
    # Cambiar el kid para apuntar a otra llave tampoco sirve: el kid esta firmado.
    with pytest.raises(TokenInvalido):
        dominio.verificar(_alterar(token, 1, "k2"), {"k1": otra_publica, "k2": otra_publica})


def test_ultimo_caracter_no_canonico_no_verifica() -> None:
    """64 bytes son 86 caracteres: el ultimo lleva 4 bits sobrantes. Cambiarlos no debe valer."""
    privada, publica = _par()
    token = dominio.firmar(CARGA, "k1", privada.sign)
    alfabeto = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    ultimo = alfabeto.index(token[-1])
    vecino = alfabeto[ultimo ^ 1]  # mismo valor en los 2 bits que cuentan
    with pytest.raises(TokenInvalido):
        dominio.verificar(token[:-1] + vecino, {"k1": publica})


def test_kid_desconocido_es_firma_invalida() -> None:
    privada, publica = _par()
    token = dominio.firmar(CARGA, "k9", privada.sign)
    with pytest.raises(TokenInvalido) as exc:
        dominio.verificar(token, {"k1": publica})
    assert exc.value.motivo == "FIRMA_INVALIDA"


@pytest.mark.parametrize("token", ["", "KC1.k1.abc", "KC2.k1.a.b", "KC1.k1.a.b.c", "hola"])
def test_sin_las_cuatro_partes_es_qr_ilegible(token: str) -> None:
    with pytest.raises(TokenInvalido) as exc:
        dominio.verificar(token, {})
    assert exc.value.motivo == "QR_ILEGIBLE"


@pytest.mark.parametrize(
    "carga",
    [
        b"no es json",
        b'{"e":"x"}',
        b'{"f":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6099","e":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071",'
        b'"s":"LOL","l":3,"a":"F-12","t":"AM","d":3,"i":1,"m":1}',  # otro orden
        b'{"e":"no-uuid","f":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6099","s":"LOL","l":3,"a":"F",'
        b'"t":"AM","d":3,"i":1,"m":1}',
        b'{"e":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071","f":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6099",'
        b'"s":"LOL","l":"3","a":"F-12","t":"AM","d":3,"i":1,"m":1}',  # l como texto
        b'{"e":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071","f":"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6099",'
        b'"s":"LOL","l":3,"a":"F-12","t":"AM","d":true,"i":1,"m":1}',  # booleano
        "ñ".encode(),
    ],
)
def test_carga_firmada_pero_invalida_es_qr_ilegible(carga: bytes) -> None:
    privada, publica = _par()
    mensaje = f"KC1.k1.{dominio.b64url(carga)}"
    token = f"{mensaje}.{dominio.b64url(privada.sign(mensaje.encode()))}"
    with pytest.raises(TokenInvalido) as exc:
        dominio.verificar(token, {"k1": publica})
    assert exc.value.motivo == "QR_ILEGIBLE"


def test_banderas() -> None:
    assert dominio.banderas(requiere_documento=False, clasificacion="APT") == 0
    assert dominio.banderas(requiere_documento=True, clasificacion="M14") == 1
    assert dominio.banderas(requiere_documento=False, clasificacion="M18") == 2
    assert dominio.banderas(requiere_documento=True, clasificacion="M18") == 3


def test_validaciones_al_firmar() -> None:
    privada, _ = _par()
    with pytest.raises(ValueError):
        dominio.firmar(CARGA, "k.1", privada.sign)
    with pytest.raises(ValueError):
        dominio.firmar(CARGA, "k1", lambda _: b"corta")
    from datetime import datetime

    with pytest.raises(ValueError):
        dominio.segundos_unix(datetime(2026, 1, 1))  # noqa: DTZ001


_LLAVE = Ed25519PrivateKey.generate()
_PUBLICA = _LLAVE.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw
)
_ETIQUETAS = st.from_regex(r"^[A-Z]{1,2}-[0-9]{1,2}$", fullmatch=True)
_CARGAS = st.builds(
    CargaQR,
    e=st.uuids(),
    f=st.uuids(),
    s=st.from_regex(r"^[A-Z]{3}$", fullmatch=True),
    l=st.integers(1, 30),
    a=_ETIQUETAS,
    t=st.sampled_from(["AD", "NI", "AM", "DI", "CO"]),
    d=st.integers(0, 3),
    i=st.integers(0, 2**34),
    m=st.integers(0, 2**34),
)


@settings(max_examples=400)
@given(carga=_CARGAS, posicion=st.integers(0, 10_000), letra=st.sampled_from("AQw_-09"))
def test_propiedad_ida_y_vuelta_y_un_caracter_cambiado_no_verifica(
    carga: CargaQR, posicion: int, letra: str
) -> None:
    token = dominio.firmar(carga, "k1", _LLAVE.sign)
    assert dominio.verificar(token, {"k1": _PUBLICA}) == carga
    i = posicion % len(token)
    if token[i] == "." or token[i] == letra:
        return
    alterado = token[:i] + letra + token[i + 1 :]
    with pytest.raises(TokenInvalido):
        dominio.verificar(alterado, {"k1": _PUBLICA})
