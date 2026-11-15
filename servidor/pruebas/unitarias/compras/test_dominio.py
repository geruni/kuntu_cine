"""Reglas puras de la compra: RUC, DNI, comprobante, items y decisiones del pago (E07 §6.2–6.3,
E09 §5.1–5.2, S-10, RN-22, RN-25)."""

import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest

from kuntur.compras import dominio
from kuntur.plataforma.errores import ErrorDeNegocio

AHORA = datetime(2026, 11, 19, 15, tzinfo=UTC)


def _ruc(base10: str) -> str:
    suma = sum(int(d) * p for d, p in zip(base10, dominio.PESOS_RUC, strict=True))
    r = 11 - suma % 11
    return base10 + str({10: 0, 11: 1}.get(r, r))


def _codigo(f: Any) -> str:
    with pytest.raises(ErrorDeNegocio) as e:
        f()
    return e.value.codigo


def test_codigo_de_compra() -> None:
    codigos = {dominio.nuevo_codigo() for _ in range(200)}
    assert len(codigos) == 200
    assert all(re.fullmatch(r"KC-[0-9A-HJKMNP-TV-Z]{8}", c) for c in codigos)


@pytest.mark.parametrize("base", ["2012345678", "1046789012", "2055555555", "2000000000"])
def test_ruc_con_digito_verificador(base: str) -> None:
    bueno = _ruc(base)
    assert dominio.ruc_valido(bueno)
    malo = bueno[:-1] + str((int(bueno[-1]) + 1) % 10)
    assert not dominio.ruc_valido(malo)


ANCHOS = "２０１２３４５６７８９"  # digitos de ancho completo: isdigit() pero no ASCII


@pytest.mark.parametrize("ruc", ["2012345678", "201234567890", "2012345678a", ANCHOS, ""])
def test_ruc_mal_formado(ruc: str) -> None:
    assert not dominio.ruc_valido(ruc)


def test_dni() -> None:
    assert dominio.dni_valido("12345678")
    assert not dominio.dni_valido("1234567")
    assert not dominio.dni_valido("1234567a")


def test_comprobante() -> None:
    assert dominio.comprobante("boleta", None, None, None).documento is None
    con_dni = dominio.comprobante("boleta", "12345678", None, None)
    assert (con_dni.doc_tipo, con_dni.documento) == ("dni", "12345678")
    f = dominio.comprobante("factura", None, _ruc("2012345678"), "  Empresa SAC ")
    assert (f.doc_tipo, f.razon_social) == ("ruc", "Empresa SAC")
    casos = [
        ("boleta", None, "20123456789", None),
        ("boleta", "123", None, None),
        ("factura", "12345678", _ruc("2012345678"), "E"),
        ("factura", None, "2012345678", "E"),
        ("factura", None, _ruc("2012345678"), " "),
        ("ticket", None, None, None),
    ]
    for caso in casos:
        assert _codigo(lambda c=caso: dominio.comprobante(*c)) == "VALIDACION"


def test_documento_requerido_sobre_el_umbral() -> None:
    sin = dominio.comprobante("boleta", None, None, None)
    dominio.exigir_documento(sin, 70000, 70000)  # "supera": igual no pide
    assert _codigo(lambda: dominio.exigir_documento(sin, 70050, 70000)) == "DOCUMENTO_REQUERIDO"
    dominio.exigir_documento(dominio.comprobante("boleta", "12345678", None, None), 90000, 70000)
    factura = dominio.comprobante("factura", None, _ruc("2012345678"), "E")
    dominio.exigir_documento(factura, 90000, 70000)


def _asiento(tipo: str = "regular") -> dominio.AsientoApartado:
    permitidos = ["discapacidad"] if tipo == "silla_ruedas" else ["adulto", "nino"]
    return dominio.AsientoApartado(
        uuid4(), "E-1", tipo, 1800, {"adulto": 1800, "nino": 1250, "discapacidad": 1250},
        permitidos, {"base": 1800},
    )  # fmt: skip


