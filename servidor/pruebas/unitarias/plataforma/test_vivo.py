"""Eventos en vivo sin Redis: cola, agrupacion, flujo SSE y validaciones (E08 §3)."""

import asyncio
import json
import uuid
from typing import Any

import httpx
import pytest

from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.vivo import (
    LATIDO,
    Conexion,
    IdentidadVivo,
    Repartidor,
    Vivo,
    flujo,
    formatear,
)
from kuntur.principal import crear_app


def _canal(tipo: str = "funcion") -> str:
    return f"{tipo}:{uuid.uuid4()}"


def _mensajes(conexion: Conexion) -> list[Any]:
    salida = []
    while not conexion.cola.empty():
        salida.append(conexion.cola.get_nowait())
    return salida


def test_formato_sse() -> None:
    assert formatear(17, "fin", {"canal": "c", "motivo": "ñ"}) == (
        'id: 17\nevent: fin\ndata: {"canal":"c","motivo":"ñ"}\n\n'.encode()
    )


def test_cola_llena_se_vacia_y_pide_resincronizar() -> None:
    a, b = _canal(), _canal("compra")
    con = Conexion(canales=(a, b), sesion_id="s", tamano_cola=256)
    for i in range(256):
        con.entregar(("compra.actualizada", {"canal": b, "i": i}))
    con.entregar(("compra.actualizada", {"canal": b, "i": 256}))
    assert _mensajes(con) == [
        ("resincronizar", {"canal": a, "motivo": "mensajes_perdidos"}),
        ("resincronizar", {"canal": b, "motivo": "mensajes_perdidos"}),
    ]
    assert con.descartes == 1


async def test_agrupa_cambios_de_asientos_cada_500_ms() -> None:
    rep = Repartidor(redis=None, agrupacion_seg=0.05)
    canal = _canal()
    con = Conexion(canales=(canal,), sesion_id="s")
    rep.registrar(con)
    rep.recibir(
        canal,
        "asientos.cambiados",
        {"cambios": [{"asiento_id": "a1", "estado": "apartado", "version": 5}]},
    )
    rep.recibir(
        canal,
        "asientos.cambiados",
        {"cambios": [{"asiento_id": "a2", "estado": "apartado", "version": 3}]},
    )
    # Un cambio viejo del mismo asiento no pisa al nuevo.
    rep.recibir(
        canal,
        "asientos.cambiados",
        {"cambios": [{"asiento_id": "a1", "estado": "libre", "version": 4}]},
    )
    rep.recibir(
        canal,
        "asientos.cambiados",
        {"cambios": [{"asiento_id": "a2", "estado": "vendido", "version": 4}]},
    )
    assert con.cola.empty()
    await asyncio.sleep(0.1)
    (mensaje,) = _mensajes(con)
    assert mensaje[0] == "asientos.cambiados"
    assert mensaje[1]["canal"] == canal
    assert sorted(mensaje[1]["cambios"], key=lambda c: c["asiento_id"]) == [
        {"asiento_id": "a1", "estado": "apartado", "version": 5},
        {"asiento_id": "a2", "estado": "vendido", "version": 4},
    ]


async def test_otros_eventos_salen_al_instante_y_solo_a_su_canal() -> None:
    rep = Repartidor(redis=None)
    c1, c2 = _canal("compra"), _canal("compra")
    uno = Conexion(canales=(c1,), sesion_id="s1")
    dos = Conexion(canales=(c2,), sesion_id="s2")
    rep.registrar(uno)
    rep.registrar(dos)
    rep.recibir(c1, "compra.actualizada", {"estado": "completada"})
    rep.recibir(_canal("compra"), "compra.actualizada", {"estado": "x"})  # nadie escucha
    assert _mensajes(uno) == [("compra.actualizada", {"estado": "completada", "canal": c1})]
    assert _mensajes(dos) == []
    rep.quitar(uno)
    rep.recibir(c1, "compra.actualizada", {"estado": "completada"})
    assert _mensajes(uno) == []


def test_maximo_tres_conexiones_por_sesion() -> None:
    rep = Repartidor(redis=None)
    conexiones = [Conexion(canales=(_canal(),), sesion_id="s") for _ in range(3)]
    for c in conexiones:
        rep.registrar(c)
    with pytest.raises(ErrorDeNegocio) as exc:
        rep.registrar(Conexion(canales=(_canal(),), sesion_id="s"))
    assert exc.value.codigo == "LIMITE_DE_PETICIONES"
    rep.registrar(Conexion(canales=(_canal(),), sesion_id="otra"))
    rep.quitar(conexiones[0])
    rep.registrar(Conexion(canales=(_canal(),), sesion_id="s"))


class _Peticion:
    pass


async def _leer(gen: Any, n: int, tiempo: float = 2.0) -> list[bytes]:
    salida = []
    async with asyncio.timeout(tiempo):
        async for parte in gen:
            salida.append(parte)
            if len(salida) == n:
                break
    return salida


