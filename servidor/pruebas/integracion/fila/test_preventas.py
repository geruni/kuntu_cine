"""Preventas de punta a punta con PostgreSQL y Redis reales (T-037; E09 §3, §6.3–6.5; E07 §5).

El trabajo ``admitir_fila`` se corre a mano (``POST /api/prueba/trabajos/admitir_fila``): asi se ve
el estado entre la apertura en Redis y la de PostgreSQL. Los asientos se sacan de la venta con
``bloqueado`` (no son ni libres ni apartados), sin pasar por la pasarela.
"""

import asyncio
import uuid
from typing import Any

import pytest
from sqlalchemy import text

from kuntur.fila import servicio
from kuntur.fila.servicio import GENERAL, Configuracion
from pruebas.integracion.cuentas.conftest import Navegador, Sistema

GERENTE = "gerente1@prueba.kuntur"


@pytest.fixture(autouse=True)
async def _base(sistema: Sistema) -> None:
    await sistema.reinicio("base")


# --- apoyo -------------------------------------------------------------------------------------


async def _clientes(sistema: Sistema, n: int, prefijo: str) -> list[Navegador]:
    marca = uuid.uuid4().hex[:6]
    correos = [f"{prefijo}{marca}{i}@prueba.kuntur" for i in range(n)]
    r = await sistema.http.post("/api/prueba/sesiones", json={"correos": correos})
    assert r.status_code == 200, r.text
    navegadores = []
    for item in r.json()["items"]:
        nav = sistema.navegador()
        nav.cookies = {"kc_sesion": item["cookie_sesion"], "kc_csrf": item["csrf"]}
        nav.cuenta_id = item["cuenta_id"]  # type: ignore[attr-defined]
        navegadores.append(nav)
    return navegadores


async def _pases(sistema: Sistema, navs: list[Navegador], ambito: str) -> None:
    ids = [n.cuenta_id for n in navs]  # type: ignore[attr-defined]
    r = await sistema.http.post("/api/prueba/pases", json={"ambito": ambito, "cuenta_ids": ids})
    assert r.status_code == 200, r.text


async def _funcion(
    sistema: Sistema, pelicula: str, dia: int, *, con_preventa: bool = True, **preventa: Any
) -> dict[str, Any]:
    """Una funcion ``programada`` en la sala Prime de LOL (60 butacas), lejos de la cartelera
    semilla; con su propia preventa salvo ``con_preventa=False``."""
    cuerpo: dict[str, Any] = {
        "pelicula": pelicula,
        "sede_codigo": "LOL",
        "sala_numero": 9,
        "inicia_en_seg": (30 + dia) * 86400 + 3600,
        "estado": "programada",
    }
    if con_preventa:
        cuerpo["preventa"] = {
            "inicia_en_seg": 0,
            "ritmo_admision_por_min": 60,
            "max_asientos_por_compra": 10,
            "max_asientos_por_cuenta": 10,
            **preventa,
        }
    r = await sistema.http.post("/api/prueba/funciones", json=cuerpo)
    assert r.status_code == 200, r.text
    return dict(r.json())


async def _admitir(sistema: Sistema) -> None:
    r = await sistema.http.post("/api/prueba/trabajos/admitir_fila")
    assert r.status_code == 200, r.text


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def _estado(sistema: Sistema, ambito: str) -> dict[str, Any]:
    r = await sistema.navegador().get(f"/filas/{ambito}/estado")
    assert r.status_code == 200, r.text
    return dict(r.json())


async def _interno(sistema: Sistema, ambito: str) -> dict[str, Any]:
    r = await sistema.http.get(f"/api/prueba/fila/{ambito}")
    assert r.status_code == 200, r.text
    return dict(r.json())


async def _bloquear_salvo(sistema: Sistema, funcion_id: str, salvo: list[str]) -> None:
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text(
                "UPDATE asiento_funcion af SET estado = 'bloqueado', motivo_bloqueo = 'prueba' "
                "FROM asiento a WHERE a.id = af.asiento_id AND af.funcion_id = :f "
                "AND af.estado = 'libre' AND NOT (a.etiqueta = ANY(:salvo))"
            ),
            {"f": uuid.UUID(funcion_id), "salvo": salvo},
        )


