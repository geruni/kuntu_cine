"""Apartar, liberar, expirar y el mapa de punta a punta (T-018; E09 §3–4, E07 §4.2, §6, RNF-FIA-01).

Con PostgreSQL y Redis reales. Las funciones de la semilla ``base`` ya tienen precios (T-017).
"""

import asyncio
import random
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text

from pruebas.integracion.cuentas.conftest import Navegador, Sistema


async def _clientes(sistema: Sistema, n: int, prefijo: str) -> list[Navegador]:
    correos = [f"{prefijo}{i}@prueba.kuntur" for i in range(n)]
    r = await sistema.http.post("/api/prueba/sesiones", json={"correos": correos})
    assert r.status_code == 200, r.text
    navegadores = []
    for item in r.json()["items"]:
        nav = sistema.navegador()
        nav.cookies = {"kc_sesion": item["cookie_sesion"], "kc_csrf": item["csrf"]}
        nav.cuenta_id = item["cuenta_id"]  # type: ignore[attr-defined]
        navegadores.append(nav)
    return navegadores


async def _pases(sistema: Sistema, navs: list[Navegador], ambito: str = "general") -> None:
    ids = [n.cuenta_id for n in navs]  # type: ignore[attr-defined]
    r = await sistema.http.post("/api/prueba/pases", json={"ambito": ambito, "cuenta_ids": ids})
    assert r.status_code == 200, r.text


async def _preparar(
    sistema: Sistema, n: int, prefijo: str
) -> tuple[str, list[Navegador], dict[str, str]]:
    await sistema.reinicio("base")
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    navs = await _clientes(sistema, n, prefijo)
    await _pases(sistema, navs)
    m = (await navs[0].get(f"/funciones/{fn}/mapa")).json()
    return fn, navs, {a["etiqueta"]: a["id"] for a in m["asientos"]}


async def _apartar(n: Navegador, fn: str, ids: list[str]) -> Any:
    return await n.post("/apartados", json={"funcion_id": fn, "asiento_ids": ids})


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def _invariantes(sistema: Sistema) -> None:
    r = await sistema.http.get("/api/prueba/invariantes")
    assert r.json()["ok"] is True, r.text


async def test_200_corrutinas_por_el_mismo_asiento_gana_una(sistema: Sistema) -> None:
    fn, navs, ids = await _preparar(sistema, 200, "mismo")
    resultados = await asyncio.gather(*(_apartar(n, fn, [ids["G-5"]]) for n in navs))
    codigos = [r.status_code for r in resultados]
    assert codigos.count(201) == 1, sorted(codigos)
    assert {r.json()["codigo"] for r in resultados if r.status_code != 201} == {
        "ASIENTO_NO_DISPONIBLE"
    }
    assert await _uno(sistema, "SELECT count(*) FROM apartado") == 1
    await _invariantes(sistema)


async def test_selecciones_solapadas_sin_interbloqueo_ni_doble_asiento(sistema: Sistema) -> None:
    fn, navs, ids = await _preparar(sistema, 120, "solapa")
    azar = random.Random(7)  # noqa: S311  # solo reparte los pedidos de la prueba
    pedidos = []
    for n in navs:
        fila = azar.choice("CDEFGH")
        inicio = azar.randint(5, 9)
        etiquetas = [f"{fila}-{k}" for k in range(inicio, inicio + 3)]
        azar.shuffle(etiquetas)  # orden distinto en cada peticion: el bloqueo ordena por id
        pedidos.append(_apartar(n, fn, [ids[e] for e in etiquetas]))
    resultados = await asyncio.gather(*pedidos)
    assert all(r.status_code < 500 for r in resultados), [r.text for r in resultados][:3]
    vistos: set[str] = set()
    for r in resultados:
        if r.status_code == 201:
            for a in r.json()["asientos"]:
                assert a["asiento_id"] not in vistos
                vistos.add(a["asiento_id"])
    assert vistos
    apartados = await _uno(
        sistema,
        "SELECT count(*) FROM asiento_funcion WHERE funcion_id = :f AND estado = 'apartado'",
        f=fn,
    )
    assert apartados == len(vistos)
    await _invariantes(sistema)