def _evento(parte: bytes) -> tuple[str, dict[str, Any]]:
    lineas = parte.decode().strip().split("\n")
    return lineas[1].removeprefix("event: "), json.loads(lineas[2].removeprefix("data: "))


async def test_flujo_resincroniza_al_conectar_y_entrega_con_consecutivo() -> None:
    vivo = Vivo(redis=None)
    a, b = _canal(), _canal("cuenta")
    con = Conexion(canales=(a, b), sesion_id="s")
    vivo.repartidor.registrar(con)
    gen = flujo(vivo, con, _Peticion())  # type: ignore[arg-type]
    partes = await _leer(gen, 2)
    assert [_evento(p) for p in partes] == [
        ("resincronizar", {"canal": a, "motivo": "conexion"}),
        ("resincronizar", {"canal": b, "motivo": "conexion"}),
    ]
    vivo.repartidor.recibir(b, "notificacion.nueva", {"id": "n1", "tipo": "x", "titulo": "t"})
    (parte,) = await _leer(gen, 1)
    assert parte.startswith(b"id: 3\n")
    assert _evento(parte)[0] == "notificacion.nueva"
    await gen.aclose()
    assert vivo.repartidor.conexiones == 0  # al cerrar, la conexion se quita


async def test_latido_y_fin_por_duracion_maxima() -> None:
    vivo = Vivo(redis=None)
    canal = _canal()
    con = Conexion(canales=(canal,), sesion_id="s")
    vivo.repartidor.registrar(con)
    gen = flujo(vivo, con, _Peticion(), latido_seg=0.05, duracion_maxima_seg=0.18)  # type: ignore[arg-type]
    partes = [p async for p in gen]
    assert _evento(partes[0])[0] == "resincronizar"
    assert LATIDO in partes
    assert _evento(partes[-1]) == ("fin", {"canal": canal, "motivo": "duracion_maxima"})


async def test_reverificacion_cierra_con_pase_vencido_o_sesion_cerrada() -> None:
    estado = {"pase": True, "sesion": True}

    async def identificar(_: Any) -> IdentidadVivo:
        if not estado["sesion"]:
            raise ErrorDeNegocio("NO_AUTENTICADO")
        return IdentidadVivo("s")

    async def funcion(_: IdentidadVivo, __: str) -> None:
        if not estado["pase"]:
            raise ErrorDeNegocio("PASE_REQUERIDO")

    for clave, motivo in (("pase", "pase_vencido"), ("sesion", "sesion_cerrada")):
        estado.update(pase=True, sesion=True)
        vivo = Vivo(redis=None)
        vivo.configurar_acceso(identificar, {"funcion": funcion})
        canal = _canal()
        con = Conexion(canales=(canal,), sesion_id="s")
        estado[clave] = False
        gen = flujo(vivo, con, _Peticion(), reverificacion_seg=0.05)  # type: ignore[arg-type]
        partes = [p async for p in gen]
        assert _evento(partes[-1]) == ("fin", {"canal": canal, "motivo": motivo})


@pytest.fixture
async def cliente() -> Any:
    app = crear_app()

    async def identificar(request: Any) -> IdentidadVivo:
        return IdentidadVivo(sesion_id="s")

    async def permitir(_: IdentidadVivo, __: str) -> None:
        return None

    app.state.vivo.configurar_acceso(identificar, {"compra": permitir})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://p") as c:
        yield c


async def test_ruta_sin_sesion_es_no_autenticado() -> None:
    app = crear_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://p") as c:
        r = await c.get("/api/v1/eventos", params={"canal": _canal("compra")})
    assert r.status_code == 401
    assert r.json()["codigo"] == "NO_AUTENTICADO"


@pytest.mark.parametrize(
    ("canales", "estado", "codigo"),
    [
        ([], 422, "VALIDACION"),
        ([_canal("compra") for _ in range(5)], 422, "VALIDACION"),
        (["compra:no-es-uuid"], 422, "VALIDACION"),
        (["boleta:" + str(uuid.uuid4())], 422, "VALIDACION"),
        ([_canal("aforo")], 403, "SIN_PERMISO"),  # tipo sin autorizador: se niega
    ],
)
async def test_ruta_valida_canales(
    cliente: httpx.AsyncClient, canales: list[str], estado: int, codigo: str
) -> None:
    r = await cliente.get("/api/v1/eventos", params={"canal": canales})
    assert r.status_code == estado
    assert r.json()["codigo"] == codigo


def test_publicar_rechaza_tipos_y_canales_invalidos() -> None:
    vivo = Vivo(redis=None)
    with pytest.raises(ValueError):
        asyncio.run(vivo.publicar(_canal(), "asientos.movidos", {}))
    with pytest.raises(ValueError):
        asyncio.run(vivo.publicar(_canal(), "fin", {}))
    with pytest.raises(ErrorDeNegocio):
        asyncio.run(vivo.publicar("funcion:1", "funcion.agotada", {}))
    with pytest.raises(ValueError):
        vivo.configurar_acceso(lambda r: None, {"sala": lambda i, c: None})  # type: ignore[arg-type,return-value,dict-item]
