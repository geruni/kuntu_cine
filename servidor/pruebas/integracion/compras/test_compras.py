"""La compra completa con PostgreSQL, Redis y el simulador reales (T-023; E09 §5.1–5.3, §5.7 A y B;
E05 §2.3; RF-SIS-01). Se llama a la API por ASGI, como un cliente."""

import asyncio
import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from kuntur.plataforma.fallas import FallaInyectada
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador


async def _cliente(sistema: Sistema, correo: str) -> tuple[Navegador, UUID]:
    r = await sistema.http.post("/api/prueba/sesiones", json={"correos": [correo]})
    assert r.status_code == 200, r.text
    (item,) = r.json()["items"]
    nav = sistema.navegador()
    nav.cookies = {"kc_sesion": item["cookie_sesion"], "kc_csrf": item["csrf"]}
    r = await sistema.http.post(
        "/api/prueba/pases", json={"ambito": "general", "cuenta_ids": [item["cuenta_id"]]}
    )
    assert r.status_code == 200, r.text
    return nav, UUID(item["cuenta_id"])


async def _compra(sistema: Sistema, correo: str, etiquetas: list[str]) -> tuple[Navegador, Any]:
    n, _ = await _cliente(sistema, correo)
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    mapa = (await n.get(f"/funciones/{fn}/mapa")).json()
    ids = [a["id"] for a in mapa["asientos"] if a["etiqueta"] in etiquetas]
    r = await n.post("/apartados", json={"funcion_id": fn, "asiento_ids": ids})
    assert r.status_code == 201, r.text
    ap = r.json()
    r = await n.post(
        "/compras",
        json={
            "apartado_id": ap["id"],
            "items": [
                {"asiento_id": a["asiento_id"], "tipo_entrada": "adulto"} for a in ap["asientos"]
            ],
            "comprobante": {"tipo": "boleta", "dni": None},
        },
    )
    assert r.status_code == 201, r.text
    return n, r.json()


async def _pagar(n: Navegador, compra_id: str, token: str, clave: str | None = None) -> Any:
    return await n.post(
        f"/compras/{compra_id}/pagos",
        json={"medio": "tarjeta", "token": token},
        headers={"Idempotency-Key": clave or str(uuid.uuid4())},
    )


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def _sin_violaciones(sistema: Sistema) -> None:
    r = await sistema.http.get("/api/prueba/invariantes")
    assert r.json() == {"ok": True}, r.json()
    r = await sistema.http.get("/api/prueba/cuadre-dinero")
    assert r.json()["ok"] is True, r.json()


async def test_compra_completa_vende_los_asientos_y_emite_las_entradas(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _compra(sistema, "cmp.feliz@prueba.kuntur", ["E-1", "E-2"])
    assert c["estado"] == "iniciada" and c["total"] == "36.00" and c["pago"] is None
    r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200, r.text
    pagada = r.json()
    assert pagada["estado"] == "completada" and pagada["pago"]["estado"] == "aprobado"
    assert len(pagada["entradas"]) == 2
    # El codigo de la compra ya sale en la vista de la entrada (duda 90).
    assert {e["codigo_compra"] for e in pagada["entradas"]} == {c["codigo"]}
    assert all(e["token_qr"] for e in pagada["entradas"])
    vendidos = await _uno(
        sistema,
        "SELECT count(*) FROM asiento_funcion af JOIN entrada e ON e.id = af.entrada_id "
        "WHERE e.compra_id = :c AND af.estado = 'vendido' AND af.apartado_id IS NULL",
        c=pagada["id"],
    )
    assert vendidos == 2
    estado_apartado = await _uno(
        sistema, "SELECT a.estado FROM apartado a JOIN compra c ON c.apartado_id = a.id "
        "WHERE c.id = :c", c=pagada["id"],
    )  # fmt: skip
    assert estado_apartado == "convertido"
    tipos = await _uno(
        sistema,
        "SELECT array_agg(tipo ORDER BY creado_en, id) FROM outbox_evento WHERE agregado_id = :c",
        c=pagada["id"],
    )
    assert tipos == ["compra.cobrada", "compra.completada"]
    (cargo,) = [x for x in simulador.cargos() if x["referencia"] == c["codigo"]]
    assert cargo["clave_idempotencia"] == pagada["pago"]["intento_pago_id"]
    # El historial y la compra solo para su dueno.
    historial = (await n.get("/yo/compras")).json()
    assert [x["id"] for x in historial["items"]] == [c["id"]]
    assert historial["cursor_siguiente"] is None
    otro, _ = await _cliente(sistema, "cmp.otro@prueba.kuntur")
    assert (await otro.get(f"/compras/{c['id']}")).status_code == 404
    assert (await otro.get("/yo/compras")).json()["items"] == []
    await _sin_violaciones(sistema)


async def test_diez_pagos_con_la_misma_clave_cobran_una_vez(
    sistema: Sistema, simulador: Simulador
) -> None:
    """CA-RF-SIS-01-1 y F15: la compra se bloquea en T1, asi que solo uno crea el intento."""
    n, c = await _compra(sistema, "cmp.diez@prueba.kuntur", ["F-1", "F-2"])
    token, clave = simulador.token_tarjeta("aprobado"), str(uuid.uuid4())
    respuestas = await asyncio.gather(*(_pagar(n, c["id"], token, clave) for _ in range(10)))
    for r in respuestas:
        assert r.status_code in (200, 202) or r.json()["codigo"] == "IDEMPOTENCIA_EN_CURSO", r.text
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "completada" and len(final["entradas"]) == 2
    assert len([x for x in simulador.cargos() if x["referencia"] == c["codigo"]]) == 1
    # Otra clave con la compra completada: ESTADO_INVALIDO (7.3), sin cargo nuevo.
    r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO"
    await _sin_violaciones(sistema)


async def test_dos_claves_a_la_vez_un_cargo(sistema: Sistema, simulador: Simulador) -> None:
    n, c = await _compra(sistema, "cmp.dos@prueba.kuntur", ["G-1"])
    t1, t2 = simulador.token_tarjeta("aprobado"), simulador.token_tarjeta("aprobado")
    r1, r2 = await asyncio.gather(_pagar(n, c["id"], t1), _pagar(n, c["id"], t2))
    codigos = sorted(
        str(r.status_code) if r.status_code < 400 else r.json()["codigo"] for r in (r1, r2)
    )
    assert codigos == ["200", "ESTADO_INVALIDO"], (r1.text, r2.text)
    assert len([x for x in simulador.cargos() if x["referencia"] == c["codigo"]]) == 1


async def test_ninguna_transaccion_abierta_durante_el_cobro(
    sistema: Sistema, simulador: Simulador, url_bd: str
) -> None:
    """G01 §4 (T-023): T1 → COMMIT → llamada externa → T2. Mientras la pasarela responde, ninguna
    conexion de ``kuntur_app`` esta dentro de una transaccion."""
    n, c = await _compra(sistema, "cmp.tx@prueba.kuntur", ["H-1"])
    servicio = sistema.app.state.compras.pagos
    original = servicio.cobrar
    vistas: list[int] = []
    motor = create_async_engine(make_url(url_bd).set(drivername="postgresql+asyncpg"))

    async def espiar(**k: Any) -> Any:
        async with motor.connect() as conexion:
            vistas.append(
                (
                    await conexion.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity WHERE usename = 'kuntur_app' "
                            "AND state LIKE 'idle in transaction%'"
                        )
                    )
                ).scalar_one()
            )
        return await original(**k)

    servicio.cobrar = espiar
    try:
        r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    finally:
        servicio.cobrar = original
        await motor.dispose()
    assert r.status_code == 200, r.text
    assert vistas == [0]


