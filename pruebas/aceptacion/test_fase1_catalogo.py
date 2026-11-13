"""Fase 1, T-011: catalogo, funciones y estados de la funcion.

Criterios: CA-RF-OPE-01-1 a 4; RN-04 y 7.4 de V02 §11.
(CA-RF-OPE-01-5 se completa en T-017, fase 2.)

Las funciones nuevas se crean a 20 dias o mas del reinicio, fuera de la
cartelera semilla ("hasta el final de la semana de cine siguiente", V03 §3.6),
para no chocar con ella. Cada prueba usa su propia sala o su propio dia.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.flujos import LIMA, ahora_prueba, dia_lima_a_las, en_lima, fecha, iso
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado, hasta, items

pytestmark = pytest.mark.fase1

OPE_LOL = "operaciones.lol@prueba.kuntur"
PUBLICIDAD_MIN = 15  # E02 §10
LIMPIEZA_MIN = 20


# --- utilidades --------------------------------------------------------------
def _crear_pelicula(ope: Usuario, duracion_min: int = 100) -> dict[str, Any]:
    cuerpo = {
        "titulo": f"Pelicula de prueba {uuid.uuid4().hex[:6]}",
        "sinopsis": "Una pelicula creada por la prueba de aceptacion.",
        "duracion_min": duracion_min,
        "clasificacion": "APT",
        "generos": ["drama"],
        "poster_url": "/posters/prueba.webp",
        "estreno_en": "2026-01-01",
        "popularidad_estimada": "0.50",
    }
    datos = esperar_estado(ope.post("/admin/peliculas", json=cuerpo), 201)
    datos = datos.get("pelicula", datos)
    datos.setdefault("duracion_min", duracion_min)
    return datos


def _cuerpo_funcion(
    pelicula_id: str, sala_id: str, inicia: datetime, formato: str = "2D", **extra: Any
) -> dict[str, Any]:
    return {
        "pelicula_id": pelicula_id,
        "sala_id": sala_id,
        "inicia_en": iso(inicia),
        "formato": formato,
        "idioma": "doblada",
        **extra,
    }


def _id_funcion(cuerpo: dict[str, Any]) -> str:
    cuerpo = cuerpo.get("funcion", cuerpo)
    return str(cuerpo.get("id") or cuerpo["funcion_id"])


def _detalle(fid: str) -> dict[str, Any]:
    return esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)


def _estado_funcion(apoyo: Apoyo, fid: str, sede: str, dia: datetime) -> str:
    """Estado sin pasar por la cache publica de 10 s (E07 §4): se lee de
    `GET /admin/funciones` (operaciones de la sede). Si esa lista no trae la
    funcion (E07 §12 no fija su forma), se usa el detalle publico."""
    ope = apoyo.personal(f"operaciones.{sede.lower()}@prueba.kuntur")
    r = ope.get(
        "/admin/funciones",
        params={"sede_id": apoyo.sede_id(sede), "fecha": dia.astimezone(LIMA).date().isoformat()},
    )
    if r.status_code == 200:
        for f in items(r.json()):
            if str(f.get("id")) == fid and "estado" in f:
                return str(f["estado"])
    return str(_detalle(fid)["estado"])


def _esperar_estado_funcion(apoyo: Apoyo, fid: str, sede: str, dia: datetime, esperado: str) -> None:
    hasta(
        lambda: _estado_funcion(apoyo, fid, sede, dia) == esperado,
        maximo_s=15,
        cada_s=1,
        mensaje=f"la funcion {fid} no llego a {esperado}",
    )


def _ir_a(apoyo: Apoyo, objetivo: datetime) -> None:
    falta = int((objetivo - ahora_prueba(apoyo)).total_seconds())
    assert falta >= 0, f"el reloj ya paso {objetivo}"
    if falta:
        apoyo.avanzar(falta)


# --- CA-RF-OPE-01-1 ---------------------------------------------------------------
def test_CA_RF_OPE_01_1_operaciones_crea_pelicula_y_funcion_en_su_sede(base: Apoyo) -> None:
    ope = base.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope, duracion_min=124)
    sala = base.sala_id("LOL", 1)
    inicia = dia_lima_a_las(ahora_prueba(base), 20, 15)
    r = ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala, inicia))
    cuerpo = esperar_estado(r, 201)
    fid = _id_funcion(cuerpo)

    detalle = _detalle(fid)
    termina = fecha(cuerpo.get("termina_en") or detalle["termina_en"])
    assert termina == inicia + timedelta(minutes=124 + PUBLICIDAD_MIN), (
        f"RN-01: termina_en {termina} != inicia_en + duracion + 15 min"
    )
    # Un asiento_funcion por asiento de la sala: 150 en una sala regular (V03 §3.2).
    assert detalle["disponibilidad"] == {"libres": 150, "capacidad": 150}, detalle["disponibilidad"]
    assert detalle["sede"]["codigo"] == "LOL"


def test_CA_RF_OPE_01_1_inicio_en_el_pasado_o_fuera_de_horario_da_validacion(base: Apoyo) -> None:
    ope = base.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope)
    sala = base.sala_id("LOL", 2)
    ahora = ahora_prueba(base)
    for inicia in (
        ahora - timedelta(hours=2),               # en el pasado
        dia_lima_a_las(ahora, 23, 10, 30),        # antes de las 11:00
        dia_lima_a_las(ahora, 23, 23, 45),        # despues de las 23:30
    ):
        r = ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala, inicia))
        esperar_error(r, "VALIDACION")


# --- CA-RF-OPE-01-2 ---------------------------------------------------------------
def test_CA_RF_OPE_01_2_cruce_con_la_limpieza_y_limite_exacto_de_20_min(base: Apoyo) -> None:
    ope = base.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope, duracion_min=98)
    sala = base.sala_id("LOL", 3)
    primera_inicio = dia_lima_a_las(ahora_prueba(base), 21, 11)
    primera = _id_funcion(
        esperar_estado(ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala, primera_inicio)), 201)
    )
    fin = primera_inicio + timedelta(minutes=98 + PUBLICIDAD_MIN)

    casi = fin + timedelta(minutes=LIMPIEZA_MIN) - timedelta(minutes=1)
    r = ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala, casi))
    esperar_error(r, "FUNCION_SE_CRUZA")
    assert str(r.json().get("datos", {}).get("funcion_id")) == primera, describir(r)

    durante = primera_inicio + timedelta(minutes=30)
    esperar_error(ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala, durante)), "FUNCION_SE_CRUZA")

    justo = fin + timedelta(minutes=LIMPIEZA_MIN)
    esperar_estado(ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala, justo)), 201)


# --- CA-RF-OPE-01-3 ---------------------------------------------------------------
def test_CA_RF_OPE_01_3_funcion_3d_en_sala_regular_da_sala_sin_3d(base: Apoyo) -> None:
    ope = base.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope)
    inicia = dia_lima_a_las(ahora_prueba(base), 22, 15)
    r = ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], base.sala_id("LOL", 4), inicia, "3D"))
    esperar_error(r, "SALA_SIN_3D")
    # Control: en la sala 3D de LOL (sala 8) si se puede.
    r = ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], base.sala_id("LOL", 8), inicia, "3D"))
    esperar_estado(r, 201)


def test_CA_RF_OPE_01_3_operaciones_de_lol_sobre_sala_de_cus_da_sin_permiso(base: Apoyo) -> None:
    ope = base.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope)
    inicia = dia_lima_a_las(ahora_prueba(base), 22, 15)
    sala_cus = base.sala_id("CUS", 1)
    esperar_error(ope.post("/admin/funciones", json=_cuerpo_funcion(pelicula["id"], sala_cus, inicia)), "SIN_PERMISO")
    # CB-72: mandar el sede_id propio en la peticion no cambia nada (la sede sale de la sala).
    cuerpo = _cuerpo_funcion(pelicula["id"], sala_cus, inicia)
    cuerpo["sede_id"] = base.sede_id("LOL")
    assert codigo(ope.post("/admin/funciones", json=cuerpo)) in ("SIN_PERMISO", "VALIDACION")


def test_CA_RF_OPE_01_3_otros_roles_no_crean_funciones(base: Apoyo) -> None:
    for correo in ("cajero.lol@prueba.kuntur", "gerente1@prueba.kuntur", "admin@prueba.kuntur"):
        u = base.personal(correo)
        inicia = dia_lima_a_las(ahora_prueba(base), 22, 18)
        r = u.post(
            "/admin/funciones",
            json=_cuerpo_funcion(base.pelicula_id("andes"), base.sala_id("LOL", 5), inicia),
        )
        esperar_error(r, "SIN_PERMISO")


# --- CA-RF-OPE-01-4 ---------------------------------------------------------------
def test_CA_RF_OPE_01_4_veinte_creaciones_simultaneas_solapadas_un_solo_201(base: Apoyo) -> None:
    ope = base.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope, duracion_min=100)
    sala = base.sala_id("LOL", 6)
    inicio = dia_lima_a_las(ahora_prueba(base), 24, 15)
    cookie, csrf = ope.cookies["kc_sesion"], ope.cookies.get("kc_csrf")
    barrera = threading.Barrier(20)
    respuestas: list[Any] = [None] * 20

    def crear(i: int) -> None:
        u = Usuario(cookie, csrf)
        cuerpo = _cuerpo_funcion(pelicula["id"], sala, inicio + timedelta(minutes=i))
        barrera.wait()
        respuestas[i] = u.post("/admin/funciones", json=cuerpo)

    hilos = [threading.Thread(target=crear, args=(i,)) for i in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(120)
    estados = [r.status_code for r in respuestas]
    assert estados.count(201) == 1, f"201 obtenidos: {estados.count(201)}; {estados}"
    otros = [codigo(r) for r in respuestas if r.status_code != 201]
    assert set(otros) == {"FUNCION_SE_CRUZA"}, otros
    assert base.invariantes().get("ok") is True  # INV-12


# --- RN-04 (V02 §11) ------------------------------------------------------------
def test_RN_04_funcion_programada_no_se_vende_hasta_su_venta_desde(base_fresco: Apoyo) -> None:
    apoyo = base_fresco
    fid = apoyo.funcion_id("fn_programada")
    publico = Usuario()
    detalle = _detalle(fid)
    inicia = fecha(detalle["inicia_en"])
    assert detalle["estado"] == "programada"
    dia = en_lima(detalle["inicia_en"]).date().isoformat()
    lol = apoyo.sede_id("LOL")

    cartelera = esperar_estado(publico.get("/cartelera", params={"sede_id": lol, "fecha": dia}), 200)
    ids = {f["id"] for p in cartelera["peliculas"] for f in p["funciones"]}
    assert fid not in ids, "fn_programada aparece en la cartelera"
    funciones = esperar_estado(publico.get("/funciones", params={"sede_id": lol, "fecha": dia}), 200)
    assert fid not in {f["id"] for f in items(funciones)}

    cliente = apoyo.cliente_nuevo("rn04")
    apoyo.pases("general", [cliente.datos["cuenta_id"]])
    r = cliente.post("/apartados", json={"funcion_id": fid, "asiento_ids": [str(uuid.uuid4())]})
    esperar_error(r, "VENTA_CERRADA")

    # Su venta_desde aun no llega: el trabajo no la mueve.
    apoyo.trabajo("actualizar_estados_funcion")
    assert _estado_funcion(apoyo, fid, "LOL", inicia) == "programada"

    # venta_desde (S-19) es anterior a inicia_en: 3 h antes del inicio ya llego.
    _ir_a(apoyo, inicia - timedelta(hours=3))
    apoyo.trabajo("actualizar_estados_funcion")
    _esperar_estado_funcion(apoyo, fid, "LOL", inicia, "en_venta")

    def en_cartelera() -> bool:
        c = esperar_estado(publico.get("/cartelera", params={"sede_id": lol, "fecha": dia}), 200)
        return fid in {f["id"] for p in c["peliculas"] for f in p["funciones"]}

    hasta(en_cartelera, maximo_s=35, cada_s=2, mensaje="fn_programada no aparece en la cartelera")


# --- 7.4 (V02 §11) --------------------------------------------------------------
def test_7_4_programada_en_venta_en_curso_finalizada_en_sus_instantes(base_fresco: Apoyo) -> None:
    apoyo = base_fresco
    ope = apoyo.personal(OPE_LOL)
    pelicula = _crear_pelicula(ope, duracion_min=90)
    sala = apoyo.sala_id("LOL", 7)
    ahora = ahora_prueba(apoyo)
    inicia = dia_lima_a_las(ahora, 25, 15)
    venta_desde = (ahora + timedelta(hours=2)).replace(microsecond=0)
    cuerpo = esperar_estado(
        ope.post(
            "/admin/funciones",
            json=_cuerpo_funcion(pelicula["id"], sala, inicia, venta_desde=iso(venta_desde)),
        ),
        201,
    )
    fid = _id_funcion(cuerpo)
    termina = inicia + timedelta(minutes=90 + PUBLICIDAD_MIN)
    margen = timedelta(seconds=20)

    def paso(objetivo: datetime, antes: str, despues: str) -> None:
        _ir_a(apoyo, objetivo - margen)
        apoyo.trabajo("actualizar_estados_funcion")
        assert _estado_funcion(apoyo, fid, "LOL", inicia) == antes, f"antes de {objetivo}"
        _ir_a(apoyo, objetivo + margen)
        apoyo.trabajo("actualizar_estados_funcion")
        _esperar_estado_funcion(apoyo, fid, "LOL", inicia, despues)

    assert _estado_funcion(apoyo, fid, "LOL", inicia) == "programada"
    paso(venta_desde, "programada", "en_venta")
    paso(inicia, "en_venta", "en_curso")
    paso(termina, "en_curso", "finalizada")

    ope = apoyo.personal(OPE_LOL)  # la sesion de personal vence a las 12 h de reloj
    r = ope.post(f"/admin/funciones/{fid}/cancelacion", json={"motivo": "Prueba de transicion invalida"})
    esperar_error(r, "ESTADO_INVALIDO")
