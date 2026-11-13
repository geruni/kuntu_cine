"""API de apoyo a pruebas contra PostgreSQL y Redis reales (T-007, V03 §2)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import make_url

from kuntur.auditoria import fachada as auditoria
from kuntur.auditoria.fachada import Actor
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import obtener_config
from kuntur.plataforma.fallas import CLAVE_FALLAS
from kuntur.plataforma.reloj import CLAVE_DESFASE
from kuntur.principal import crear_app
from pruebas.integracion.parametros.test_parametros import crear_cuenta

CLAVE = "clave-integracion"
GERENTE = Actor(id=uuid.UUID("0193a000-0000-7000-8000-0000000000cc"), rol="gerencia_comercial")


@pytest.fixture
async def cliente(url_bd: str, url_bd_app: str, url_redis: str) -> AsyncIterator[httpx.AsyncClient]:
    admin = make_url(url_bd)
    config = obtener_config().model_copy(
        update={
            "entorno": "prueba",
            "bd_url": SecretStr(url_bd_app),
            "redis_url": url_redis,
            "clave_prueba": SecretStr(CLAVE),
            "postgres_usuario": admin.username,
            "postgres_clave": SecretStr(str(admin.password)),
        }
    )
    app = crear_app(config)
    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transporte, base_url="http://p", headers={"X-KC-Clave-Prueba": CLAVE}
    ) as c:
        c.app = app  # type: ignore[attr-defined]
        assert (
            await c.post("/api/prueba/reinicio", json={"escenario": "vacio"})
        ).status_code == 200
        yield c
    await app.state.bd.cerrar()
    await app.state.redis.aclose()


def _app(c: httpx.AsyncClient) -> object:
    return c.app  # type: ignore[attr-defined]


async def test_reinicio_vacia_todo_y_restablece(cliente: httpx.AsyncClient) -> None:
    app = _app(cliente)
    bd: BaseDatos = app.state.bd  # type: ignore[attr-defined]
    redis = app.state.redis  # type: ignore[attr-defined]
    ahora = datetime.now(UTC)
    async with bd.transaccion() as s:
        await crear_cuenta(s, GERENTE)
        await parametros.establecer(s, "apartado_duracion_seg", 120, GERENTE, ahora=ahora)
        await outbox.publicar(s, "compra.completada", "c", {}, ahora=ahora)
    await redis.set(CLAVE_DESFASE, "3600")
    await redis.hset(CLAVE_FALLAS, "antes_de_cobrar", "abortar")
    await redis.set("kc:cache:cartelera:x", "1")

    r = await cliente.post("/api/prueba/reinicio", json={"escenario": "vacio"})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["escenario"] == "vacio"
    generado = datetime.fromisoformat(cuerpo["generado_en"])
    assert generado.utcoffset() == timedelta(hours=-5)
    assert abs(generado - datetime.now(UTC)) < timedelta(seconds=5)

    async with bd.transaccion() as s:
        assert (await s.execute(text("SELECT count(*) FROM auditoria"))).scalar_one() == 0
        assert (await s.execute(text("SELECT count(*) FROM outbox_evento"))).scalar_one() == 0
        assert await parametros.valor(s, "apartado_duracion_seg") == 480
        assert await auditoria.verificar_cadena(s) is None
    assert await redis.dbsize() == 0


async def test_reinicio_con_escenario_invalido(cliente: httpx.AsyncClient) -> None:
    r = await cliente.post("/api/prueba/reinicio", json={"escenario": "lleno"})
    assert r.status_code == 422
    assert r.json()["codigo"] == "VALIDACION"


async def test_reloj_solo_avanza(cliente: httpx.AsyncClient) -> None:
    antes = (await cliente.get("/api/prueba/reloj")).json()
    assert antes["desfase_seg"] == 0
    r = await cliente.post("/api/prueba/reloj", json={"avanzar_seg": 600})
    assert r.json()["desfase_seg"] == 600
    salto = datetime.fromisoformat(r.json()["ahora"]) - datetime.fromisoformat(antes["ahora"])
    assert timedelta(seconds=600) <= salto < timedelta(seconds=605)
    assert (await cliente.post("/api/prueba/reloj", json={"desfase_seg": 900})).json()[
        "desfase_seg"
    ] == 900
    r = await cliente.post("/api/prueba/reloj", json={"desfase_seg": 60})
    assert r.status_code == 422
    assert (await cliente.get("/api/prueba/reloj")).json()["desfase_seg"] == 900
    for cuerpo in ({}, {"desfase_seg": 1, "avanzar_seg": 1}, {"avanzar_seg": -5}):
        assert (await cliente.post("/api/prueba/reloj", json=cuerpo)).status_code == 422


async def test_fallas_activar_y_desactivar(cliente: httpx.AsyncClient) -> None:
    r = await cliente.post(
        "/api/prueba/fallas", json={"puntos": {"despues_de_cobrar": "matar:una_vez"}}
    )
    assert r.status_code == 200
    assert r.json() == {"puntos": {"despues_de_cobrar": "matar:una_vez"}}
    fallas = _app(cliente).state.fallas  # type: ignore[attr-defined]
    # La API levanta la falla en caliente (sin "matar" de verdad: se cambia a abortar).
    await cliente.post("/api/prueba/fallas", json={"puntos": {"antes_de_cobrar": "abortar"}})
    from kuntur.plataforma.fallas import FallaInyectada

    with pytest.raises(FallaInyectada):
        await fallas.punto("antes_de_cobrar")
    for malo in ({"no_existe": "abortar"}, {"antes_de_cobrar": "explotar"}):
        assert (await cliente.post("/api/prueba/fallas", json={"puntos": malo})).status_code == 422
    assert (await cliente.delete("/api/prueba/fallas")).json() == {"puntos": {}}
    await fallas.punto("antes_de_cobrar")


async def test_trabajos(cliente: httpx.AsyncClient) -> None:
    app = _app(cliente)
    bd: BaseDatos = app.state.bd  # type: ignore[attr-defined]
    async with bd.transaccion() as s:
        for i in range(3):
            await outbox.publicar(s, "preventa.agotada", str(i), {}, ahora=datetime.now(UTC))
    assert (await cliente.get("/api/prueba/outbox")).json() == {"pendientes": 3, "con_error": 0}
    r = await cliente.post("/api/prueba/trabajos/despachar_outbox")
    assert r.status_code == 200
    assert isinstance(r.json()["duracion_ms"], float)
    assert (await cliente.get("/api/prueba/outbox")).json() == {"pendientes": 0, "con_error": 0}

    assert (await cliente.post("/api/prueba/trabajos/ancla_auditoria")).status_code == 200
    async with bd.transaccion() as s:
        assert (await s.execute(text("SELECT count(*) FROM auditoria_ancla"))).scalar_one() == 1

    r = await cliente.post("/api/prueba/trabajos/no_existe")
    assert r.status_code == 404
    assert r.json()["codigo"] == "NO_ENCONTRADO"


async def test_invariantes(cliente: httpx.AsyncClient, url_bd: str) -> None:
    app = _app(cliente)
    bd: BaseDatos = app.state.bd  # type: ignore[attr-defined]
    assert (await cliente.get("/api/prueba/invariantes")).json() == {"ok": True}
    async with bd.transaccion() as s:
        for i in range(3):
            await auditoria.registrar(
                s, GERENTE, "sede.modificada", "sede", str(i), {"i": i}, ahora=datetime.now(UTC)
            )
    assert (await cliente.get("/api/prueba/invariantes")).json() == {"ok": True}
    # Un dueno altera la auditoria: INV-17 lo detecta en el seq correcto.
    admin = BaseDatos(url_bd)
    async with admin.transaccion() as s:
        await s.execute(text("SET LOCAL session_replication_role = replica"))
        await s.execute(text("UPDATE auditoria SET datos = '{\"i\": 9}' WHERE seq = 2"))
    await admin.cerrar()
    assert (await cliente.get("/api/prueba/invariantes")).json() == {
        "ok": False,
        "violaciones": [{"id": "INV-17", "filas": [["2"]]}],
    }