def _ids(fn: dict[str, Any], etiquetas: list[str]) -> list[str]:
    por_etiqueta = {a["etiqueta"]: a["id"] for a in fn["asientos"]}
    return [por_etiqueta[e] for e in etiquetas]


# --- semilla -----------------------------------------------------------------------------------


async def test_la_semilla_deja_fn_preventa_abierta_y_fn_preventa_futura_programada(
    sistema: Sistema,
) -> None:
    alias = (await sistema.semilla())["funciones"]
    publica = sistema.navegador()
    abierta = (await publica.get(f"/funciones/{alias['fn_preventa']}")).json()
    futura = (await publica.get(f"/funciones/{alias['fn_preventa_futura']}")).json()
    assert abierta["estado"] == "en_preventa"
    assert abierta["ambito_fila"].startswith("preventa-")
    assert abierta["limites"] == {"max_asientos_por_compra": 10, "max_asientos_por_cuenta": 6}
    assert futura["estado"] == "programada"
    assert futura["ambito_fila"].startswith("preventa-")
    est = await _estado(sistema, abierta["ambito_fila"])
    assert (est["estado"], est["ritmo_por_min"], est["en_pausa"]) == ("abierta", 60, False)
    est = await _estado(sistema, futura["ambito_fila"])
    assert est["estado"] == "programada" and est["abre_en"] is not None


# --- apertura (E09 §6.3) ----------------------------------------------------------------------


async def test_abre_en_redis_con_el_primer_script_y_en_postgresql_en_admitir_fila(
    sistema: Sistema,
) -> None:
    fn = await _funcion(sistema, "quipu", 1, inicia_en_seg=60, ritmo_admision_por_min=5000)
    amb, fid, pid = fn["ambito_fila"], fn["funcion_id"], uuid.UUID(fn["preventa_id"])
    navs = await _clientes(sistema, 5, "abre")
    for n in navs:
        r = await n.post(f"/filas/{amb}/turnos")
        assert r.json()["estado_turno"] == "antes_de_apertura", r.text

    await sistema.avanzar(61)
    r = await navs[0].get(f"/filas/{amb}/turnos/mio")  # el primer script tras abre_en abre
    assert r.json()["estado_turno"] == "en_espera" and r.json()["ordinal"] in range(1, 6), r.text
    assert (await _interno(sistema, amb))["estado"] == "abierta"
    # PostgreSQL aun no lo sabe, y sin admitir_fila nadie recibe pase (la apertura deja 0 fichas).
    sql_prev = "SELECT estado FROM preventa WHERE id = :p"
    sql_fn = "SELECT estado FROM funcion WHERE id = :f"
    assert await _uno(sistema, sql_prev, p=pid) == "programada"
    assert await _uno(sistema, sql_fn, f=uuid.UUID(fid)) == "programada"
    await asyncio.sleep(1.2)
    assert (await _interno(sistema, amb))["activos"] == 0

    await _admitir(sistema)
    assert await _uno(sistema, sql_prev, p=pid) == "abierta"
    assert await _uno(sistema, sql_fn, f=uuid.UUID(fid)) == "en_preventa"
    await asyncio.sleep(0.5)
    await _admitir(sistema)
    assert (await _interno(sistema, amb))["activos"] > 0
    # PATCH ya no se puede (E07 §5).
    ger = await sistema.personal(GERENTE)
    r = await ger.patch(f"/admin/preventas/{pid}", json={"nombre": "otro"})
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text


async def test_admitir_fila_abre_en_postgresql_aunque_nadie_haya_entrado(sistema: Sistema) -> None:
    fn = await _funcion(sistema, "kuntur", 2, inicia_en_seg=30)
    pid = uuid.UUID(fn["preventa_id"])
    await _admitir(sistema)
    assert await _uno(sistema, "SELECT estado FROM preventa WHERE id = :p", p=pid) == "programada"
    await sistema.avanzar(31)
    await _admitir(sistema)
    assert await _uno(sistema, "SELECT estado FROM preventa WHERE id = :p", p=pid) == "abierta"
    assert (await _interno(sistema, fn["ambito_fila"]))["estado"] == "abierta"