async def test_rechazo_y_caida_despues_de_cobrar_lo_resuelve_la_conciliacion(
    sistema: Sistema, simulador: Simulador
) -> None:
    """Un rechazo reintentable deja la compra iniciada; luego el proceso "cae" despues de cobrar
    (F02, con ``abortar``): el intento queda en proceso y ``conciliar_pagos`` (paso A) lo
    termina con la misma clave."""
    n, c = await _compra(sistema, "cmp.cae@prueba.kuntur", ["D-1", "D-2"])
    r = await _pagar(n, c["id"], simulador.token_tarjeta("fondos_insuficientes"))
    assert r.status_code == 402, r.text
    datos = r.json()["datos"]
    assert (datos["reintentable"], datos["intentos_restantes"], datos["compra_estado"]) == (
        True, 2, "iniciada",
    )  # fmt: skip
    r = await sistema.http.post(
        "/api/prueba/fallas", json={"puntos": {"despues_de_cobrar": "abortar:una_vez"}}
    )
    assert r.status_code == 200, r.text
    try:
        r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
        assert r.status_code == 500
    except FallaInyectada:
        pass  # ASGITransport relanza lo que en produccion es un 500
    compra = (await n.get(f"/compras/{c['id']}")).json()
    assert compra["estado"] == "iniciada" and compra["pago"]["estado"] == "en_proceso"
    # Antes de 20 s la conciliacion no lo toca; despues, lo resuelve.
    assert (await sistema.http.post("/api/prueba/trabajos/conciliar_pagos")).status_code == 200
    assert (await n.get(f"/compras/{c['id']}")).json()["estado"] == "iniciada"
    await sistema.avanzar(21)
    assert (await sistema.http.post("/api/prueba/trabajos/conciliar_pagos")).status_code == 200
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "completada" and len(final["entradas"]) == 2
    assert final["pago"]["estado"] == "aprobado"
    resuelto_por = await _uno(
        sistema, "SELECT resuelto_por FROM intento_pago WHERE id = :i",
        i=final["pago"]["intento_pago_id"],
    )  # fmt: skip
    assert resuelto_por == "conciliacion"
    aprobados = [
        x
        for x in simulador.cargos()
        if x["referencia"] == c["codigo"] and x["estado"] == "aprobado"
    ]
    assert len(aprobados) == 1
    await _sin_violaciones(sistema)


async def test_expira_la_compra_iniciada_y_delete_con_compra(sistema: Sistema) -> None:
    n, c = await _compra(sistema, "cmp.vence@prueba.kuntur", ["A-1"])
    await sistema.avanzar(481)
    assert (await sistema.http.post("/api/prueba/trabajos/expirar_apartados")).status_code == 200
    vencida = (await n.get(f"/compras/{c['id']}")).json()
    assert (vencida["estado"], vencida["motivo_fin"]) == ("expirada", "apartado_vencido")

    m, otra = await _compra(sistema, "cmp.borra@prueba.kuntur", ["C-1"])
    apartado = await _uno(sistema, "SELECT apartado_id FROM compra WHERE id = :c", c=otra["id"])
    r = await m.delete(f"/apartados/{apartado}")
    assert r.status_code == 204, r.text
    cancelada = (await m.get(f"/compras/{otra['id']}")).json()
    assert (cancelada["estado"], cancelada["motivo_fin"]) == ("expirada", "apartado_cancelado")
    r = await m.post(
        f"/compras/{otra['id']}/pagos",
        json={"medio": "yape", "token": "tok"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO"
    await _sin_violaciones(sistema)
