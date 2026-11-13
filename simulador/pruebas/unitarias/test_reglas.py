"""Reglas puras del simulador: valores de prueba, firma, rechazos de comprobantes."""

import hashlib
import hmac
from datetime import UTC, datetime
from typing import Any

import pytest

from simulador.avisos import cabecera_firma, firmar
from simulador.comprobantes import Documento, motivo_rechazo
from simulador.fallas import Falla, alcance_de
from simulador.ids import ulid
from simulador.pasarela import (
    comportamiento_tarjeta,
    comportamiento_yape,
    vencimiento_valido,
)


@pytest.mark.parametrize(
    ("numero", "estado", "motivo", "reintentable", "efecto"),
    [
        ("4111111111111111", "aprobado", None, False, "normal"),
        ("4000000000000002", "rechazado", "fondos_insuficientes", True, "normal"),
        ("4000000000000069", "rechazado", "sospecha_fraude", False, "normal"),
        ("4000000000000119", "aprobado", None, False, "lenta"),
        ("4000000000000127", "aprobado", None, False, "error_500"),
        ("4000000000000135", "aprobado", None, False, "cortar"),
        ("4000000000000143", "pendiente", None, False, "pendiente"),
        ("5555555555554444", "aprobado", None, False, "normal"),
    ],
)
def test_valores_de_prueba_de_tarjeta(
    numero: str, estado: str, motivo: str | None, reintentable: bool, efecto: str
) -> None:
    c = comportamiento_tarjeta(numero)
    assert (c.estado, c.motivo, c.reintentable, c.efecto) == (estado, motivo, reintentable, efecto)


@pytest.mark.parametrize(
    ("codigo", "estado", "motivo", "reintentable"),
    [
        ("123456", "aprobado", None, False),
        ("000000", "rechazado", "codigo_invalido", True),
        ("999999", "rechazado", "cuenta_bloqueada", False),
        ("111111", "rechazado", "codigo_invalido", True),
    ],
)
def test_valores_de_prueba_de_yape(
    codigo: str, estado: str, motivo: str | None, reintentable: bool
) -> None:
    c = comportamiento_yape(codigo)
    assert (c.estado, c.motivo, c.reintentable) == (estado, motivo, reintentable)


def test_vencimiento_de_tarjeta() -> None:
    hoy = datetime(2026, 11, 12, tzinfo=UTC)
    assert vencimiento_valido("11/26", hoy)
    assert vencimiento_valido("12/30", hoy)
    assert not vencimiento_valido("10/26", hoy)
    assert not vencimiento_valido("13/30", hoy)
    assert not vencimiento_valido("1230", hoy)


def test_firma_es_hmac_sha256_de_t_punto_cuerpo() -> None:
    cuerpo = b'{"id":"evt_1"}'
    esperado = hmac.new(b"secreto", b"1795300382." + cuerpo, hashlib.sha256).hexdigest()
    assert firmar("secreto", 1795300382, cuerpo) == esperado
    assert cabecera_firma("secreto", 1795300382, cuerpo) == f"t=1795300382,v1={esperado}"


def test_ulid_ordena_por_tiempo() -> None:
    a, b = ulid(1_000), ulid(2_000)
    assert len(a) == 26
    assert a < b


def test_alcance_y_vigencia_de_fallas() -> None:
    assert alcance_de("/pasarela/v1/cargos") == "pasarela"
    assert alcance_de("/comprobantes/v1/documentos") == "comprobantes"
    assert alcance_de("/control/fallas") is None
    assert Falla("caida").vigente(10**10)
    assert Falla("caida", hasta=100.0).vigente(99.0)
    assert not Falla("caida", hasta=100.0).vigente(100.0)


def _doc(**cambios: Any) -> Documento:
    datos: dict[str, Any] = {
        "tipo": "boleta",
        "serie": "B001",
        "numero": 1,
        "fecha_emision": "2026-11-19",
        "moneda": "PEN",
        "receptor": {"doc_tipo": None, "doc_numero": None, "nombre": None},
        "total_centimos": 3750,
        "base_imponible_centimos": 3178,
        "igv_centimos": 572,
        "es_gratuita": False,
        "lineas": [{"descripcion": "Entrada adulto", "cantidad": 1, "precio_centimos": 3750}],
        "documento_afectado": None,
    }
    datos.update(cambios)
    return Documento.model_validate(datos)


def test_comprobante_valido_se_acepta() -> None:
    assert motivo_rechazo(_doc(), afectado_aceptado=False) is None


def test_total_que_no_cuadra() -> None:
    assert motivo_rechazo(_doc(igv_centimos=571), False) == "total_no_cuadra"


def test_factura_exige_ruc_de_11_digitos() -> None:
    sin_ruc = _doc(tipo="factura", serie="F001")
    con_ruc_corto = _doc(tipo="factura", serie="F001", receptor={"doc_numero": "2012345678"})
    con_ruc = _doc(tipo="factura", serie="F001", receptor={"doc_numero": "20123456789"})
    assert motivo_rechazo(sin_ruc, False) == "ruc_invalido"
    assert motivo_rechazo(con_ruc_corto, False) == "ruc_invalido"
    assert motivo_rechazo(con_ruc, False) is None


def test_boleta_mayor_a_700_soles_exige_documento() -> None:
    limite = _doc(total_centimos=70000, base_imponible_centimos=59322, igv_centimos=10678)
    encima = _doc(total_centimos=70001, base_imponible_centimos=59323, igv_centimos=10678)
    con_dni = _doc(
        total_centimos=70001,
        base_imponible_centimos=59323,
        igv_centimos=10678,
        receptor={"doc_tipo": "DNI", "doc_numero": "12345678"},
    )
    assert motivo_rechazo(limite, False) is None
    assert motivo_rechazo(encima, False) == "documento_requerido"
    assert motivo_rechazo(con_dni, False) is None


def test_nota_de_credito_exige_documento_afectado_existente() -> None:
    sin_afectado = _doc(tipo="nota_credito", serie="BC01")
    con_afectado = _doc(
        tipo="nota_credito", serie="BC01", documento_afectado={"serie": "B001", "numero": 1}
    )
    assert motivo_rechazo(sin_afectado, True) == "documento_afectado_invalido"
    assert motivo_rechazo(con_afectado, False) == "documento_afectado_invalido"
    assert motivo_rechazo(con_afectado, True) is None


def test_cortesia_gratuita_en_cero_se_acepta() -> None:
    gratuita = _doc(total_centimos=0, base_imponible_centimos=0, igv_centimos=0, es_gratuita=True)
    assert motivo_rechazo(gratuita, False) is None