async def test_apartar_mapa_reglas_y_cancelar(sistema: Sistema) -> None:
    fn, (a, b), ids = await _preparar(sistema, 2, "reglas")
    r = await _apartar(a, fn, [ids["C-1"], ids["C-2"]])
    assert r.status_code == 201, r.text
    ap = r.json()
    creado, vence = (datetime.fromisoformat(ap[k]) for k in ("creado_en", "vence_en"))
    assert vence - creado == timedelta(seconds=480)
    assert ap["asientos"][0]["precios_por_tipo"]["adulto"] in ("18.00", "12.50")
    fila = await _uno(
        sistema,
        "SELECT detalle_precio->>'version_precios_id' FROM apartado_asiento LIMIT 1",
    )
    assert fila == (await sistema.semilla())["version_precios_id"]

    m = (await a.get(f"/funciones/{fn}/mapa")).json()
    por = {x["etiqueta"]: x for x in m["asientos"]}
    assert (por["C-1"]["estado"], por["C-1"]["version"]) == ("apartado", 1)
    assert m["mi_apartado"]["id"] == ap["id"]
    assert m["sala"] == {"filas": list("ABCDEFGHIJ"), "columnas": 17}
    assert (await b.get(f"/funciones/{fn}/mapa")).json()["mi_apartado"] is None

    # E09 §3, en orden: cantidad, restringidos, disponibilidad, aislado; RN-12.
    once = [ids[f"D-{k}"] for k in range(1, 12)]
    casos = [
        ([], "LIMITE_ASIENTOS"),
        (once, "LIMITE_ASIENTOS"),
        ([ids["D-1"], ids["D-1"]], "LIMITE_ASIENTOS"),
        ([ids["J-2"]], "ASIENTO_RESTRINGIDO"),
        ([ids["C-1"], ids["C-3"]], "ASIENTO_NO_DISPONIBLE"),
        ([ids["C-3"]], "ASIENTO_AISLADO"),  # deja solo a C-4 (borde)
    ]
    for pedido, codigo in casos:
        r = await _apartar(b, fn, pedido)
        assert r.json()["codigo"] == codigo, (pedido, r.text)
    r = await _apartar(b, fn, [ids["C-1"], ids["C-3"]])
    assert r.json()["datos"]["asiento_ids"] == [ids["C-1"]]
    r = await _apartar(a, fn, [ids["E-12"]])
    assert r.json()["codigo"] == "APARTADO_ACTIVO_EXISTENTE"

    # Un apartado ajeno no existe; el propio se cancela una vez.
    assert (await b.get(f"/apartados/{ap['id']}")).json()["codigo"] == "NO_ENCONTRADO"
    assert (await b.delete(f"/apartados/{ap['id']}")).json()["codigo"] == "NO_ENCONTRADO"
    assert (await a.delete(f"/apartados/{ap['id']}")).status_code == 204
    assert (await a.get(f"/apartados/{ap['id']}")).json()["estado"] == "cancelado"
    assert (await a.delete(f"/apartados/{ap['id']}")).json()["codigo"] == "ESTADO_INVALIDO"
    m = (await a.get(f"/funciones/{fn}/mapa")).json()
    por = {x["etiqueta"]: x for x in m["asientos"]}
    assert (por["C-1"]["estado"], por["C-1"]["version"]) == ("libre", 2)
    assert (
        await _uno(sistema, "SELECT count(*) FROM outbox_evento WHERE tipo LIKE 'apartado.%'") == 2
    )
    await _invariantes(sistema)


async def test_pase_venta_y_taquilla(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    f = (await sistema.semilla())["funciones"]
    (sin,) = await _clientes(sistema, 1, "sinpase")
    assert (await sin.get(f"/funciones/{f['fn_normal']}/mapa")).json()["codigo"] == (
        "PASE_REQUERIDO"
    )
    r = await _apartar(sin, f["fn_normal"], [])
    assert r.json()["codigo"] in ("PASE_REQUERIDO", "LIMITE_ASIENTOS"), r.text
    await _pases(sistema, [sin])
    for alias in ("fn_empezada", "fn_programada"):
        r = await _apartar(sin, f[alias], ["00000000-0000-7000-8000-000000000000"])
        assert r.json()["codigo"] == "VENTA_CERRADA", (alias, r.text)

    cajero = await sistema.personal("cajero.lol@prueba.kuntur")
    m = await cajero.get(f"/funciones/{f['fn_normal']}/mapa")
    assert m.status_code == 200 and m.json()["mi_apartado"] is None
    assert (await cajero.get(f"/funciones/{f['fn_cusco']}/mapa")).json()["codigo"] == (
        "SIN_PERMISO"
    )
    r = await _apartar(cajero, f["fn_normal"], [m.json()["asientos"][0]["id"]])
    assert r.json()["codigo"] == "TURNO_CAJA_REQUERIDO"
    # Gerencia ve el mapa desde T-045 (cortesia.emitir, duda 299); finanzas no vende ni bloquea.
    finanzas = await sistema.personal("finanzas@prueba.kuntur")
    assert (await finanzas.get(f"/funciones/{f['fn_normal']}/mapa")).json()["codigo"] == (
        "SIN_PERMISO"
    )


async def test_expirar_apartados(sistema: Sistema) -> None:
    fn, (a,), ids = await _preparar(sistema, 1, "vence")
    ap = (await _apartar(a, fn, [ids["D-1"], ids["D-2"]])).json()
    r = await sistema.http.post("/api/prueba/trabajos/expirar_apartados")
    assert r.status_code == 200, r.text
    assert (await a.get(f"/apartados/{ap['id']}")).json()["estado"] == "activo"

    await sistema.avanzar(481)
    await sistema.http.post("/api/prueba/trabajos/expirar_apartados")
    assert (await a.get(f"/apartados/{ap['id']}")).json()["estado"] == "vencido"
    libres = await _uno(
        sistema,
        "SELECT count(*) FROM asiento_funcion WHERE funcion_id = :f AND estado = 'libre'",
        f=fn,
    )
    assert libres == 150
    # Correr de nuevo no hace nada (idempotente).
    await sistema.http.post("/api/prueba/trabajos/expirar_apartados")
    assert (
        await _uno(sistema, "SELECT count(*) FROM outbox_evento WHERE tipo = 'apartado.liberado'")
        == 1
    )
    await _invariantes(sistema)


async def test_el_apartado_congela_el_precio(sistema: Sistema) -> None:
    """RF-GER-07: el apartado guarda el precio del momento; uno nuevo usa el vigente."""
    fn, (a, b), ids = await _preparar(sistema, 2, "congela")
    primero = (await _apartar(a, fn, [ids["C-15"]])).json()
    adulto = primero["asientos"][0]["precios_por_tipo"]["adulto"]
    async with sistema.bd.transaccion() as s:
        await s.execute(text("UPDATE precio_base SET monto_centimos = monto_centimos + 500, "
                             "techo_centimos = techo_centimos + 500"))  # fmt: skip
    otra = (await a.get(f"/apartados/{primero['id']}")).json()
    assert otra["asientos"][0]["precios_por_tipo"]["adulto"] == adulto
    nuevo = (await _apartar(b, fn, [ids["D-15"]])).json()
    subido = nuevo["asientos"][0]["precios_por_tipo"]["adulto"]
    assert float(subido) == float(adulto) + 5