def test_items_cubren_exactamente_el_apartado() -> None:
    a, b = _asiento(), _asiento()
    items = dominio.armar_items([a, b], [(a.asiento_id, "adulto"), (b.asiento_id, "nino")])
    assert [i.precio_centimos for i in items] == [1800, 1250]
    assert items[0].precio_adulto_centimos == 1800 and items[0].detalle_precio == {"base": 1800}
    faltan = [(a.asiento_id, "adulto")]
    repetido = [(a.asiento_id, "adulto"), (a.asiento_id, "nino")]
    ajeno = [(a.asiento_id, "adulto"), (uuid4(), "adulto")]
    for pedido in (faltan, repetido, ajeno):
        assert _codigo(lambda p=pedido: dominio.armar_items([a, b], p)) == "VALIDACION"


def test_items_tipo_restringido_o_sin_precio() -> None:
    silla = _asiento("silla_ruedas")
    pedido = [(silla.asiento_id, "adulto")]
    assert _codigo(lambda: dominio.armar_items([silla], pedido)) == "ASIENTO_RESTRINGIDO"
    (item,) = dominio.armar_items([silla], [(silla.asiento_id, "discapacidad")])
    assert item.precio_centimos == 1250
    raro = dominio.AsientoApartado(uuid4(), "A-1", "regular", 1800, {}, ["adulto"], {})
    sin_precio = [(raro.asiento_id, "adulto")]
    assert _codigo(lambda: dominio.armar_items([raro], sin_precio)) == "VALIDACION"


def test_detalle_json() -> None:
    assert dominio.detalle_json('{"a":1}') == '{"a":1}'
    assert dominio.detalle_json({"a": 1}) == '{"a": 1}'


def _pagable(**cambios: Any) -> None:
    datos: dict[str, Any] = {
        "estado": "iniciada", "hay_en_proceso": False, "vence_en": AHORA + timedelta(minutes=5),
        "ahora": AHORA, "medio": "yape", "total_centimos": 1800, "yape_max_centimos": 200000,
    }  # fmt: skip
    dominio.exigir_pagable(**{**datos, **cambios})


def test_pagable_en_el_orden_de_e09() -> None:
    _pagable()
    assert _codigo(lambda: _pagable(estado="completada")) == "ESTADO_INVALIDO"
    assert _codigo(lambda: _pagable(hay_en_proceso=True)) == "ESTADO_INVALIDO"
    assert _codigo(lambda: _pagable(vence_en=AHORA)) == "APARTADO_VENCIDO"
    assert _codigo(lambda: _pagable(total_centimos=200050)) == "MONTO_EXCEDE_LIMITE"
    _pagable(total_centimos=200000)
    _pagable(medio="tarjeta", total_centimos=900000)
    # El estado se mira antes que el vencimiento.
    assert _codigo(lambda: _pagable(estado="fallida", vence_en=AHORA)) == "ESTADO_INVALIDO"


@pytest.mark.parametrize(
    ("estado", "reintentable", "rechazos", "activo", "esperado"),
    [
        ("aprobado", True, 0, False, "cobrada"),
        ("rechazado", False, 1, True, "fallida"),
        ("rechazado", True, 3, True, "fallida"),
        ("rechazado", True, 2, True, None),
        ("rechazado", True, 1, False, "expirada"),
    ],
)
def test_destino_tras_resultado(
    estado: str, reintentable: bool, rechazos: int, activo: bool, esperado: str | None
) -> None:
    assert (
        dominio.destino_tras_resultado(
            estado_resultado=estado,
            reintentable=reintentable,
            rechazos_tras_este=rechazos,
            max_intentos=3,
            apartado_activo=activo,
        )
        == esperado
    )


def test_intentos_restantes() -> None:
    assert dominio.intentos_restantes(0, 3) == 3
    assert dominio.intentos_restantes(5, 3) == 0
