"""Pronostico de punta a punta (T-049; E09 §15, E06 §12, E07 §14, V03 §3.6).

Aqui la API tiene el extra ``pronostico`` (entorno de desarrollo): resuelve sus propias corridas
pendientes, como haria el ``worker``.
"""

import json
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import uuid6
from sqlalchemy import text

from kuntur import worker
from kuntur.pronostico import dominio
from kuntur.pronostico import fachada as pronostico
from pruebas.integracion.cuentas.conftest import Sistema

GER = "gerente1@prueba.kuntur"
OPE_LOL = "operaciones.lol@prueba.kuntur"


async def _filas(sistema: Sistema, sql: str, **p: Any) -> list[Any]:
    async with sistema.bd.transaccion() as s:
        return list(await s.execute(text(sql), p))


async def _semana(sistema: Sistema) -> str:
    return dominio.semana_siguiente(sistema.app.state.reloj.ahora()).isoformat()


async def test_la_semilla_trae_historial_y_una_corrida_sin_los_alias(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    (c,) = await _filas(sistema, "SELECT * FROM corrida_pronostico")
    assert (c.estado, c.supera_linea_base, c.modelo) == ("completada", True, dominio.MODELO)
    assert c.semana_inicio.isoformat() == await _semana(sistema)
    assert len(c.metricas["pliegues"]) == 6
    assert c.metricas["mape_modelo"] < c.metricas["mape_linea_base"]
    (n,) = await _filas(sistema, "SELECT count(*) AS n FROM historial_funcion")
    assert n.n == 104 * 7 * 42 * 5
    alias = {UUID(i) for i in (await sistema.semilla())["funciones"].values()}
    con = {f.funcion_id for f in await _filas(sistema, "SELECT funcion_id FROM pronostico_funcion")}
    assert con and not con & alias  # V03 §3.6
    # La semana ya esta cubierta: el worker no corre otra que pronosticaria los alias.
    (e,) = await _filas(
        sistema, "SELECT * FROM ejecucion_trabajo WHERE nombre = 'pronostico_semanal'"
    )
    ahora = sistema.app.state.reloj.ahora()
    assert e.ultima_ejecucion_en == worker.HORA_PRONOSTICO.ultima_hasta(ahora)


async def test_rutas_alcance_y_corrida_pedida(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    sedes = (await sistema.semilla())["sedes"]
    semana = await _semana(sistema)
    ger, ope = await sistema.personal(GER), await sistema.personal(OPE_LOL)

    r = await ope.get("/admin/pronosticos/funciones", params={"semana_inicio": semana})
    assert r.status_code == 200, r.text
    assert r.json()["items"] and {i["sede_id"] for i in r.json()["items"]} == {sedes["LOL"]}
    for ruta in ("funciones", "dulceria"):
        r = await ope.get(
            f"/admin/pronosticos/{ruta}", params={"semana_inicio": semana, "sede_id": sedes["CUS"]}
        )
        assert r.json()["codigo"] == "SIN_PERMISO"
    r = await ger.get("/admin/pronosticos/dulceria", params={"semana_inicio": semana})
    assert {i["sede_id"] for i in r.json()["items"]} == set(sedes.values())  # gerencia: todas
    otra = (await ger.get(
        "/admin/pronosticos/funciones", params={"semana_inicio": "2020-01-02"}
    )).json()  # fmt: skip
    assert otra == {"corrida": None, "items": []}

    r = await ger.post("/admin/pronosticos/corridas", json={"semana_inicio": "2026-11-20"})
    assert r.json()["codigo"] == "VALIDACION"  # no es jueves
    r = await ger.post("/admin/pronosticos/corridas", json={"semana_inicio": semana})
    assert r.status_code == 202, r.text
    pedida = r.json()["corrida"]
    assert pedida["estado"] == "pendiente"
    otra_vez = await ger.post("/admin/pronosticos/corridas", json={"semana_inicio": semana})
    assert otra_vez.json()["corrida"]["id"] == pedida["id"]  # una pendiente por semana

    assert await pronostico.procesar_pendientes(sistema.bd, sistema.app.state.reloj) == 1
    lista = (await ger.get("/admin/pronosticos/corridas")).json()["items"]
    assert lista[0]["id"] == pedida["id"] and lista[0]["estado"] == "completada"
    assert lista[0]["metricas"]["modelo"]["reutilizado"] is True  # mismo historial
    r = await ger.get("/admin/pronosticos/funciones", params={"semana_inicio": semana})
    assert r.json()["corrida"]["id"] == pedida["id"]
    alias = set((await sistema.semilla())["funciones"].values())
    assert alias & {i["funcion_id"] for i in r.json()["items"]}  # la nueva incluye los alias


async def _adulto(sistema: Sistema, funcion_id: UUID) -> str:
    claves = await sistema.app.state.redis.keys("kc:cache:*")
    if claves:
        await sistema.app.state.redis.delete(*claves)
    r = await sistema.navegador().get(f"/funciones/{funcion_id}")
    precio: str = r.json()["precios"]["regular"]["adulto"]
    return precio


async def test_precios_usan_la_ultima_corrida_que_supera_la_linea_base(sistema: Sistema) -> None:
    """CA-RF-GER-02-2 y E09 §15.3 paso 4."""
    await sistema.reinicio("base")
    (f,) = await _filas(
        sistema,
        "SELECT pf.funcion_id, pf.ocupacion_esperada FROM pronostico_funcion pf "
        "JOIN funcion fu ON fu.id = pf.funcion_id JOIN sala s ON s.id = fu.sala_id "
        "JOIN sede se ON se.id = fu.sede_id WHERE se.codigo = 'LOL' AND s.tipo = 'regular' "
        "AND fu.formato = '2D' AND extract(isodow FROM fu.inicia_en AT TIME ZONE "
        "'America/Lima') = 4 AND extract(hour FROM fu.inicia_en AT TIME ZONE 'America/Lima') "
        "= 17 ORDER BY fu.inicia_en LIMIT 1",
    )  # jueves 17:00: ninguna otra regla aplica
    esperado = "15.50" if f.ocupacion_esperada <= Decimal("0.30") else "18.00"
    assert await _adulto(sistema, f.funcion_id) == esperado

    async def corrida(ocupacion: str, supera: bool) -> None:
        c = uuid6.uuid7()
        ahora = sistema.app.state.reloj.ahora() + timedelta(seconds=1)
        async with sistema.bd.transaccion() as s:
            await s.execute(
                text(
                    "INSERT INTO corrida_pronostico VALUES (:c, :sem, :a, 'completada', 'x', "
                    "CAST(:m AS jsonb), :s)"
                ),
                {"c": c, "sem": dominio.semana_siguiente(ahora), "a": ahora,
                 "m": json.dumps({"pliegues": []}), "s": supera},
            )  # fmt: skip
            await s.execute(
                text("INSERT INTO pronostico_funcion VALUES (:c, :f, 1.0, :o)"),
                {"c": c, "f": f.funcion_id, "o": Decimal(ocupacion)},
            )

    await corrida("0.200", supera=False)  # no supera: los precios la ignoran
    assert await _adulto(sistema, f.funcion_id) == esperado
    await corrida("0.200", supera=True)
    assert await _adulto(sistema, f.funcion_id) == "15.50"  # 18,00 × 0,85 = 15,30
    await corrida("0.310", supera=True)
    assert await _adulto(sistema, f.funcion_id) == "18.00"


async def test_sin_historial(sistema: Sistema) -> None:
    """Escenario vacio: el trabajo semanal no crea corrida; una pedida falla y se guarda igual."""
    await sistema.reinicio("vacio")
    ctx = worker.ContextoTrabajo(
        bd=sistema.bd,
        reloj=sistema.app.state.reloj,
        fallas=sistema.app.state.fallas,
        redis=sistema.app.state.redis,
    )
    await pronostico.pronostico_semanal(ctx)
    assert await _filas(sistema, "SELECT id FROM corrida_pronostico") == []
    hecha = await pronostico.ejecutar_corrida(
        sistema.bd, sistema.app.state.reloj, dominio.semana_siguiente(ctx.reloj.ahora()), 30
    )
    assert (hecha["estado"], hecha["supera_linea_base"]) == ("fallida", False)
    assert hecha["metricas"] == {"error": "ValueError", "pliegues": []}


async def test_prueba_trabajos_pronostico_semanal(sistema: Sistema) -> None:
    """``/api/prueba/trabajos/pronostico_semanal`` espera a que la corrida termine (V03 §2)."""
    await sistema.reinicio("base")
    r = await sistema.http.post("/api/prueba/trabajos/pronostico_semanal")
    assert r.status_code == 200, r.text
    filas = await _filas(sistema, "SELECT estado FROM corrida_pronostico ORDER BY ejecutada_en")
    assert [f.estado for f in filas] == ["completada", "completada"]
