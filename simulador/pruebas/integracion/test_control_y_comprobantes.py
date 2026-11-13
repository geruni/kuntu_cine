"""Control de fallas (E08 §5.4) y proveedor de comprobantes (E08 §5.5)."""

import asyncio
import time
import uuid
from typing import Any

import httpx
import pytest

from pruebas.integracion.conftest import SECRETA, Sim, firma_valida
from simulador.errores import ConexionCortada


async def _falla(sim: Sim, **datos: Any) -> httpx.Response:
    return await sim.http.post("/control/fallas", json=datos)


# --- modos de falla ---------------------------------------------------------------------


async def test_caida_corta_la_conexion(servidor_real: Sim) -> None:
    token = await servidor_real.token()
    assert (await _falla(servidor_real, alcance="pasarela", modo="caida")).status_code == 200
    with pytest.raises((httpx.RemoteProtocolError, httpx.ReadError)):
        await servidor_real.cobrar(token, str(uuid.uuid4()))
    await _falla(servidor_real, alcance="pasarela", modo="ninguna")
    assert (await servidor_real.cobrar(token, str(uuid.uuid4()))).status_code == 201


async def test_caida_en_memoria_se_ve_como_conexion_cortada(sim: Sim) -> None:
    await _falla(sim, alcance="pasarela", modo="caida")
    with pytest.raises(ConexionCortada):
        await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")
    assert (await sim.http.get("/control/cargos")).status_code == 200


