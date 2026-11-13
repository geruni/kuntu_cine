"""Fase 1, T-012: cartelera y busqueda.

Criterios: CA-RF-CLI-01-1 a 3; CA-RF-CLI-02-1 (en la fase 1 sin comprobar el
valor de `precio_desde`, que llega con T-017); RN-18 de V02 §11.
"""

from __future__ import annotations

import re
from datetime import date, time

import pytest

from kc.apoyo import Apoyo
from kc.flujos import ahora_prueba, en_lima, fecha
from kc.http import Usuario, esperar_estado, items, todas_las_paginas

pytestmark = pytest.mark.fase1

DINERO = re.compile(r"^\d{1,7}\.\d{2}$")  # E07 §1


def _dia_d(apoyo: Apoyo, publico: Usuario) -> date:
    detalle = esperar_estado(publico.get(f"/funciones/{apoyo.funcion_id('fn_normal')}"), 200)
    inicio = en_lima(detalle["inicia_en"])
    assert inicio.time() == time(17, 0), f"fn_normal no inicia a las 17:00 de Lima: {inicio}"
    assert inicio.isoweekday() in (4, 5), "el dia D es jueves o viernes (V03 §3.6)"
    return inicio.date()


def _validar_funcion_resumen(f: dict) -> None:
    for campo in (
        "id", "pelicula", "sede", "sala", "formato", "idioma", "inicia_en", "termina_en",
        "estado", "venta_web_abierta", "precio_desde", "disponibilidad",
    ):
        assert campo in f, f"funcion_resumen sin '{campo}' (E07 §4.1): {f}"
    assert fecha(f["inicia_en"]).utcoffset().total_seconds() == -5 * 3600, (
        f"E07 §1: el servidor responde en -05:00: {f['inicia_en']}"
    )


# --- CA-RF-CLI-01-1 ---------------------------------------------------------------
def test_CA_RF_CLI_01_1_filtro_por_sede_fecha_y_formato(base: Apoyo, publico: Usuario) -> None:
    dia = _dia_d(base, publico)
    lol = base.sede_id("LOL")
    funciones = todas_las_paginas(
        publico, "/funciones", {"sede_id": lol, "fecha": dia.isoformat(), "formato": "3D"}
    )
    assert funciones, "no se devolvio ninguna funcion"
    for f in funciones:
        _validar_funcion_resumen(f)
        assert f["sede"]["codigo"] == "LOL", f
        assert en_lima(f["inicia_en"]).date() == dia, f
        assert f["formato"] == "3D", f
    assert base.funcion_id("fn_3d") in {f["id"] for f in funciones}


def test_CA_RF_CLI_01_1_sedes_publicas(publico: Usuario) -> None:
    sedes = esperar_estado(publico.get("/sedes"), 200)
    codigos = {s["codigo"] for s in sedes["items"]}
    assert {"LOL", "SMG", "SUR", "AQP", "TRU", "CUS"} <= codigos


def test_CA_RF_CLI_01_1_cartelera_por_sede_y_fecha(base: Apoyo, publico: Usuario) -> None:
    dia = _dia_d(base, publico)
    lol = base.sede_id("LOL")
    cartelera = esperar_estado(publico.get("/cartelera", params={"sede_id": lol, "fecha": dia.isoformat()}), 200)
    funciones = [f for p in cartelera["peliculas"] for f in p["funciones"]]
    assert base.funcion_id("fn_normal") in {f["id"] for f in funciones}
    for f in funciones:
        assert f["sede"]["codigo"] == "LOL"
        assert en_lima(f["inicia_en"]).date() == dia


# --- CA-RF-CLI-01-2 ---------------------------------------------------------------
def test_CA_RF_CLI_01_2_busqueda_tolerante_a_errores_titicaca_primero(base: Apoyo, publico: Usuario) -> None:
    cuerpo = esperar_estado(publico.get("/peliculas", params={"q": "gaurdianes del titikaka"}), 200)
    resultado = items(cuerpo)
    assert resultado, "la busqueda con errores no encontro nada"
    assert resultado[0]["id"] == base.pelicula_id("titicaca"), [p.get("titulo") for p in resultado]


def test_CA_RF_CLI_01_2_busqueda_avdes_encuentra_andes(base: Apoyo, publico: Usuario) -> None:
    cuerpo = esperar_estado(publico.get("/peliculas", params={"q": "avdes"}), 200)
    assert base.pelicula_id("andes") in {p["id"] for p in items(cuerpo)}


def test_CA_RF_CLI_01_2_busqueda_ignora_tildes_y_mayusculas(base: Apoyo, publico: Usuario) -> None:
    # E07 §4: se normaliza (minusculas, sin tildes) antes de comparar.
    cuerpo = esperar_estado(publico.get("/peliculas", params={"q": "EL ÚLTIMO QUÍPU"}), 200)
    resultado = items(cuerpo)
    assert resultado and resultado[0]["id"] == base.pelicula_id("quipu")