async def test_redis_reiniciado_el_estado_de_la_preventa_se_reconstruye(sistema: Sistema) -> None:
    alias = (await sistema.semilla())["funciones"]
    amb = (await sistema.navegador().get(f"/funciones/{alias['fn_preventa']}")).json()[
        "ambito_fila"
    ]
    await sistema.app.state.redis.delete(servicio.clave(amb, "estado"))
    (n,) = await _clientes(sistema, 1, "reconstruye")
    r = await n.post(f"/filas/{amb}/turnos")  # lo reconstruye al primer uso
    assert r.status_code == 200 and r.json()["fila"]["estado"] == "abierta", r.text
    await sistema.app.state.redis.delete(servicio.clave(amb, "estado"))
    await _admitir(sistema)  # o en el ciclo siguiente
    assert (await _interno(sistema, amb))["estado"] == "abierta"


# --- agotado y pausa (E09 §6.5) -----------------------------------------------------------------


async def test_pausa_sin_libres_con_apartados_y_agotada_sin_ninguno(sistema: Sistema) -> None:
    fn = await _funcion(sistema, "robotito", 3)
    amb, fid = fn["ambito_fila"], fn["funcion_id"]
    await _admitir(sistema)
    assert (await _estado(sistema, amb))["estado"] == "abierta"
    await _bloquear_salvo(sistema, fid, ["A-1", "A-2"])
    (comprador,) = await _clientes(sistema, 1, "pausa")
    await _pases(sistema, [comprador], amb)
    r = await comprador.post(
        "/apartados", json={"funcion_id": fid, "asiento_ids": _ids(fn, ["A-1", "A-2"])}
    )
    assert r.status_code == 201, r.text
    apartado_id = r.json()["id"]

    await _admitir(sistema)
    assert (await _estado(sistema, amb))["en_pausa"] is True
    (tarde,) = await _clientes(sistema, 1, "pausa-tarde")
    await asyncio.sleep(1.2)  # hay fichas: aun asi la via rapida no admite en pausa
    t = (await tarde.post(f"/filas/{amb}/turnos")).json()
    assert t["estado_turno"] == "en_espera", t
    await asyncio.sleep(1.1)
    await _admitir(sistema)
    assert (await tarde.get(f"/filas/{amb}/turnos/mio")).json()["estado_turno"] == "en_espera"

    r = await comprador.delete(f"/apartados/{apartado_id}")
    assert r.status_code == 204, r.text
    await _admitir(sistema)
    assert (await _estado(sistema, amb))["en_pausa"] is False
    assert (await tarde.get(f"/filas/{amb}/turnos/mio")).json()["estado_turno"] == "admitido"

    await _bloquear_salvo(sistema, fid, [])
    await _admitir(sistema)
    assert (await _estado(sistema, amb))["estado"] == "agotada"
    pid = uuid.UUID(fn["preventa_id"])
    assert await _uno(sistema, "SELECT estado FROM preventa WHERE id = :p", p=pid) == "agotada"
    eventos = await _uno(
        sistema,
        "SELECT count(*) FROM outbox_evento WHERE tipo = 'preventa.agotada' AND agregado_id = :p",
        p=str(pid),
    )
    assert eventos == 1
    (otro,) = await _clientes(sistema, 1, "agotada")
    r = await otro.post(f"/filas/{amb}/turnos")
    assert (r.status_code, r.json()["codigo"]) == (409, "FILA_AGOTADA"), r.text


# --- ritmo en vivo (E09 §6.4, CB-38) ------------------------------------------------------------


async def test_el_ritmo_cambiado_se_ve_enseguida_y_aplica_en_el_ciclo_siguiente(
    sistema: Sistema,
) -> None:
    fn = await _funcion(sistema, "selva", 4, ritmo_admision_por_min=600)
    amb, pid = fn["ambito_fila"], fn["preventa_id"]
    await _admitir(sistema)
    navs = await _clientes(sistema, 120, "ritmo")
    await asyncio.gather(*(n.post(f"/filas/{amb}/turnos") for n in navs))
    await _admitir(sistema)
    antes = (await _interno(sistema, amb))["activos"]

    async def un_ciclo() -> int:
        previo = (await _interno(sistema, amb))["activos"]
        await asyncio.sleep(1.0)
        await _admitir(sistema)
        return int((await _interno(sistema, amb))["activos"]) - int(previo)

    assert antes >= 0
    a_600 = await un_ciclo()
    assert 8 <= a_600 <= 13, a_600  # 10 por segundo ± 1 por ciclo (+ lo que tarda la llamada)

    ger = await sistema.personal(GERENTE)
    r = await ger.put(f"/admin/preventas/{pid}/ritmo", json={"ritmo_admision_por_min": 1200})
    assert r.status_code == 200 and r.json()["ritmo_admision_por_min"] == 1200, r.text
    assert (await _estado(sistema, amb))["ritmo_por_min"] == 1200  # copiado al confirmar
    a_1200 = await un_ciclo()
    assert 18 <= a_1200 <= 25, a_1200
    accion = await _uno(
        sistema,
        "SELECT count(*) FROM auditoria WHERE accion = 'preventa.ritmo_cambiado' "
        "AND entidad_id = :p",
        p=pid,
    )
    assert accion == 1