async def test_lenta_agrega_la_demora(sim: Sim) -> None:
    await _falla(sim, alcance="pasarela", modo="lenta", demora_ms=300)
    inicio = time.perf_counter()
    assert (await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")).status_code == 200
    assert time.perf_counter() - inicio >= 0.3


async def test_lenta_exige_demora(sim: Sim) -> None:
    assert (await _falla(sim, alcance="pasarela", modo="lenta")).status_code == 422
    assert (await _falla(sim, alcance="otra", modo="caida")).status_code == 422
    assert (await _falla(sim, alcance="pasarela", modo="rara")).status_code == 422


async def test_error_500_no_cobra(sim: Sim) -> None:
    token = await sim.token()
    await _falla(sim, alcance="pasarela", modo="error_500")
    assert (await sim.cobrar(token, str(uuid.uuid4()))).status_code == 500
    assert (await sim.http.get("/control/cargos")).json()["items"] == []


async def test_sin_avisos(sim: Sim) -> None:
    await _falla(sim, alcance="pasarela", modo="sin_avisos")
    assert (await sim.cobrar(await sim.token(), str(uuid.uuid4()))).status_code == 201
    await asyncio.sleep(0.3)
    assert sim.receptor.recibidos == []


async def test_avisos_duplicados_envia_tres_veces_el_mismo(sim: Sim) -> None:
    await _falla(sim, alcance="pasarela", modo="avisos_duplicados")
    await sim.cobrar(await sim.token(), str(uuid.uuid4()))
    avisos = await sim.receptor.esperar(3)
    await asyncio.sleep(0.2)
    assert len(sim.receptor.recibidos) == 3
    assert len({a["id"] for a in avisos}) == 1


async def test_avisos_firma_invalida(sim: Sim) -> None:
    await _falla(sim, alcance="pasarela", modo="avisos_firma_invalida")
    await sim.cobrar(await sim.token(), str(uuid.uuid4()))
    await sim.receptor.esperar(1)
    assert not firma_valida(sim.receptor.recibidos[0])


async def test_falla_con_duracion_se_apaga_sola(sim: Sim) -> None:
    respuesta = await _falla(sim, alcance="pasarela", modo="error_500", duracion_seg=1)
    assert respuesta.json()["modo"] == "error_500"
    assert (await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")).status_code == 500
    await asyncio.sleep(1.05)
    assert (await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")).status_code == 200


async def test_la_falla_vale_solo_para_su_alcance(sim: Sim) -> None:
    await _falla(sim, alcance="comprobantes", modo="error_500")
    assert (await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")).status_code == 200
    r = await sim.http.post("/comprobantes/v1/documentos", json=_boleta(), headers=_bearer())
    assert r.status_code == 500


async def test_un_post_nuevo_reemplaza_la_falla_anterior(sim: Sim) -> None:
    await _falla(sim, alcance="pasarela", modo="error_500")
    await _falla(sim, alcance="pasarela", modo="sin_avisos")
    assert (await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")).status_code == 200


# --- otros controles --------------------------------------------------------------------


async def test_reinicio_borra_todo(sim: Sim) -> None:
    await sim.cobrar(await sim.token(), str(uuid.uuid4()))
    await sim.http.post("/comprobantes/v1/documentos", json=_boleta(), headers=_bearer())
    await _falla(sim, alcance="pasarela", modo="error_500")
    assert (await sim.http.post("/control/reinicio")).status_code == 200
    for ruta in ("/control/cargos", "/control/reembolsos", "/control/documentos"):
        assert (await sim.http.get(ruta)).json() == {"items": []}
    assert (await sim.get("/pasarela/v1/cargos", clave_idempotencia="x")).status_code == 200


async def test_cargo_que_el_servidor_no_conoce(sim: Sim) -> None:
    r = await sim.http.post("/control/cargos", json={"monto_centimos": 5000, "referencia": "X"})
    assert r.status_code == 201
    cargo = r.json()
    assert (cargo["estado"], cargo["monto_centimos"]) == ("aprobado", 5000)
    await asyncio.sleep(0.2)
    assert sim.receptor.recibidos == []
    listado = await sim.get("/pasarela/v1/cargos", clave_idempotencia=cargo["clave_idempotencia"])
    assert listado.json()["items"] == [cargo]


async def test_reenvio_de_aviso_repite_el_mismo_id(sim: Sim) -> None:
    cargo = (await sim.cobrar(await sim.token(), str(uuid.uuid4()))).json()
    primero = (await sim.receptor.esperar(1))[0]
    r = await sim.http.post("/control/avisos/reenvio", json={"cargo_id": cargo["id"]})
    assert r.json() == {"aviso_id": primero["id"]}
    avisos = await sim.receptor.esperar(2)
    assert [a["id"] for a in avisos] == [primero["id"], primero["id"]]
    no = await sim.http.post("/control/avisos/reenvio", json={"cargo_id": "car_no"})
    assert no.status_code == 404


async def test_control_lista_lo_registrado(sim: Sim) -> None:
    cargo = (await sim.cobrar(await sim.token(), str(uuid.uuid4()))).json()
    await sim.http.post(
        "/pasarela/v1/reembolsos",
        json={"cargo_id": cargo["id"], "monto_centimos": 100},
        headers={"Authorization": f"Bearer {SECRETA}", "Idempotency-Key": "r1"},
    )
    assert [c["id"] for c in (await sim.http.get("/control/cargos")).json()["items"]] == [
        cargo["id"]
    ]
    assert len((await sim.http.get("/control/reembolsos")).json()["items"]) == 1


# --- comprobantes -----------------------------------------------------------------------


def _bearer(token: str = "token-comprobantes") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _boleta(**cambios: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "tipo": "boleta",
        "serie": "B001",
        "numero": 123,
        "fecha_emision": "2026-11-19",
        "moneda": "PEN",
        "receptor": {"doc_tipo": None, "doc_numero": None, "nombre": None},
        "total_centimos": 3750,
        "base_imponible_centimos": 3178,
        "igv_centimos": 572,
        "es_gratuita": False,
        "lineas": [
            {
                "descripcion": "Entrada adulto - Los Andes en llamas - 19/11 19:30 - F-12",
                "cantidad": 1,
                "precio_centimos": 3750,
            }
        ],
        "documento_afectado": None,
    }
    datos.update(cambios)
    return datos


async def test_comprobante_aceptado_y_repetido(sim: Sim) -> None:
    r = await sim.http.post("/comprobantes/v1/documentos", json=_boleta(), headers=_bearer())
    assert r.status_code == 201
    resultado = r.json()
    assert resultado["estado"] == "aceptado"
    assert resultado["motivo"] is None
    assert len(resultado["hash"]) == 64
    otra_vez = await sim.http.post(
        "/comprobantes/v1/documentos", json=_boleta(total_centimos=1), headers=_bearer()
    )
    assert otra_vez.status_code == 200
    assert otra_vez.json() == resultado
    doc = await sim.http.get("/comprobantes/v1/documentos/B001/123", headers=_bearer())
    assert doc.status_code == 200
    assert doc.json()["total_centimos"] == 3750
    assert doc.json()["estado"] == "aceptado"
    falta = await sim.http.get("/comprobantes/v1/documentos/B001/999", headers=_bearer())
    assert falta.status_code == 404
    assert len((await sim.http.get("/control/documentos")).json()["items"]) == 1


async def test_comprobante_exige_token(sim: Sim) -> None:
    r = await sim.http.post("/comprobantes/v1/documentos", json=_boleta(), headers=_bearer("x"))
    assert r.status_code == 401


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"igv_centimos": 500}, "total_no_cuadra"),
        ({"tipo": "factura", "serie": "F001"}, "ruc_invalido"),
        (
            {"total_centimos": 80000, "base_imponible_centimos": 67797, "igv_centimos": 12203},
            "documento_requerido",
        ),
        ({"tipo": "nota_credito", "serie": "BC01"}, "documento_afectado_invalido"),
        (
            {
                "tipo": "nota_credito",
                "serie": "BC01",
                "documento_afectado": {"serie": "B001", "numero": 777},
            },
            "documento_afectado_invalido",
        ),
    ],
)
async def test_comprobante_rechazado(sim: Sim, cambios: dict[str, Any], motivo: str) -> None:
    r = await sim.http.post(
        "/comprobantes/v1/documentos", json=_boleta(**cambios), headers=_bearer()
    )
    assert r.status_code == 201
    assert (r.json()["estado"], r.json()["motivo"]) == ("rechazado", motivo)


async def test_nota_de_credito_de_una_boleta_aceptada(sim: Sim) -> None:
    await sim.http.post("/comprobantes/v1/documentos", json=_boleta(), headers=_bearer())
    nota = _boleta(
        tipo="nota_credito",
        serie="BC01",
        numero=1,
        documento_afectado={"tipo": "boleta", "serie": "B001", "numero": 123},
    )
    r = await sim.http.post("/comprobantes/v1/documentos", json=nota, headers=_bearer())
    assert r.json()["estado"] == "aceptado"


async def test_comprobante_mal_formado(sim: Sim) -> None:
    r = await sim.http.post(
        "/comprobantes/v1/documentos", json=_boleta(lineas=[]), headers=_bearer()
    )
    assert r.status_code == 422
