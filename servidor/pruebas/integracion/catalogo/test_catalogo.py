"""Catalogo y semilla de punta a punta (T-011): RN-01 a 03, permisos, estados y alias."""

import asyncio
import time
import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from kuntur.catalogo.dominio import ZONA
from pruebas.integracion.cuentas.conftest import Navegador, Sistema

OPE_LOL = "operaciones.lol@prueba.kuntur"


def _codigo(r: Any) -> str | None:
    return r.json().get("codigo")  # type: ignore[no-any-return]


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def _ahora(sistema: Sistema) -> datetime:
    r = await sistema.http.get("/api/prueba/reloj")
    return datetime.fromisoformat(r.json()["ahora"])


def _a_las(base: datetime, dias: int, hora: int, minuto: int = 0) -> datetime:
    d = base.astimezone(ZONA).date() + timedelta(days=dias)
    return datetime(d.year, d.month, d.day, hora, minuto, tzinfo=ZONA)


async def _pelicula(ope: Navegador, duracion: int = 100) -> str:
    r = await ope.post(
        "/admin/peliculas",
        json={
            "titulo": f"Prueba {uuid.uuid4().hex[:6]}",
            "sinopsis": "Sinopsis.",
            "duracion_min": duracion,
            "clasificacion": "APT",
            "generos": ["drama"],
            "poster_url": "/posters/x.webp",
            "estreno_en": "2026-01-01",
            "popularidad_estimada": "0.50",
        },
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def _funcion(pelicula: str, sala: str, inicia: datetime, formato: str = "2D", **extra: Any) -> Any:
    return {
        "pelicula_id": pelicula,
        "sala_id": sala,
        "inicia_en": inicia.isoformat(),
        "formato": formato,
        "idioma": "doblada",
        **extra,
    }


# --- semilla ----------------------------------------------------------------------------


async def test_escenario_vacio_trae_sedes_salas_asientos_y_personal(sistema: Sistema) -> None:
    assert await _uno(sistema, "SELECT count(*) FROM sede") == 6
    assert await _uno(sistema, "SELECT count(*) FROM sala") == 42
    assert await _uno(sistema, "SELECT count(*) FROM asiento") == 6300
    assert await _uno(sistema, "SELECT sum(capacidad) FROM sala") == 6300
    assert await _uno(sistema, "SELECT count(*) FROM pelicula") == 0
    assert await _uno(sistema, "SELECT count(*) FROM personal") == 12
    parejas = await _uno(
        sistema,
        "SELECT count(*) FROM asiento a JOIN asiento b ON b.id = a.pareja_asiento_id "
        "WHERE b.pareja_asiento_id = a.id",
    )
    assert parejas == 2 * (34 * 2 + 6 * 2 + 2)


async def test_escenario_base_con_alias_y_filas_por_funcion(sistema: Sistema) -> None:
    inicio = time.perf_counter()
    await sistema.reinicio("base")
    duracion = time.perf_counter() - inicio
    semilla = await sistema.semilla()
    assert len(semilla["funciones"]) == 15
    assert set(semilla["peliculas"]) == {
        "andes", "kuntur", "noche", "quipu", "selva", "robotito", "casona", "titicaca"
    }  # fmt: skip
    assert semilla["salas"]["LOL-9"] and semilla["sedes"]["CUS"]
    assert (
        semilla["cuentas"]["admin@prueba.kuntur"] and semilla["cuentas"]["cliente1@prueba.kuntur"]
    )
    assert semilla["version_precios_id"]  # la version 1 de precios (T-017)

    async with sistema.bd.transaccion() as s:
        fila = (
            await s.execute(
                text(
                    "SELECT f.estado, f.inicia_en, f.termina_en, f.formato, s.numero, d.codigo "
                    "FROM funcion f JOIN sala s ON s.id = f.sala_id "
                    "JOIN sede d ON d.id = f.sede_id "
                    "WHERE f.id = :id"
                ),
                {"id": semilla["funciones"]["fn_normal"]},
            )
        ).one()
        sin_filas = (
            await s.execute(
                text(
                    "SELECT count(*) FROM funcion f WHERE f.capacidad <> "
                    "(SELECT count(*) FROM asiento_funcion af WHERE af.funcion_id = f.id) "
                    "OR NOT EXISTS (SELECT 1 FROM aforo_funcion a WHERE a.funcion_id = f.id)"
                )
            )
        ).scalar_one()
        estados: dict[str, int] = dict(
            (await s.execute(text("SELECT estado, count(*) FROM funcion GROUP BY estado"))).all()
        )
    inicia = fila.inicia_en.astimezone(ZONA)
    assert (fila.estado, fila.formato, fila.numero, fila.codigo) == ("en_venta", "2D", 1, "LOL")
    assert inicia.time().hour == 17 and inicia.weekday() in (3, 4)
    assert fila.termina_en - fila.inicia_en == timedelta(minutes=124 + 15)
    assert sin_filas == 0
    assert estados["en_curso"] == 2 and estados["en_venta"] > 100
    assert (await sistema.http.get("/api/prueba/invariantes")).json() == {"ok": True}
    assert duracion < 30, f"el reinicio base tardo {duracion:.1f} s"


# --- CA-RF-OPE-01-1 a 4 ------------------------------------------------------------------


async def test_crear_funcion_calcula_fin_y_crea_asientos(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    salas = (await sistema.semilla())["salas"]
    pelicula = await _pelicula(ope, 124)
    inicia = _a_las(await _ahora(sistema), 20, 15)
    r = await ope.post("/admin/funciones", json=_funcion(pelicula, salas["LOL-1"], inicia))
    assert r.status_code == 201, r.text
    f = r.json()
    assert datetime.fromisoformat(f["termina_en"]) == inicia + timedelta(minutes=139)
    assert f["estado"] == "programada"
    assert datetime.fromisoformat(f["venta_desde"]) < inicia
    filas = await _uno(
        sistema, "SELECT count(*) FROM asiento_funcion WHERE funcion_id = :f", f=f["id"]
    )
    assert filas == 150
    assert (
        await _uno(sistema, "SELECT count(*) FROM auditoria WHERE accion = 'funcion.creada'") == 1
    )
    dia = inicia.astimezone(ZONA).date().isoformat()
    lista = await ope.get("/admin/funciones", params={"sede_id": "", "fecha": dia})
    assert lista.status_code == 422
    lista = await ope.get("/admin/funciones", params={"fecha": dia})
    assert [x["id"] for x in lista.json()["items"]] == [f["id"]]


async def test_inicio_en_el_pasado_o_fuera_de_horario(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    sala = (await sistema.semilla())["salas"]["LOL-2"]
    pelicula = await _pelicula(ope)
    ahora = await _ahora(sistema)
    for inicia in (
        ahora - timedelta(hours=2),
        _a_las(ahora, 23, 10, 30),
        _a_las(ahora, 23, 23, 45),
    ):
        r = await ope.post("/admin/funciones", json=_funcion(pelicula, sala, inicia))
        assert _codigo(r) == "VALIDACION"
    tarde = _a_las(ahora, 23, 23, 30)
    assert (
        await ope.post("/admin/funciones", json=_funcion(pelicula, sala, tarde))
    ).status_code == 201


async def test_cruce_con_la_limpieza(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    sala = (await sistema.semilla())["salas"]["LOL-3"]
    pelicula = await _pelicula(ope, 98)
    inicio = _a_las(await _ahora(sistema), 21, 11)
    primera = (await ope.post("/admin/funciones", json=_funcion(pelicula, sala, inicio))).json()[
        "id"
    ]
    fin = inicio + timedelta(minutes=98 + 15)
    r = await ope.post(
        "/admin/funciones", json=_funcion(pelicula, sala, fin + timedelta(minutes=19))
    )
    assert (r.status_code, _codigo(r)) == (409, "FUNCION_SE_CRUZA")
    assert r.json()["datos"]["funcion_id"] == primera
    justo = fin + timedelta(minutes=20)
    assert (
        await ope.post("/admin/funciones", json=_funcion(pelicula, sala, justo))
    ).status_code == 201


async def test_3d_solo_en_sala_3d_tambien_en_la_base(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    salas = (await sistema.semilla())["salas"]
    pelicula = await _pelicula(ope)
    inicia = _a_las(await _ahora(sistema), 22, 15)
    r = await ope.post("/admin/funciones", json=_funcion(pelicula, salas["LOL-4"], inicia, "3D"))
    assert (r.status_code, _codigo(r)) == (422, "SALA_SIN_3D")
    r = await ope.post("/admin/funciones", json=_funcion(pelicula, salas["LOL-8"], inicia, "3D"))
    assert r.status_code == 201
    # El disparador de E06 §3 rechaza aunque el servicio no lo hubiera visto.
    with pytest.raises(IntegrityError, match=r"funcion_valida_formato|3D"):
        async with sistema.bd.transaccion() as s:
            await s.execute(
                text("UPDATE funcion SET sala_id = :sala WHERE id = :id"),
                {"sala": salas["LOL-4"], "id": r.json()["id"]},
            )


async def test_sede_ajena_y_otros_roles(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    semilla = await sistema.semilla()
    pelicula = await _pelicula(ope)
    inicia = _a_las(await _ahora(sistema), 22, 15)
    cuerpo = _funcion(pelicula, semilla["salas"]["CUS-1"], inicia)
    assert _codigo(await ope.post("/admin/funciones", json=cuerpo)) == "SIN_PERMISO"
    cuerpo["sede_id"] = semilla["sedes"]["LOL"]
    assert _codigo(await ope.post("/admin/funciones", json=cuerpo)) == "VALIDACION"
    for correo in ("cajero.lol@prueba.kuntur", "gerente1@prueba.kuntur", "admin@prueba.kuntur"):
        otro = await sistema.personal(correo)
        cuerpo = _funcion(pelicula, semilla["salas"]["LOL-5"], inicia)
        assert _codigo(await otro.post("/admin/funciones", json=cuerpo)) == "SIN_PERMISO"
    ope_cus = await sistema.personal("operaciones.cus@prueba.kuntur")
    r = await ope_cus.post(
        "/admin/funciones", json=_funcion(pelicula, semilla["salas"]["CUS-1"], inicia)
    )
    assert r.status_code == 201  # las peliculas son globales (S-42)


@pytest.mark.usefixtures("sin_limites_de_peticiones")
async def test_veinte_creaciones_simultaneas_un_solo_201(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    sala = (await sistema.semilla())["salas"]["LOL-6"]
    pelicula = await _pelicula(ope, 100)
    inicio = _a_las(await _ahora(sistema), 24, 15)
    respuestas = await asyncio.gather(
        *(
            ope.post(
                "/admin/funciones", json=_funcion(pelicula, sala, inicio + timedelta(minutes=i))
            )
            for i in range(20)
        )
    )
    estados = [r.status_code for r in respuestas]
    assert estados.count(201) == 1, estados
    assert {_codigo(r) for r in respuestas if r.status_code != 201} == {"FUNCION_SE_CRUZA"}
    assert (await sistema.http.get("/api/prueba/invariantes")).json() == {"ok": True}


async def test_modificar_solo_programada(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    sala = (await sistema.semilla())["salas"]["LOL-7"]
    pelicula = await _pelicula(ope, 90)
    inicia = _a_las(await _ahora(sistema), 25, 15)
    f = (await ope.post("/admin/funciones", json=_funcion(pelicula, sala, inicia))).json()
    nuevo = inicia + timedelta(hours=2)
    r = await ope.patch(f"/admin/funciones/{f['id']}", json={"inicia_en": nuevo.isoformat()})
    assert r.status_code == 200
    assert datetime.fromisoformat(r.json()["inicia_en"]) == nuevo
    r = await ope.patch(f"/admin/funciones/{f['id']}", json={"sala_id": str(uuid.uuid4())})
    assert _codigo(r) == "VALIDACION"


# --- estados por tiempo (E05 §2.4, RN-04) ------------------------------------------------


async def test_estados_avanzan_con_el_reloj(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    sala = (await sistema.semilla())["salas"]["LOL-7"]
    pelicula = await _pelicula(ope, 90)
    ahora = await _ahora(sistema)
    inicia = _a_las(ahora, 3, 15)
    venta = (ahora + timedelta(hours=2)).replace(microsecond=0)
    f = (
        await ope.post(
            "/admin/funciones", json=_funcion(pelicula, sala, inicia, venta_desde=venta.isoformat())
        )
    ).json()

    async def estado_tras(objetivo: datetime) -> str:
        falta = int((objetivo - await _ahora(sistema)).total_seconds())
        if falta > 0:
            await sistema.http.post("/api/prueba/reloj", json={"avanzar_seg": falta})
        r = await sistema.http.post("/api/prueba/trabajos/actualizar_estados_funcion")
        assert r.status_code == 200
        return str(await _uno(sistema, "SELECT estado FROM funcion WHERE id = :f", f=f["id"]))

    margen = timedelta(seconds=20)
    assert await estado_tras(venta - margen) == "programada"
    assert await estado_tras(venta + margen) == "en_venta"
    assert await estado_tras(inicia - margen) == "en_venta"
    assert await estado_tras(inicia + margen) == "en_curso"
    termina = inicia + timedelta(minutes=105)
    assert await estado_tras(termina - margen) == "en_curso"
    assert await estado_tras(termina + margen) == "finalizada"


# --- sedes, peliculas, salas -------------------------------------------------------------


async def test_sedes_peliculas_y_salas(sistema: Sistema) -> None:
    ope = await sistema.personal(OPE_LOL)
    r = await ope.post(
        "/admin/sedes",
        json={
            "codigo": "ICA",
            "nombre": "Ica",
            "ciudad": "Ica",
            "zona_precio": "provincia",
            "direccion": "Av. Municipalidad 1",
        },
    )
    assert r.status_code == 201
    ica = r.json()["id"]
    assert _codigo(await ope.post("/admin/sedes", json={**r.json(), "id": None})) == "VALIDACION"
    r = await ope.patch(f"/admin/sedes/{ica}", json={"nombre": "Ica Centro"})
    assert r.json()["nombre"] == "Ica Centro"
    acciones = await _uno(
        sistema, "SELECT count(*) FROM auditoria WHERE accion IN ('sede.creada','sede.modificada')"
    )
    assert acciones == 2
    # catalogo.administrar es de sede: operaciones de LOL no crea salas en ICA.
    r = await ope.post("/admin/salas", json={"sede_id": ica, "numero": 1, "tipo": "regular"})
    assert _codigo(r) == "SIN_PERMISO"
    lol = (await sistema.semilla())["sedes"]["LOL"]
    r = await ope.post("/admin/salas", json={"sede_id": lol, "numero": 10, "tipo": "prime"})
    assert (r.status_code, r.json()["capacidad"]) == (201, 60)
    sala = r.json()["id"]
    asientos = [
        {"fila": "A", "numero": 1, "columna": 1, "tipo": "silla_ruedas", "pareja": "A-2"},
        {"fila": "A", "numero": 2, "columna": 2, "tipo": "acompanante", "pareja": "A-1"},
        {"fila": "A", "numero": 3, "columna": 4, "tipo": "prime"},
    ]
    r = await ope.put(f"/admin/salas/{sala}/asientos", json={"asientos": asientos})
    assert r.status_code == 200, r.text
    assert r.json()["capacidad"] == 3
    assert {a["etiqueta"] for a in r.json()["asientos"]} == {"A-1", "A-2", "A-3"}
    assert (await ope.get("/admin/salas")).json()["items"][0]["sede_id"] == lol
    gerente = await sistema.personal("gerente1@prueba.kuntur")
    assert _codigo(await gerente.get("/admin/peliculas")) == "SIN_PERMISO"


async def test_api_de_prueba_crea_funciones_a_cualquier_hora(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    # A las 7:00 de Lima la sala esta libre: la cartelera semilla empieza a las 11:00 y la
    # funcion de las 23:00 ya termino. Sin esto la prueba dependia de la hora a la que corre.
    ahora = await _ahora(sistema)
    siete = _a_las(ahora, 1, 7)
    await sistema.http.post(
        "/api/prueba/reloj", json={"avanzar_seg": int((siete - ahora).total_seconds())}
    )
    r = await sistema.http.post(
        "/api/prueba/funciones",
        json={"pelicula": "andes", "sede_codigo": "AQP", "sala_numero": 2, "inicia_en_seg": -600},
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ambito_fila"] == "general" and len(cuerpo["asientos"]) == 150
    otra = await sistema.http.post(
        "/api/prueba/funciones",
        json={"pelicula": "andes", "sede_codigo": "AQP", "sala_numero": 2, "inicia_en_seg": -300},
    )
    assert _codigo(otra) == "FUNCION_SE_CRUZA"
    tres_d = await sistema.http.post(
        "/api/prueba/funciones",
        json={
            "pelicula": "andes",
            "sede_codigo": "AQP",
            "sala_numero": 1,
            "inicia_en_seg": 7200,
            "formato": "3D",
        },
    )
    assert _codigo(tres_d) == "SALA_SIN_3D"