# --- limites por cuenta (E09 §3, CB-39) ---------------------------------------------------------


async def test_limite_por_cuenta_con_dos_apartados_concurrentes_en_dos_funciones(
    sistema: Sistema,
) -> None:
    f1 = await _funcion(sistema, "andes", 5, con_preventa=False)
    f2 = await _funcion(sistema, "andes", 6, con_preventa=False)
    ger = await sistema.personal(GERENTE)
    peliculas = (await sistema.semilla())["peliculas"]
    ahora = (await sistema.http.get("/api/prueba/reloj")).json()["ahora"]
    r = await ger.post(
        "/admin/preventas",
        json={
            "pelicula_id": peliculas["andes"],
            "nombre": "Preventa concurrente",
            "inicia_en": ahora,
            "ritmo_admision_por_min": 60,
            "max_asientos_por_compra": 4,
            "max_asientos_por_cuenta": 4,
            "funcion_ids": [f1["funcion_id"], f2["funcion_id"]],
        },
    )
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["estado"] == "programada" and p["ambito"] == f"preventa-{p['id']}"
    await _admitir(sistema)
    (u,) = await _clientes(sistema, 1, "limite")
    await _pases(sistema, [u], p["ambito"])

    # Rachas: sin el candado por cuenta, las dos podrian contar 0 y pasar.
    for intento in range(3):
        fila_a, fila_b = "ABC"[intento], "DEF"[intento]
        r1, r2 = await asyncio.gather(
            u.post(
                "/apartados",
                json={
                    "funcion_id": f1["funcion_id"],
                    "asiento_ids": _ids(f1, [f"{fila_a}-{i}" for i in (1, 2, 3)]),
                },
            ),
            u.post(
                "/apartados",
                json={
                    "funcion_id": f2["funcion_id"],
                    "asiento_ids": _ids(f2, [f"{fila_b}-{i}" for i in (1, 2, 3)]),
                },
            ),
        )
        estados = sorted([r1.status_code, r2.status_code])
        assert estados == [201, 422], (r1.text, r2.text)
        rechazo = r1 if r1.status_code == 422 else r2
        assert rechazo.json()["codigo"] == "LIMITE_ASIENTOS"
        assert rechazo.json()["datos"]["disponibles"] == 1
        ganador = r1 if r1.status_code == 201 else r2
        assert (await u.delete(f"/apartados/{ganador.json()['id']}")).status_code == 204

    # Regla 1: el maximo por compra de la preventa (4), no el general (10).
    cinco = ["F-3", "F-4", "F-5", "F-6", "F-7"]
    r = await u.post(
        "/apartados",
        json={"funcion_id": f1["funcion_id"], "asiento_ids": _ids(f1, cinco)},
    )
    assert r.json()["codigo"] == "LIMITE_ASIENTOS", r.text


# --- administracion (E07 §5) ------------------------------------------------------------------