# --- CA-RF-CLI-01-3 ---------------------------------------------------------------
def test_CA_RF_CLI_01_3_filtro_por_hora_en_hora_de_lima(base: Apoyo, publico: Usuario) -> None:
    dia = _dia_d(base, publico)
    params = {"sede_id": base.sede_id("LOL"), "fecha": dia.isoformat(), "hora_desde": "19:00", "hora_hasta": "23:59"}
    funciones = todas_las_paginas(publico, "/funciones", params)
    assert funciones, "a las 20:00 y 23:00 hay funciones en LOL (V03 §3.6)"
    for f in funciones:
        hora = en_lima(f["inicia_en"]).time()
        assert time(19, 0) <= hora <= time(23, 59), f"{f['id']} inicia a las {hora} (Lima)"
    horas = {en_lima(f["inicia_en"]).time() for f in funciones}
    assert {time(20, 0), time(23, 0)} <= horas, horas


def test_CA_RF_CLI_01_3_filtro_por_hora_sin_fecha(base: Apoyo, publico: Usuario) -> None:
    funciones = todas_las_paginas(publico, "/funciones", {"sede_id": base.sede_id("CUS"), "hora_desde": "19:00", "hora_hasta": "23:59"})
    for f in funciones:
        assert en_lima(f["inicia_en"]).time() >= time(19, 0), f


# --- CA-RF-CLI-02-1 ---------------------------------------------------------------
def test_CA_RF_CLI_02_1_ficha_de_pelicula_con_funciones_en_venta_web(base: Apoyo, publico: Usuario) -> None:
    andes = base.pelicula_id("andes")
    ahora = ahora_prueba(base)
    cuerpo = esperar_estado(publico.get(f"/peliculas/{andes}"), 200)
    pelicula = cuerpo["pelicula"]
    assert pelicula["titulo"] == "Los Andes en llamas"
    assert pelicula["sinopsis"]
    assert pelicula["duracion_min"] == 124
    assert pelicula["clasificacion"] == "M14"
    assert "preventa" in cuerpo
    assert cuerpo["funciones"], "andes tiene funciones en venta (fn_normal, fn_segunda)"
    for f in cuerpo["funciones"]:
        _validar_funcion_resumen(f)
        assert f["venta_web_abierta"] is True, f
        assert f["estado"] in ("en_venta", "en_preventa"), f
        assert fecha(f["inicia_en"]) > ahora, f
        assert DINERO.match(f["precio_desde"]), f["precio_desde"]
        disp = f["disponibilidad"]
        assert isinstance(disp["libres"], int) and isinstance(disp["capacidad"], int)
        assert 0 <= disp["libres"] <= disp["capacidad"]


def test_CA_RF_CLI_02_1_ficha_filtrada_por_sede_y_fecha_trae_fn_normal(base: Apoyo, publico: Usuario) -> None:
    dia = _dia_d(base, publico)
    cuerpo = esperar_estado(
        publico.get(
            f"/peliculas/{base.pelicula_id('andes')}",
            params={"sede_id": base.sede_id("LOL"), "fecha": dia.isoformat()},
        ),
        200,
    )
    ids = {f["id"] for f in cuerpo["funciones"]}
    assert {base.funcion_id("fn_normal"), base.funcion_id("fn_segunda")} <= ids
    for f in cuerpo["funciones"]:
        assert f["sede"]["codigo"] == "LOL" and en_lima(f["inicia_en"]).date() == dia


def test_CA_RF_CLI_02_1_no_lista_funciones_sin_venta_web(base: Apoyo, publico: Usuario) -> None:
    # fn_empezada (en_curso) y fn_programada no tienen venta web abierta.
    excluidas = {base.funcion_id("fn_empezada"), base.funcion_id("fn_programada"), base.funcion_id("fn_tardia")}
    for alias in ("andes", "kuntur", "noche", "quipu", "selva", "robotito", "casona"):
        cuerpo = esperar_estado(publico.get(f"/peliculas/{base.pelicula_id(alias)}"), 200)
        assert not excluidas & {f["id"] for f in cuerpo["funciones"]}, alias


def test_CA_RF_CLI_02_1_detalle_de_funcion(base: Apoyo, publico: Usuario) -> None:
    detalle = esperar_estado(publico.get(f"/funciones/{base.funcion_id('fn_normal')}"), 200)
    _validar_funcion_resumen(detalle)
    assert detalle["ambito_fila"] == "general"
    for tipo in ("adulto", "nino", "adulto_mayor", "discapacidad"):
        assert DINERO.match(detalle["precios"]["regular"][tipo]), detalle["precios"]
    assert detalle["limites"]["max_asientos_por_compra"] == 10


# --- RN-18 (V02 §11) ------------------------------------------------------------
def test_RN_18_aviso_menores_solo_en_peliculas_apt(base: Apoyo, publico: Usuario) -> None:
    apt = esperar_estado(publico.get(f"/funciones/{base.funcion_id('fn_ingreso')}"), 200)
    assert apt["pelicula"]["clasificacion"] == "APT"
    assert apt.get("aviso_menores"), "una funcion APT debe traer aviso_menores (E07 §4.1)"
    m14 = esperar_estado(publico.get(f"/funciones/{base.funcion_id('fn_normal')}"), 200)
    assert m14["pelicula"]["clasificacion"] == "M14"
    assert not m14.get("aviso_menores"), "una funcion M14 no trae aviso_menores"
