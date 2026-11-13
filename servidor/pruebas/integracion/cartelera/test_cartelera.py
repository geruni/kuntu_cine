"""Cartelera y busqueda publicas (T-012, E07 §4) sobre la semilla ``base``."""

import re
from datetime import date, datetime, time, timedelta
from typing import Any

from kuntur.catalogo.dominio import ZONA
from pruebas.integracion.cuentas.conftest import Navegador, Sistema

DINERO = re.compile(r"^\d{1,7}\.\d{2}$")


def _lima(texto: str) -> datetime:
    valor = datetime.fromisoformat(texto)
    assert valor.utcoffset() == timedelta(hours=-5), texto
    return valor.astimezone(ZONA)


async def _todas(n: Navegador, params: dict[str, Any]) -> list[Any]:
    items: list[Any] = []
    while True:
        r = await n.get("/funciones", params=params)
        assert r.status_code == 200, r.text
        items.extend(r.json()["items"])
        if not r.json()["cursor_siguiente"]:
            return items
        params = {**params, "cursor": r.json()["cursor_siguiente"]}


async def _base(sistema: Sistema) -> tuple[Navegador, dict[str, Any], date]:
    await sistema.reinicio("base")
    semilla = await sistema.semilla()
    n = sistema.navegador()
    r = await n.get(f"/funciones/{semilla['funciones']['fn_normal']}")
    dia = _lima(r.json()["inicia_en"]).date()
    return n, semilla, dia


async def test_listados_filtros_y_busqueda(sistema: Sistema) -> None:
    n, semilla, dia = await _base(sistema)
    lol, cus = semilla["sedes"]["LOL"], semilla["sedes"]["CUS"]
    f = semilla["funciones"]

    r = await n.get("/sedes")
    assert r.headers["cache-control"] == "public, max-age=300"
    assert {s["codigo"] for s in r.json()["items"]} == {"LOL", "SMG", "SUR", "AQP", "TRU", "CUS"}

    tres_d = await _todas(n, {"sede_id": lol, "fecha": dia.isoformat(), "formato": "3D"})
    assert f["fn_3d"] in {x["id"] for x in tres_d}
    for x in tres_d:
        assert (x["sede"]["codigo"], x["formato"]) == ("LOL", "3D")
        assert _lima(x["inicia_en"]).date() == dia
        assert x["venta_web_abierta"] is True and DINERO.match(x["precio_desde"])

    noche = await _todas(
        n, {"sede_id": lol, "fecha": dia.isoformat(), "hora_desde": "19:00", "hora_hasta": "23:59"}
    )
    assert {_lima(x["inicia_en"]).time() for x in noche} == {time(20), time(23)}
    for x in await _todas(n, {"sede_id": cus, "hora_desde": "19:00"}):
        assert _lima(x["inicia_en"]).time() >= time(19)

    r = await n.get("/cartelera", params={"sede_id": lol, "fecha": dia.isoformat()})
    assert r.headers["cache-control"] == "public, max-age=30"
    ids = {x["id"] for p in r.json()["peliculas"] for x in p["funciones"]}
    assert f["fn_normal"] in ids and f["fn_programada"] not in ids
    assert (await n.get("/cartelera")).status_code == 422

    def primero(cuerpo: Any) -> str:
        return str(cuerpo["items"][0]["id"])

    pelis = semilla["peliculas"]
    assert (
        primero((await n.get("/peliculas", params={"q": "gaurdianes del titikaka"})).json())
        == pelis["titicaca"]
    )
    assert (
        primero((await n.get("/peliculas", params={"q": "EL ÚLTIMO QUÍPU"})).json())
        == pelis["quipu"]
    )
    avdes = (await n.get("/peliculas", params={"q": "avdes"})).json()["items"]
    assert pelis["andes"] in {p["id"] for p in avdes}
    assert (await n.get("/peliculas", params={"q": "xyzwq"})).json()["items"] == []
    assert len((await n.get("/peliculas")).json()["items"]) == 8


