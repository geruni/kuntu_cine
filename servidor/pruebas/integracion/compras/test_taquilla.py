"""Taquilla y caja con PostgreSQL, Redis y el simulador reales (T-030; E07 §6, §11; E09 §5.3
"Efectivo", §17.2, §17.3; RN-17, RN-26, RN-27, RN-46)."""

import asyncio
import uuid
from typing import Any

import pytest

from pruebas.integracion.compras.test_compras import _sin_violaciones, _uno
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

CAJERO = "cajero.lol@prueba.kuntur"


async def _trabajo(sistema: Sistema, nombre: str) -> None:
    r = await sistema.http.post(f"/api/prueba/trabajos/{nombre}")
    assert r.status_code == 200, r.text


async def _vender(
    sistema: Sistema,
    caja: Navegador,
    etiquetas: list[str],
    tipos: list[str] | None = None,
    *,
    correo: str | None = None,
    recibido: str | None = None,
) -> Any:
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    mapa = (await caja.get(f"/funciones/{fn}/mapa")).json()
    ids = [a["id"] for a in mapa["asientos"] if a["etiqueta"] in etiquetas]
    r = await caja.post("/apartados", json={"funcion_id": fn, "asiento_ids": ids})
    assert r.status_code == 201, r.text
    ap = r.json()
    tipos = tipos or ["adulto"] * len(ids)
    r = await caja.post(
        "/compras",
        json={
            "apartado_id": ap["id"],
            "items": [
                {"asiento_id": a["asiento_id"], "tipo_entrada": t}
                for a, t in zip(ap["asientos"], tipos, strict=True)
            ],
            "comprobante": {"tipo": "boleta", "dni": None},
            "correo_entrega": correo,
        },
    )
    assert r.status_code == 201, r.text
    c = r.json()
    r = await _efectivo(caja, c["id"], recibido or c["total"])
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    return r.json()


async def _efectivo(
    caja: Navegador, compra_id: str, recibido: str, clave: str | None = None
) -> Any:
    return await caja.post(
        f"/compras/{compra_id}/pagos",
        json={"medio": "efectivo", "monto_recibido": recibido},
        headers={"Idempotency-Key": clave or str(uuid.uuid4())},
    )


@pytest.mark.usefixtures("sin_limites_de_peticiones")
async def test_turno_completo_con_venta_regularizacion_reembolso_y_cierre(
    sistema: Sistema, simulador: Simulador
) -> None:
    caja = await sistema.personal(CAJERO)
    r = await caja.post("/taquilla/turnos", json={"fondo_inicial": "100.00"})
    assert r.status_code == 201, r.text
    turno = r.json()

    venta = await _vender(sistema, caja, ["A-1", "A-2"], ["adulto", "nino"], recibido="40.00")
    assert venta["vuelto"] == "9.50" and venta["canal"] == "taquilla"
    sql = "SELECT cuenta_id IS NULL FROM compra WHERE id = :c"
    assert await _uno(sistema, sql, c=uuid.UUID(venta["id"])) is True  # RN-26

    nino = next(e for e in venta["entradas"] if e["tipo_entrada"] == "nino")
    r = await caja.post(f"/taquilla/entradas/{nino['id']}/regularizacion")
    assert r.status_code == 201, r.text
    reg = r.json()
    assert (reg["origen"], reg["total"]) == ("regularizacion", "5.50")
    r = await _efectivo(caja, reg["id"], "5.50")
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    entrada = (await caja.get(f"/entradas/{nino['id']}")).json()
    assert (entrada["tipo_entrada"], entrada["requiere_documento"], entrada["precio"]) == (
        "adulto", False, "12.50",
    )  # fmt: skip

    otra = await _vender(sistema, caja, ["B-1"])
    r = await caja.post(f"/compras/{otra['id']}/cancelacion")
    assert r.status_code == 200, r.text
    await _trabajo(sistema, "procesar_reembolsos")
    (re,) = (await caja.get(f"/compras/{otra['id']}")).json()["reembolsos"]
    assert re["estado"] == "pendiente_en_taquilla", re
    r = await caja.post(f"/taquilla/reembolsos/{re['id']}/pago-en-efectivo")
    assert r.status_code == 200 and r.json()["estado"] == "completado", r.text
    # Dos cajas a la vez con el mismo reembolso: solo una lo paga.
    r = await caja.post(f"/taquilla/reembolsos/{re['id']}/pago-en-efectivo")
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO"
    await _trabajo(sistema, "despachar_outbox")
    assert (await caja.get(f"/compras/{otra['id']}")).json()["estado"] == "reembolsada"

    actual = (await caja.get("/taquilla/turnos/actual")).json()
    # 100 + 30,50 + 5,50 + 18 − 18 = 136
    assert actual["ventas"] == {"efectivo": "48.50", "yape": "0.00", "tarjeta": "0.00"}
    assert actual["reembolsos_efectivo"] == "18.00" and actual["efectivo_esperado"] == "136.00"
    tipos = [(m["tipo"], m["monto"]) for m in actual["movimientos"]]
    assert tipos == [("venta", "30.50"), ("diferencia_tarifa", "5.50"), ("venta", "18.00"),
                     ("reembolso", "18.00")]  # fmt: skip
    sql = "SELECT sum(monto_centimos) FROM movimiento_caja WHERE turno_caja_id = :t"
    assert await _uno(sistema, sql, t=uuid.UUID(turno["id"])) == 3600

    r = await caja.post("/taquilla/turnos/actual/cierre", json={"efectivo_contado": "135.00"})
    assert r.status_code == 422 and r.json()["codigo"] == "VALIDACION"
    r = await caja.post(
        "/taquilla/turnos/actual/cierre",
        json={"efectivo_contado": "135.00", "motivo_diferencia": "  Faltante  "},
    )
    assert r.status_code == 200, r.text
    cerrado = r.json()
    assert (cerrado["estado"], cerrado["diferencia"], cerrado["motivo_diferencia"]) == (
        "cerrado", "-1.00", "Faltante",
    )  # fmt: skip
    sql = "SELECT count(*) FROM outbox_evento WHERE tipo = 'caja.diferencia_registrada'"
    assert await _uno(sistema, sql) == 1
    sql = (
        "SELECT count(*) FROM auditoria WHERE accion IN "
        "('caja.turno_abierto','caja.turno_cerrado','reembolso.pagado_en_taquilla')"
    )
    assert await _uno(sistema, sql) == 3
    await _trabajo(sistema, "despachar_outbox")
    sql = "SELECT count(*) FROM notificacion WHERE tipo = 'caja.diferencia_registrada'"
    assert await _uno(sistema, sql) >= 1
    r = await caja.get("/taquilla/turnos/actual")
    assert r.status_code == 409 and r.json()["codigo"] == "TURNO_CAJA_REQUERIDO"
    await _sin_violaciones(sistema)


