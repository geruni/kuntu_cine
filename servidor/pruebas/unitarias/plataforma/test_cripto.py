"""AES-256-GCM con AAD por columna e indice ciego (E10 §6)."""

import secrets

import pytest

from kuntur.plataforma.cripto import (
    VERSION_LLAVE,
    Cifrador,
    ErrorDescifrado,
    Firmador,
    IndiceCiego,
    huella,
    iguales,
    token_aleatorio,
)

LLAVE = secrets.token_bytes(32)


def test_ida_y_vuelta() -> None:
    c = Cifrador(LLAVE)
    valor = c.cifrar("12345678", "cliente.dni_cifrado")
    assert c.descifrar(valor, "cliente.dni_cifrado") == "12345678"


def test_formato_version_nonce_etiqueta() -> None:
    valor = Cifrador(LLAVE).cifrar("abc", "cliente.dni_cifrado")
    assert valor[0] == VERSION_LLAVE
    assert len(valor) == 1 + 12 + 3 + 16
    assert b"abc" not in valor


def test_aad_distinto_falla() -> None:
    c = Cifrador(LLAVE)
    valor = c.cifrar("987654321", "cliente.telefono_cifrado")
    with pytest.raises(ErrorDescifrado):
        c.descifrar(valor, "cliente.dni_cifrado")


def test_valor_alterado_falla() -> None:
    c = Cifrador(LLAVE)
    valor = bytearray(c.cifrar("12345678", "cliente.dni_cifrado"))
    valor[-1] ^= 0x01
    with pytest.raises(ErrorDescifrado):
        c.descifrar(bytes(valor), "cliente.dni_cifrado")


def test_otra_llave_falla() -> None:
    valor = Cifrador(LLAVE).cifrar("12345678", "cliente.dni_cifrado")
    with pytest.raises(ErrorDescifrado):
        Cifrador(secrets.token_bytes(32)).descifrar(valor, "cliente.dni_cifrado")


def test_version_desconocida_o_valor_corto_falla() -> None:
    c = Cifrador(LLAVE)
    valor = c.cifrar("x", "cliente.dni_cifrado")
    with pytest.raises(ErrorDescifrado):
        c.descifrar(b"\x02" + valor[1:], "cliente.dni_cifrado")
    with pytest.raises(ErrorDescifrado):
        c.descifrar(valor[:20], "cliente.dni_cifrado")


def test_nonce_nuevo_en_cada_cifrado() -> None:
    c = Cifrador(LLAVE)
    a = c.cifrar("12345678", "cliente.dni_cifrado")
    b = c.cifrar("12345678", "cliente.dni_cifrado")
    assert a != b
    assert a[1:13] != b[1:13]


def test_aad_con_forma_incorrecta_se_rechaza() -> None:
    with pytest.raises(ValueError, match="AAD"):
        Cifrador(LLAVE).cifrar("x", "dni")


def test_llave_de_largo_incorrecto_se_rechaza() -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        Cifrador(b"corta")


def test_indice_ciego_determinista_y_dependiente_de_la_llave() -> None:
    indice = IndiceCiego(LLAVE)
    assert indice.calcular("12345678") == indice.calcular("12345678")
    assert indice.calcular("12345678") != indice.calcular("12345679")
    assert IndiceCiego(secrets.token_bytes(32)).calcular("12345678") != indice.calcular("12345678")
    assert len(indice.calcular("12345678")) == 32


def test_firmador_y_comparacion() -> None:
    f = Firmador(LLAVE)
    firma = f.firmar(b"csrf")
    assert f.verificar(b"csrf", firma)
    assert not f.verificar(b"otro", firma)
    assert iguales("abc", b"abc")
    assert not iguales("abc", "abd")


def test_tokens_aleatorios_y_huella() -> None:
    a, b = token_aleatorio(), token_aleatorio()
    assert a != b
    assert len(a) >= 43  # 256 bits en base64url
    assert huella(a) != huella(b)
    assert len(huella(a)) == 32
