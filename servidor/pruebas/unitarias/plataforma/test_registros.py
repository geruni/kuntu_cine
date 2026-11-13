"""Filtro de datos personales de los registros (E10 §7.3)."""

import io
import json
import logging
import uuid
from collections.abc import Iterator

import pytest
import structlog

from kuntur.plataforma import registros
from kuntur.plataforma.registros import RETIRADO, filtrar_campos, limpiar_texto


def test_campo_no_permitido_se_descarta() -> None:
    salida = filtrar_campos("compra_creada", {"compra_id": "x", "monto": 1850, "notas": "hola"})
    assert salida == {"compra_id": "x"}


def test_campos_prohibidos_nunca_salen_aunque_se_permitan() -> None:
    salida = filtrar_campos("evento", {"correo": "a@b.pe", "dni": "12345678", "cookie": "kc=1"})
    assert salida == {}
    with pytest.raises(ValueError, match="nunca"):
        registros.permitir("evento", ["correo"])


def test_campo_permitido_por_evento() -> None:
    registros.permitir("lote_despachado", ["cantidad"])
    assert filtrar_campos("lote_despachado", {"cantidad": 100}) == {"cantidad": 100}
    assert filtrar_campos("otro_evento", {"cantidad": 100}) == {}


@pytest.mark.parametrize(
    "texto",
    [
        "fallo para ana.perez+cine@correo.com.pe",
        "documento 12345678 invalido",
        "telefono 987654321",
        "tarjeta 4111111111111111",
        "token kc_sesion=Zx9fQ2hT4mLp8sV1bN6cR3yW7aE0uJ5iO2kD9gH4fA1sQ8w",
    ],
)
def test_red_de_seguridad_retira_datos(texto: str) -> None:
    limpio = limpiar_texto(texto)
    assert RETIRADO in limpio
    for pieza in ("ana.perez", "12345678", "987654321", "4111111111111111", "Zx9fQ2hT4mLp"):
        assert pieza not in limpio


@pytest.mark.parametrize(
    "texto",
    [
        "/api/v1/funciones/{funcion_id}",
        "asiento F-12",
        "1234567",  # 7 digitos: no es documento ni telefono
        "/usr/local/lib/python3/site-packages/starlette/middleware/errors",
    ],
)
def test_red_de_seguridad_no_toca_lo_inofensivo(texto: str) -> None:
    assert limpiar_texto(texto) == texto


def test_identificadores_se_conservan() -> None:
    con_digitos = "12345678-1234-4234-8234-123456789012"
    assert limpiar_texto(con_digitos) == con_digitos
    assert limpiar_texto(str(uuid.uuid4())).count("-") == 4
    traza = "0123456789" + "a" * 22  # 32 hex con 10 digitos seguidos
    assert limpiar_texto(traza) == traza


def test_valores_anidados_y_numeros_largos() -> None:
    salida = filtrar_campos(
        "x", {"entrada_ids": ["a@b.pe", "ok"], "cuenta_id": 12345678, "duracion_ms": 12.5}
    )
    assert salida == {"entrada_ids": [RETIRADO, "ok"], "cuenta_id": RETIRADO, "duracion_ms": 12.5}


@pytest.fixture
def salida_registros() -> Iterator[io.StringIO]:
    registros.configurar(proceso="api", entorno="prueba")
    buffer = io.StringIO()
    manejador = logging.getLogger().handlers[0]
    assert isinstance(manejador, logging.StreamHandler)
    anterior = manejador.setStream(buffer)
    yield buffer
    manejador.setStream(anterior)
    structlog.reset_defaults()


def test_de_punta_a_punta_con_structlog(salida_registros: io.StringIO) -> None:
    structlog.get_logger("prueba").info(
        "acceso_fallido", cuenta_id="c-1", correo="ana@x.pe", codigo="CODIGO_INVALIDO"
    )
    # Tambien lo que llega por logging estandar (uvicorn, sqlalchemy) pasa por el filtro.
    logging.getLogger("tercero").warning("conexion de ana@x.pe con dni 12345678")
    lineas = [json.loads(linea) for linea in salida_registros.getvalue().splitlines()]
    assert len(lineas) == 2
    primero, segundo = lineas
    assert primero["event"] == "acceso_fallido"
    assert primero["cuenta_id"] == "c-1"
    assert primero["codigo"] == "CODIGO_INVALIDO"
    assert primero["proceso"] == "api"
    assert "correo" not in primero
    assert "ana@x.pe" not in salida_registros.getvalue()
    assert "12345678" not in salida_registros.getvalue()
    assert RETIRADO in segundo["event"]


def test_excepcion_registrada_tambien_se_limpia(salida_registros: io.StringIO) -> None:
    try:
        raise ValueError("documento 12345678 de ana@x.pe")
    except ValueError:
        structlog.get_logger("prueba").exception("error_inesperado")
    texto = salida_registros.getvalue()
    assert "ValueError" in texto
    assert "12345678" not in texto
    assert "ana@x.pe" not in texto
