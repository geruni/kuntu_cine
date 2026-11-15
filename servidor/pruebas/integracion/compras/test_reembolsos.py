"""Reembolsos y cancelacion por el cliente con PostgreSQL, Redis y el simulador reales (T-025;
E09 §5.3, §5.7.1, §5.8 y §7; RF-CLI-16, RN-27, RN-30, CB-24)."""

import uuid
from typing import Any

import httpx

from kuntur.plataforma.fallas import FallaInyectada
from pruebas.integracion.compras.test_compras import _compra, _pagar, _sin_violaciones, _uno
from pruebas.integracion.cuentas.conftest import Sistema
from pruebas.integracion.pagos.conftest import Simulador


async def _trabajo(sistema: Sistema, nombre: str) -> None:
    r = await sistema.http.post(f"/api/prueba/trabajos/{nombre}")
    assert r.status_code == 200, r.text


async def _reembolsos_sim(simulador: Simulador) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(base_url=simulador.url, timeout=5) as c:
        return list((await c.get("/control/reembolsos")).json()["items"])


async def _completada(sistema: Sistema, simulador: Simulador, correo: str) -> Any:
    n, c = await _compra(sistema, correo, ["E-1", "E-2"])
    r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    return n, r.json()


async def test_cancelar_reembolsa_el_total_y_libera_los_asientos(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _completada(sistema, simulador, "ree.cancela@prueba.kuntur")
    r = await n.post(f"/compras/{c['id']}/cancelacion")
    assert r.status_code == 200, r.text
    cancelada = r.json()
    assert {e["estado"] for e in cancelada["entradas"]} == {"anulada"}
    assert all(e["token_qr"] is None for e in cancelada["entradas"])
    (re,) = cancelada["reembolsos"]
    assert (re["motivo"], re["monto"], re["medio"], re["estado"]) == (
        "cancelacion_cliente", "36.00", "tarjeta", "pendiente",
    )  # fmt: skip
    # El pase ya se consumio (S-40): se mira la base. Los dos asientos quedan libres (RN-30).
    libres = await _uno(
        sistema,
        "SELECT count(*) FROM asiento_funcion WHERE funcion_id = :f AND estado = 'libre' "
        "AND entrada_id IS NULL AND asiento_id = ANY(CAST(:a AS uuid[]))",
        f=uuid.UUID(c["funcion"]["id"]),
        a=[uuid.UUID(i["asiento_id"]) for i in c["items"]],
    )
    assert libres == 2
    r = await n.post(f"/compras/{c['id']}/cancelacion")
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    sql = "SELECT count(*) FROM reembolso_entrada"
    assert await _uno(sistema, sql) == 2

    await _trabajo(sistema, "procesar_reembolsos")
    await _trabajo(sistema, "procesar_reembolsos")  # repetir no reembolsa dos veces
    await _trabajo(sistema, "despachar_outbox")
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "reembolsada", final
    assert final["reembolsos"][0]["estado"] == "completado"
    assert final["reembolsos"][0]["completado_en"] is not None
    (hecho,) = await _reembolsos_sim(simulador)
    assert hecho["monto_centimos"] == 3600
    assert hecho["clave_idempotencia"] == final["reembolsos"][0]["id"]
    await _sin_violaciones(sistema)


async def test_cae_despues_de_reembolsar_y_no_reembolsa_dos_veces(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _completada(sistema, simulador, "ree.cae@prueba.kuntur")
    assert (await n.post(f"/compras/{c['id']}/cancelacion")).status_code == 200
    r = await sistema.http.post(
        "/api/prueba/fallas", json={"puntos": {"despues_de_reembolsar": "abortar:una_vez"}}
    )
    assert r.status_code == 200, r.text
    try:
        r = await sistema.http.post("/api/prueba/trabajos/procesar_reembolsos")
        assert r.status_code == 500
    except FallaInyectada:
        pass  # ASGITransport relanza lo que en produccion es un 500
    estado = "SELECT estado FROM reembolso"
    assert await _uno(sistema, estado) == "en_proceso"
    await _trabajo(sistema, "procesar_reembolsos")  # menos de 2 min: no se toca
    assert await _uno(sistema, estado) == "en_proceso"
    await sistema.avanzar(121)
    await _trabajo(sistema, "procesar_reembolsos")  # lo consulta con la misma clave
    await _trabajo(sistema, "despachar_outbox")
    assert await _uno(sistema, estado) == "completado"
    assert len(await _reembolsos_sim(simulador)) == 1
    assert (await n.get(f"/compras/{c['id']}")).json()["estado"] == "reembolsada"
    await _sin_violaciones(sistema)


async def test_cobro_tras_vencer_el_apartado_termina_reembolsada(
    sistema: Sistema, simulador: Simulador
) -> None:
    """F03: cae despues de cobrar, vence el apartado y su gracia; la conciliacion encuentra el
    cargo, la emision ya no puede y la compra pasa a reembolsando con su reembolso."""
    n, c = await _compra(sistema, "ree.f03@prueba.kuntur", ["E-1", "E-2"])
    r = await sistema.http.post(
        "/api/prueba/fallas", json={"puntos": {"despues_de_cobrar": "abortar:una_vez"}}
    )
    assert r.status_code == 200
    try:
        r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
        assert r.status_code == 500
    except FallaInyectada:
        pass
    await sistema.avanzar(601)
    await _trabajo(sistema, "expirar_apartados")
    assert (await n.get(f"/compras/{c['id']}")).json()["estado"] == "iniciada"
    await _trabajo(sistema, "conciliar_pagos")
    reembolsando = (await n.get(f"/compras/{c['id']}")).json()
    assert reembolsando["estado"] == "reembolsando", reembolsando
    (re,) = reembolsando["reembolsos"]
    assert (re["motivo"], re["monto"]) == ("falla_post_cobro", reembolsando["total"])
    clave = "SELECT clave_idempotencia FROM reembolso"
    assert await _uno(sistema, clave) == f"falla:{c['id']}"
    await _trabajo(sistema, "procesar_reembolsos")
    await _trabajo(sistema, "despachar_outbox")
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "reembolsada" and final["entradas"] == []
    await _sin_violaciones(sistema)


async def test_cargo_desconocido_se_reembolsa_entero_y_la_diferencia_se_resuelve(
    sistema: Sistema, simulador: Simulador
) -> None:
    async with httpx.AsyncClient(base_url=simulador.url, timeout=5) as cliente:
        r = await cliente.post(
            "/control/cargos", json={"monto_centimos": 2500, "referencia": "EXTERNO-2"}
        )
        cargo = r.json().get("cargo", r.json())
    await _trabajo(sistema, "conciliar_pagos")
    for _ in range(2):
        await _trabajo(sistema, "procesar_reembolsos")
        await _trabajo(sistema, "conciliar_pagos")  # no vuelve a abrir la diferencia
    (hecho,) = await _reembolsos_sim(simulador)
    assert (hecho["cargo_id"], hecho["monto_centimos"]) == (cargo["id"], 2500)
    dif = "SELECT estado || ':' || resolucion FROM diferencia_conciliacion"
    assert await _uno(sistema, dif) == "resuelta:reembolsado automáticamente"
    assert await _uno(sistema, "SELECT count(*) FROM diferencia_conciliacion") == 1
    await _sin_violaciones(sistema)


async def test_cancelar_fuera_de_plazo_o_ajena(sistema: Sistema, simulador: Simulador) -> None:
    n, c = await _completada(sistema, simulador, "ree.plazo@prueba.kuntur")
    otro = sistema.navegador()
    r = await sistema.http.post(
        "/api/prueba/sesiones", json={"correos": ["ree.otro@prueba.kuntur"]}
    )
    (item,) = r.json()["items"]
    otro.cookies = {"kc_sesion": item["cookie_sesion"], "kc_csrf": item["csrf"]}
    r = await otro.post(f"/compras/{c['id']}/cancelacion")
    assert r.status_code == 404 and r.json()["codigo"] == "NO_ENCONTRADO", r.text
    inicia = await _uno(
        sistema, "SELECT inicia_en FROM funcion WHERE id = :f", f=uuid.UUID(c["funcion"]["id"])
    )
    ahora = await _uno(sistema, "SELECT CAST(:x AS timestamptz)", x=sistema.app.state.reloj.ahora())
    faltan = (inicia - ahora).total_seconds()
    await sistema.avanzar(int(faltan - 120 * 60 + 5))  # 5 s pasado el limite de 120 min
    r = await n.post(f"/compras/{c['id']}/cancelacion")
    assert r.status_code == 409 and r.json()["codigo"] == "FUERA_DE_PLAZO", r.text
    assert await _uno(sistema, "SELECT count(*) FROM reembolso") == 0
