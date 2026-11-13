"""Reglas puras de cuentas (E10 §2.1, §2.3)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from kuntur.cuentas import dominio
from kuntur.cuentas.dominio import CodigoGuardado
from kuntur.notificaciones import plantillas
from kuntur.plataforma.cripto import Firmador

FIRMADOR = Firmador(bytes(range(32)))
OTRO = Firmador(bytes(range(1, 33)))
AHORA = datetime(2026, 11, 12, 15, 0, tzinfo=UTC)


def test_codigo_de_seis_digitos_aleatorio() -> None:
    codigos = {dominio.generar_codigo() for _ in range(200)}
    assert all(len(c) == 6 and c.isdigit() for c in codigos)
    assert len(codigos) > 150


def test_hash_de_codigo_ata_correo_y_codigo() -> None:
    h = dominio.hash_codigo(FIRMADOR, "a@b.pe", "123456")
    assert h == dominio.hash_codigo(FIRMADOR, "a@b.pe", "123456")
    assert h != dominio.hash_codigo(FIRMADOR, "a@b.pe", "123457")
    assert h != dominio.hash_codigo(FIRMADOR, "c@b.pe", "123456")
    assert h != dominio.hash_codigo(OTRO, "a@b.pe", "123456")
    assert b"123456" not in h


@pytest.mark.parametrize(
    ("usado", "vence", "intentos", "vale"),
    [
        (None, AHORA + timedelta(seconds=1), 0, True),
        (None, AHORA + timedelta(seconds=1), 4, True),
        (None, AHORA + timedelta(seconds=1), 5, False),
        (None, AHORA, 0, False),
        (AHORA, AHORA + timedelta(minutes=5), 0, False),
    ],
)
def test_codigo_vigente(usado: datetime | None, vence: datetime, intentos: int, vale: bool) -> None:
    guardado = CodigoGuardado(b"", vence, intentos, usado)
    assert dominio.codigo_vigente(guardado, AHORA) is vale


def test_token_de_registro_ida_y_vuelta() -> None:
    token = dominio.firmar_token_registro(FIRMADOR, "a@b.pe", AHORA)
    assert dominio.leer_token_registro(FIRMADOR, token, AHORA) == "a@b.pe"
    assert dominio.leer_token_registro(FIRMADOR, token, AHORA + timedelta(minutes=14)) == "a@b.pe"


def test_token_de_registro_vence_a_los_15_min() -> None:
    token = dominio.firmar_token_registro(FIRMADOR, "a@b.pe", AHORA)
    assert dominio.leer_token_registro(FIRMADOR, token, AHORA + timedelta(minutes=15)) is None


@pytest.mark.parametrize("cambio", ["firma", "carga", "llave", "basura", "vacio"])
def test_token_de_registro_alterado_no_sirve(cambio: str) -> None:
    token = dominio.firmar_token_registro(FIRMADOR, "a@b.pe", AHORA)
    carga, firma = token.split(".")
    firmador = FIRMADOR
    if cambio == "firma":
        token = f"{carga}.{firma[:-2]}AA"
    elif cambio == "carga":
        otro = dominio.firmar_token_registro(FIRMADOR, "x@b.pe", AHORA).split(".")[0]
        token = f"{otro}.{firma}"
    elif cambio == "llave":
        firmador = OTRO
    elif cambio == "basura":
        token = "%%%.###"
    else:
        token = ""
    assert dominio.leer_token_registro(firmador, token, AHORA) is None


def test_csrf_depende_de_la_sesion() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    csrf = dominio.csrf_de(FIRMADOR, a)
    assert dominio.csrf_valido(FIRMADOR, a, csrf)
    assert not dominio.csrf_valido(FIRMADOR, b, csrf)
    assert not dominio.csrf_valido(FIRMADOR, a, None)
    assert not dominio.csrf_valido(OTRO, a, csrf)


def test_vigencia_y_renovacion_de_sesiones() -> None:
    assert dominio.vence_sesion("cliente", AHORA) == AHORA + timedelta(days=30)
    assert dominio.vence_sesion("personal", AHORA) == AHORA + timedelta(hours=12)
    assert not dominio.debe_renovar("cliente", AHORA - timedelta(minutes=59), AHORA)
    assert dominio.debe_renovar("cliente", AHORA - timedelta(hours=1), AHORA)
    assert not dominio.debe_renovar("personal", AHORA - timedelta(hours=5), AHORA)


@pytest.mark.parametrize(
    ("agente", "esperado"),
    [
        (
            "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36",
            "Chrome en Android",
        ),
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit Version/18.0 "
            "Mobile/15E148 Safari/604.1",
            "Safari en iPhone",
        ),
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 "
            "Safari/537.36 Edg/131.0",
            "Edge en Windows",
        ),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
            "Firefox en Linux",
        ),
        (None, "Navegador desconocido en sistema desconocido"),
    ],
)
def test_dispositivo_desde_el_user_agent(agente: str | None, esperado: str) -> None:
    assert dominio.dispositivo_de(agente) == esperado


def test_correo_y_telefono() -> None:
    assert dominio.normalizar_correo("  Ana@Correo.PE ") == "ana@correo.pe"
    assert dominio.normalizar_correo("sin-arroba") is None
    assert dominio.normalizar_correo("a@b") is None
    assert dominio.telefono_valido("987654321")
    assert not dominio.telefono_valido("187654321")
    assert not dominio.telefono_valido("98765432")


def test_plantilla_de_codigo_escapa_y_trae_el_codigo() -> None:
    correo = plantillas.armar("codigo_acceso", codigo="<123456>", minutos="10")
    assert "&lt;123456&gt;" in correo.html
    assert "<123456>" in correo.texto
    assert "10 minutos" in correo.texto
    assert correo.asunto == "Tu código de acceso a Kuntur Cines"