async def test_dos_turnos_a_la_vez_solo_abre_uno(sistema: Sistema, simulador: Simulador) -> None:
    a = await sistema.personal(CAJERO)
    b = await sistema.personal(CAJERO)
    r1, r2 = await asyncio.gather(
        a.post("/taquilla/turnos", json={"fondo_inicial": "10.00"}),
        b.post("/taquilla/turnos", json={"fondo_inicial": "20.00"}),
    )
    assert sorted([r1.status_code, r2.status_code]) == [201, 409], (r1.text, r2.text)
    sql = "SELECT count(*) FROM turno_caja WHERE estado = 'abierto'"
    assert await _uno(sistema, sql) == 1


async def test_cierre_con_apartado_activo_y_correo_de_entrega(
    sistema: Sistema, simulador: Simulador
) -> None:
    caja = await sistema.personal(CAJERO)
    assert (await caja.post("/taquilla/turnos", json={"fondo_inicial": "0.00"})).status_code == 201
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    mapa = (await caja.get(f"/funciones/{fn}/mapa")).json()
    ids = [a["id"] for a in mapa["asientos"] if a["etiqueta"] == "C-1"]
    r = await caja.post("/apartados", json={"funcion_id": fn, "asiento_ids": ids})
    assert r.status_code == 201, r.text
    ap = r.json()
    r = await caja.post("/taquilla/turnos/actual/cierre", json={"efectivo_contado": "0.00"})
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO"
    assert (await caja.delete(f"/apartados/{ap['id']}")).status_code == 204

    con = await _vender(sistema, caja, ["D-1"], correo="comprador@ejemplo.pe")
    sin = await _vender(sistema, caja, ["D-2"])
    await _trabajo(sistema, "despachar_outbox")
    sql = (
        "SELECT count(*) FROM correo_saliente WHERE cuenta_id IS NULL "
        "AND plantilla = 'compra_completada' AND datos->>'compra_id' = :c"
    )
    assert await _uno(sistema, sql, c=con["id"]) == 1
    assert await _uno(sistema, sql, c=sin["id"]) == 0  # E08 §2 regla 1
    sql = "SELECT count(*) FROM correo_saliente WHERE destino_cifrado::text LIKE '%comprador%'"
    assert await _uno(sistema, sql) == 0  # el destino va cifrado
    r = await caja.post("/taquilla/turnos/actual/cierre", json={"efectivo_contado": "36.00"})
    assert r.status_code == 200 and r.json()["diferencia"] == "0.00", r.text
    await _sin_violaciones(sistema)