async def test_crear_modificar_y_cerrar_con_sus_errores_y_su_auditoria(sistema: Sistema) -> None:
    f1 = await _funcion(sistema, "noche", 7, con_preventa=False)
    ger = await sistema.personal(GERENTE)
    peliculas = (await sistema.semilla())["peliculas"]
    cuerpo = {
        "pelicula_id": peliculas["noche"],
        "nombre": "Preventa noche",
        "inicia_en": "2030-01-01T10:00:00-05:00",
        "ritmo_admision_por_min": 100,
        "max_asientos_por_compra": 4,
        "max_asientos_por_cuenta": 6,
        "funcion_ids": [f1["funcion_id"]],
    }
    r = await ger.post("/admin/preventas", json=cuerpo)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    # Otra viva de la misma pelicula; una funcion que ya es de una preventa.
    f2 = await _funcion(sistema, "noche", 8, con_preventa=False)
    r = await ger.post("/admin/preventas", json={**cuerpo, "funcion_ids": [f2["funcion_id"]]})
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    ambas = [f1["funcion_id"], f2["funcion_id"]]
    r = await ger.patch(f"/admin/preventas/{pid}", json={"funcion_ids": ambas})
    assert r.status_code == 200 and len(r.json()["funcion_ids"]) == 2, r.text
    r = await ger.patch(f"/admin/preventas/{pid}", json={"inicia_en": "2030-01-02T10:00:00-05:00"})
    assert r.json()["inicia_en"] == "2030-01-02T10:00:00-05:00", r.text
    abre = int((await _interno(sistema, f"preventa-{pid}"))["estado"] == "programada")
    assert abre == 1
    # E05 §2.6: una programada no se cierra.
    r = await ger.post(f"/admin/preventas/{pid}/cierre")
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    listado = (await ger.get("/admin/preventas")).json()["items"]
    assert any(x["id"] == pid for x in listado)

    # La de fn_preventa (abierta) si se cierra: su ambito vuelve a general.
    alias = (await sistema.semilla())["funciones"]
    detalle = (await sistema.navegador().get(f"/funciones/{alias['fn_preventa']}")).json()
    abierta = detalle["ambito_fila"].removeprefix("preventa-")
    r = await ger.post(f"/admin/preventas/{abierta}/cierre")
    assert r.status_code == 200 and r.json()["estado"] == "cerrada", r.text
    assert (await _estado(sistema, f"preventa-{abierta}"))["estado"] == "cerrada"
    async with sistema.bd.transaccion() as s:
        assert await servicio.ambito_de(s, uuid.UUID(abierta)) == GENERAL
    (n,) = await _clientes(sistema, 1, "cerrada")
    r = await n.post(f"/filas/preventa-{abierta}/turnos")
    assert r.json()["codigo"] == "NO_ENCONTRADO", r.text
    acciones = await _uno(
        sistema,
        "SELECT string_agg(accion, ',' ORDER BY seq) FROM auditoria WHERE accion LIKE 'preventa.%'",
    )
    assert acciones.split(",") == [
        "preventa.creada",
        "preventa.modificada",
        "preventa.modificada",
        "preventa.cerrada",
    ]


async def test_un_cliente_no_administra_preventas(sistema: Sistema) -> None:
    (n,) = await _clientes(sistema, 1, "sinpermiso")
    assert (await n.get("/admin/preventas")).json()["codigo"] == "SIN_PERMISO"


# --- cupo global (E09 §6.1) -------------------------------------------------------------------


async def test_el_cupo_global_se_reparte_entre_general_y_una_preventa(sistema: Sistema) -> None:
    alias = (await sistema.semilla())["funciones"]
    amb = (await sistema.navegador().get(f"/funciones/{alias['fn_preventa']}")).json()[
        "ambito_fila"
    ]
    redis = sistema.app.state.redis
    ahora = sistema.app.state.reloj.ahora()
    cfg = Configuracion(ritmo_general_por_min=500, max_activos=3, pase_ms=600_000, sondeo_seg=6)
    async with sistema.bd.transaccion() as s:
        vivos = await servicio.ambitos_vivos(s)
    assert GENERAL in vivos and amb in vivos
    for _ in range(2):
        t = await servicio.unirse_en(redis, GENERAL, uuid.uuid4(), cfg, vivos, ahora)
        assert t["estado_turno"] == "admitido"
    for _ in range(3):
        await servicio.unirse_en(redis, amb, uuid.uuid4(), cfg, vivos, ahora)
    # Con fichas de sobra, la preventa solo puede admitir 1 (3 − 2 de general).
    await redis.hset(servicio.clave(amb, "estado"), "fichas", "50")
    admitidos = await servicio.tick(redis, amb, vivos, cfg, ahora, ritmo_por_min=60)
    assert admitidos == 1
    t = await servicio.unirse_en(redis, GENERAL, uuid.uuid4(), cfg, vivos, ahora)
    assert t["estado_turno"] == "en_espera"