async def test_ficha_detalle_y_precios(sistema: Sistema) -> None:
    n, semilla, dia = await _base(sistema)
    f = semilla["funciones"]
    ahora = datetime.fromisoformat((await sistema.http.get("/api/prueba/reloj")).json()["ahora"])

    ficha = (await n.get(f"/peliculas/{semilla['peliculas']['andes']}")).json()
    assert ficha["pelicula"]["duracion_min"] == 124 and ficha["preventa"] is None
    assert ficha["funciones"]
    for x in ficha["funciones"]:
        assert (
            x["estado"] in ("en_venta", "en_preventa")
            and datetime.fromisoformat(x["inicia_en"]) > ahora
        )
        assert 0 <= x["disponibilidad"]["libres"] <= x["disponibilidad"]["capacidad"]
    filtrada = await n.get(
        f"/peliculas/{semilla['peliculas']['andes']}",
        params={"sede_id": semilla["sedes"]["LOL"], "fecha": dia.isoformat()},
    )
    assert {f["fn_normal"], f["fn_segunda"]} <= {x["id"] for x in filtrada.json()["funciones"]}
    excluidas = {f["fn_empezada"], f["fn_programada"], f["fn_tardia"]}
    for alias, pid in semilla["peliculas"].items():
        cuerpo = (await n.get(f"/peliculas/{pid}")).json()
        assert not excluidas & {x["id"] for x in cuerpo["funciones"]}, alias

    detalle = await n.get(f"/funciones/{f['fn_normal']}")
    assert detalle.headers["cache-control"] == "public, max-age=10"
    d = detalle.json()
    assert d["ambito_fila"] == "general" and d["limites"]["max_asientos_por_compra"] == 10
    # V03 §3.4: el dia D a las 17:00 no aplica ninguna regla; los reducidos son el 30 %.
    assert d["precios"] == {
        "regular": {
            "adulto": "18.00",
            **dict.fromkeys(("nino", "adulto_mayor", "discapacidad"), "12.50"),
        }
    }
    assert d["precio_desde"] == "12.50"
    assert d["aviso_menores"] is None and d["disponibilidad"] == {"libres": 150, "capacidad": 150}
    esperado = {
        "fn_3d": ("regular", "22.00"),
        "fn_prime": ("prime", "35.00"),
        "fn_cusco": ("regular", "15.00"),
    }
    for alias, (clase, precio) in esperado.items():
        assert (await n.get(f"/funciones/{f[alias]}")).json()["precios"][clase]["adulto"] == precio
    apt = (await n.get(f"/funciones/{f['fn_ingreso']}")).json()
    assert apt["pelicula"]["clasificacion"] == "APT" and apt["aviso_menores"]
    programada = (await n.get(f"/funciones/{f['fn_programada']}")).json()
    assert (programada["estado"], programada["venta_web_abierta"]) == ("programada", False)
    assert (await n.get("/funciones/00000000-0000-7000-8000-000000000000")).status_code == 404


async def test_paginacion_y_cache(sistema: Sistema) -> None:
    n, semilla, dia = await _base(sistema)
    params = {"sede_id": semilla["sedes"]["LOL"], "fecha": dia.isoformat(), "limite": 7}
    paginado = await _todas(n, params)
    completo = (await n.get("/funciones", params={**params, "limite": 200})).json()["items"]
    assert [x["id"] for x in paginado] == [x["id"] for x in completo]
    assert len(paginado) > 7
    malo = await n.get("/funciones", params={"cursor": "no-es-un-cursor"})
    assert malo.json()["codigo"] == "VALIDACION"

    # Dentro del tiempo de cache, la respuesta no cambia aunque cambie la base (E07 §1).
    funcion = semilla["funciones"]["fn_normal"]
    antes = (await n.get(f"/funciones/{funcion}")).json()
    async with sistema.bd.transaccion() as s:
        from sqlalchemy import text

        await s.execute(
            text("UPDATE funcion SET idioma = 'subtitulada' WHERE id = :f"), {"f": funcion}
        )
    assert (await n.get(f"/funciones/{funcion}")).json() == antes
    claves = [k async for k in sistema.app.state.redis.scan_iter(match="kc:cache:funcion:*")]
    assert claves
    await sistema.app.state.redis.delete(*claves)
    assert (await n.get(f"/funciones/{funcion}")).json()["idioma"] == "subtitulada"
