"""``ComprobantesSimulados`` contra un transporte falso (E03 §6, E08 §5.5)."""

import json
from datetime import date

import httpx
import pytest

from kuntur.comprobantes.adaptadores.simulados import ComprobantesSimulados
from kuntur.comprobantes.puertos import DocumentoAfectado, DocumentoFiscal, Linea
from kuntur.plataforma.errores import ErrorDeProveedor

DOC = DocumentoFiscal(
    tipo="nota_credito", serie="BC01", numero=3, fecha_emision=date(2026, 11, 19),
    total_centimos=3750, base_imponible_centimos=3178, igv_centimos=572, es_gratuita=False,
    lineas=[Linea("x", 1, 3750)], receptor_doc_tipo="dni", receptor_doc_numero="12345678",
    documento_afectado=DocumentoAfectado("boleta", "B001", 9), clave_idempotencia="reembolso:r",
)  # fmt: skip


def _proveedor(responder: object, url: str = "http://sim/comprobantes/v1") -> ComprobantesSimulados:
    return ComprobantesSimulados(url, "tok", transporte=httpx.MockTransport(responder))  # type: ignore[arg-type]


async def test_emitir_envia_el_documento_de_e08_y_traduce_la_respuesta() -> None:
    vistos: list[httpx.Request] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        vistos.append(pedido)
        return httpx.Response(201, json={"referencia": "doc_1", "estado": "aceptado",
                                         "hash": "h", "motivo": None})  # fmt: skip

    r = await _proveedor(responder, "http://sim").emitir(DOC)
    assert (r.estado, r.referencia, r.hash) == ("aceptado", "doc_1", "h")
    (pedido,) = vistos
    assert str(pedido.url) == "http://sim/comprobantes/v1/documentos"
    assert pedido.headers["authorization"] == "Bearer tok"
    assert pedido.headers["idempotency-key"] == "reembolso:r"
    cuerpo = json.loads(pedido.content)
    assert cuerpo["documento_afectado"] == {"tipo": "boleta", "serie": "B001", "numero": 9}
    assert cuerpo["receptor"] == {"doc_tipo": "dni", "doc_numero": "12345678", "nombre": None}
    assert cuerpo["fecha_emision"] == "2026-11-19" and cuerpo["moneda"] == "PEN"
    assert "12345678" not in repr(DOC)


async def test_rechazo_del_proveedor_no_es_error() -> None:
    def responder(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"referencia": "d", "estado": "rechazado",
                                         "hash": "h", "motivo": "total_no_cuadra"})  # fmt: skip

    r = await _proveedor(responder).emitir(DOC)
    assert (r.estado, r.motivo) == ("rechazado", "total_no_cuadra")


@pytest.mark.parametrize(
    ("respuesta", "reintentable"),
    [(httpx.Response(503), True), (httpx.Response(401, json={}), False),
     (httpx.Response(201, content=b"no json"), False),
     (httpx.Response(201, json={"estado": "raro"}), False)],
)  # fmt: skip
async def test_errores_se_traducen(respuesta: httpx.Response, reintentable: bool) -> None:
    with pytest.raises(ErrorDeProveedor) as e:
        await _proveedor(lambda _: respuesta).emitir(DOC)
    assert e.value.reintentable is reintentable


async def test_conexion_cortada_es_reintentable() -> None:
    def responder(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("x", request=pedido)

    with pytest.raises(ErrorDeProveedor) as e:
        await _proveedor(responder).emitir(DOC)
    assert e.value.reintentable


async def test_consultar() -> None:
    def responder(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path.endswith("/B001/1"):
            return httpx.Response(200, json={"estado": "aceptado", "referencia": "d"})
        return httpx.Response(404, json={"error": "no_encontrado"})

    p = _proveedor(responder)
    hecho = await p.consultar("B001", 1)
    assert hecho is not None and hecho.estado == "aceptado"
    assert await p.consultar("B001", 2) is None
    await p.cerrar()
