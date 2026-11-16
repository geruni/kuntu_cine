"""Fase 4, T-032: ingreso en linea (dispositivos, funciones del dia, manifiesto,
validacion de ingreso, salida y reingreso).

Criterios: CA-RF-ING-01-1, 01-2 (CB-46); CA-RF-CLI-09-2, 09-3 (CB-41);
CA-RF-ING-04-1, 04-2 (CB-47, RN-37); CA-RF-ING-05-1 (RN-07); RN-36 y 7.2 de
V02 §11; CA-RNF-REN-04-1 (parte en linea, version de 200 validaciones);
permisos `ingreso.validar` (sede) y MFA del personal.

`fn_ingreso` (sala 5, `APT`) y `fn_m18` (sala 6, `M18`) inician 10 min despues
del reinicio: sus entradas se compran al empezar el archivo (`Almacen`), antes
de que cierre la venta web. Las pruebas con el reloj adelantado (RN-36,
anulada, 7.2) usan `fn_normal` y van al final; la de rendimiento reinicia el
escenario y va ultima.
"""

from __future__ import annotations

import statistics
import time
import uuid
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.flujos import ahora_prueba, fecha, ingresar_personal_sin_mfa
from kc.http import Usuario, esperar_error, esperar_estado, items
from kc.ingreso import (
    SUPERVISOR,
    Almacen,
    Lector,
    dentro,
    en_manifiesto,
    entrada_actual,
    entradas,
)
from kc.qr import carga, con_carga_alterada, firmado_con_otra_llave

pytestmark = pytest.mark.fase4

UMBRAL_P99_S = 1.0  # CA-RNF-REN-04-1


@pytest.fixture(scope="module")
def puerta(base: Apoyo) -> SimpleNamespace:
    """Lector registrado y entradas compradas mientras la web aun vende."""
    t = SimpleNamespace()
    t.ingreso = base.funcion_id("fn_ingreso")
    t.m18 = base.funcion_id("fn_m18")
    t.cusco = base.funcion_id("fn_cusco")
    t.normal = base.funcion_id("fn_normal")
    t.lol = base.sede_id("LOL")
    t.cus = base.sede_id("CUS")
    # Lo que inicia en 10 min, primero.
    t.adultos = Almacen(base, t.ingreso, "AB")  # 30 entradas adulto de fn_ingreso (pelicula APT)
    _, t.mayor_compra, (t.mayor,) = entradas(base, t.ingreso, ["C-1"], ["adulto_mayor"])
    t.cliente_m18, _, t.de_m18 = entradas(base, t.m18, ["A-1", "A-2"])
    t.cliente_reventa, _, (t.para_reventa,) = entradas(base, t.ingreso, ["D-1"])
    _, _, (t.de_cusco,) = entradas(base, t.cusco, ["A-1"])
    t.cliente_normal, t.compra_normal, t.de_normal = entradas(base, t.normal, ["A-1", "A-2", "A-3", "A-4"])
    t.cliente_anulada, t.compra_anulada, (t.anulada,) = entradas(base, t.normal, ["B-1"])
    # Para ENTRADA_ANULADA: la cancelacion cabe hasta 120 min antes del inicio (RN-27).
    esperar_estado(t.cliente_anulada.post(f"/compras/{t.compra_anulada['id']}/cancelacion"), 200)
    t.lector = Lector(base)
    t.lector.registrar_ok()
    t.sup = base.personal(SUPERVISOR["LOL"])
    return t


def _aceptada(res: dict[str, Any]) -> None:
    assert res["resultado"] == "aceptada" and res["motivo_rechazo"] is None, res


def _rechazada(res: dict[str, Any], motivo: str) -> None:
    assert res["resultado"] == "rechazada" and res["motivo_rechazo"] == motivo, res


# --- primero lo que depende de que fn_ingreso no haya iniciado ----------------------------------
def test_CA_RF_ING_01_2_entrada_en_reventa_da_ENTRADA_EN_REVENTA(puerta: SimpleNamespace) -> None:
    """Espera T-040 (`POST /reventas`). La oferta solo se publica antes del
    inicio (RN-31): esta prueba corre primero."""
    e = puerta.para_reventa
    esperar_estado(puerta.cliente_reventa.post("/reventas", json={"entrada_id": e["id"], "precio": e["precio"]}), 201)
    _rechazada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso]), "ENTRADA_EN_REVENTA")


# --- dispositivos, funciones del dia y manifiesto (E07 §8, §8.1) -----------------------------------
def test_E07_8_registrar_dispositivo_dos_veces_no_duplica(base: Apoyo, puerta: SimpleNamespace) -> None:
    lector = Lector(base, nombre="Puerta norte")
    uno = lector.registrar_ok()
    assert uno["id"] == lector.dispositivo_id and str(uno["sede_id"]) == puerta.lol, uno
    otra = lector.registrar()
    assert otra.status_code in (200, 201), otra.text
    assert otra.json()["id"] == lector.dispositivo_id


def test_E07_8_funciones_del_dia_con_ventana_de_ingreso(puerta: SimpleNamespace) -> None:
    lista = {str(f["id"]): f for f in items(esperar_estado(puerta.lector.funciones(puerta.lol), 200))}
    assert puerta.ingreso in lista and puerta.m18 in lista, list(lista)
    assert puerta.normal not in lista, "fn_normal es en dias: su ventana no toca las proximas 6 h"
    assert puerta.cusco not in lista
    f = lista[puerta.ingreso]
    inicia = fecha(f["inicia_en"])
    assert fecha(f["ingreso_abre_en"]) == inicia - timedelta(minutes=30), f  # E02 §10
    assert fecha(f["ingreso_cierra_en"]) == inicia + timedelta(minutes=30), f
    assert f["sala_numero"] == 5 and f["clasificacion"] == "APT", f


def test_E07_8_1_manifiesto_trae_todas_las_entradas_sin_datos_personales(puerta: SimpleNamespace) -> None:
    r = puerta.lector.manifiesto(puerta.ingreso)
    m = esperar_estado(r, 200)
    assert m["parametros"] == {"ingreso_abre_min_antes": 30, "ingreso_cierra_min_despues": 30}, m["parametros"]
    assert m["llaves"] and all(ll["kid"] and ll["clave_publica"] for ll in m["llaves"])
    (f,) = m["funciones"]
    assert str(f["id"]) == puerta.ingreso and f["sede_codigo"] == "LOL" and f["sala_numero"] == 5, f
    e = en_manifiesto(m, puerta.mayor["id"])
    assert e and e["estado"] == "vigente" and e["tipo_entrada"] == "adulto_mayor" and e["requiere_documento"] is True, e
    assert e["fuera"] is False
    correo = puerta.adultos.disponibles[0][0].datos.get("correo")
    assert correo and correo not in r.text, "el manifiesto no contiene datos personales (E07 §8.1)"


def test_E07_8_manifiesto_de_otra_sede_da_SIN_PERMISO(puerta: SimpleNamespace) -> None:
    """La sede se lee de la funcion pedida, no de la peticion."""
    esperar_error(puerta.lector.manifiesto(puerta.cusco), "SIN_PERMISO")
    esperar_error(puerta.lector.funciones(puerta.cus), "SIN_PERMISO")


@pytest.mark.parametrize("quien", ["cliente", "cajero.lol@prueba.kuntur"])
def test_E10_4_sin_ingreso_validar_no_valida(base: Apoyo, puerta: SimpleNamespace, quien: str) -> None:
    u: Usuario = base.cliente_nuevo("puerta") if quien == "cliente" else base.personal(quien)
    cuerpo = puerta.lector.cuerpo_validacion(puerta.adultos.disponibles[-1][2]["token_qr"], [puerta.ingreso])
    esperar_error(u.post("/ingreso/validaciones", json=cuerpo), "SIN_PERMISO")
    esperar_error(u.get("/ingreso/manifiesto", params={"funcion_id": puerta.ingreso}), "SIN_PERMISO")


def test_E10_2_2_personal_de_ingreso_sin_segundo_factor_recibe_MFA_REQUERIDO(puerta: SimpleNamespace) -> None:
    sin_mfa, _ = ingresar_personal_sin_mfa("ingreso2.lol@prueba.kuntur")
    try:
        cuerpo = puerta.lector.cuerpo_validacion(puerta.adultos.disponibles[-1][2]["token_qr"], [puerta.ingreso])
        esperar_error(sin_mfa.post("/ingreso/validaciones", json=cuerpo), "MFA_REQUERIDO")
    finally:
        sin_mfa.cerrar()


# --- CA-RF-ING-01-1, CA-RF-CLI-09-3 ----------------------------------------------------------------
def test_CA_RF_ING_01_1_entrada_vigente_se_acepta_y_queda_usada(puerta: SimpleNamespace) -> None:
    cliente, compra, e = puerta.adultos.tomar()
    res = puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso])
    _aceptada(res)
    assert str(res["entrada"]["id"]) == e["id"] and res["entrada"]["asiento_etiqueta"] == e["asiento_etiqueta"], res
    assert res["entrada"]["sala_numero"] == 5, res
    assert res["aforo"]["capacidad"] == 150 and res["aforo"]["dentro"] >= 1, res
    assert entrada_actual(cliente, compra["id"], e["id"])["estado"] == "usada"
    assert en_manifiesto(puerta.lector.manifiesto_ok(puerta.ingreso), e["id"])["estado"] == "usada"


def test_CA_RF_CLI_09_3_entrada_ya_validada_da_ENTRADA_YA_USADA(puerta: SimpleNamespace) -> None:
    e = puerta.adultos.tomar_entrada()
    _aceptada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso]))
    _rechazada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso]), "ENTRADA_YA_USADA")
    # Otra puerta de la misma sede tampoco la deja pasar (CB-41).
    otra = Lector(puerta.lector.apoyo, "ingreso2.lol@prueba.kuntur")
    otra.registrar_ok()
    _rechazada(otra.validar_ok(e["token_qr"], [puerta.ingreso]), "ENTRADA_YA_USADA")


def test_E07_8_2_repetir_el_mismo_id_devuelve_lo_mismo_sin_efecto(puerta: SimpleNamespace) -> None:
    e = puerta.adultos.tomar_entrada()
    id_ = str(uuid.uuid4())
    primera = puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso], id_=id_)
    _aceptada(primera)
    antes = dentro(puerta.sup, puerta.lol, puerta.ingreso)
    segunda = puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso], id_=id_)
    assert segunda["resultado"] == "aceptada" and segunda["id"] == id_, segunda
    assert dentro(puerta.sup, puerta.lol, puerta.ingreso) == antes, "repetir el id no cambia el aforo"


# --- CA-RF-ING-01-2 (CB-46) -------------------------------------------------------------------------
def test_CA_RF_ING_01_2_entrada_de_fn_m18_con_solo_fn_ingreso_activa_da_OTRA_FUNCION(puerta: SimpleNamespace) -> None:
    res = puerta.lector.validar_ok(puerta.de_m18[0]["token_qr"], [puerta.ingreso])
    _rechazada(res, "OTRA_FUNCION")
    # "La respuesta indica sala y hora correctas" (E09 §10.1): la sala de fn_m18 es la 6.
    assert (res.get("entrada") or {}).get("sala_numero") == 6, res


def test_CA_RF_ING_01_2_entrada_de_fn_cusco_da_OTRA_SEDE(puerta: SimpleNamespace) -> None:
    _rechazada(puerta.lector.validar_ok(puerta.de_cusco["token_qr"], [puerta.ingreso]), "OTRA_SEDE")


def test_CA_RF_ING_01_2_entrada_de_fn_normal_da_FUERA_DE_HORARIO(puerta: SimpleNamespace) -> None:
    e = puerta.de_normal[0]
    _rechazada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso, puerta.normal]), "FUERA_DE_HORARIO")
    assert entrada_actual(puerta.cliente_normal, puerta.compra_normal["id"], e["id"])["estado"] == "vigente"


# --- CA-RF-CLI-09-2 -------------------------------------------------------------------------------
def test_CA_RF_CLI_09_2_carga_alterada_da_FIRMA_INVALIDA(puerta: SimpleNamespace) -> None:
    e = puerta.adultos.tomar_entrada()
    _rechazada(puerta.lector.validar_ok(con_carga_alterada(e["token_qr"]), [puerta.ingreso]), "FIRMA_INVALIDA")
    # Cambiar la tarifa (E09 §9.1: `t` y el bit 0 de `d`). La entrada es adulto de una
    # pelicula APT (t="AD", d=0): se pasa a adulto mayor con documento, para que la
    # carga cambie de verdad (duda 143 de la implementadora: antes salia identica).
    datos, _ = carga(e["token_qr"])
    otra_tarifa = con_carga_alterada(
        e["token_qr"], t="AM" if datos["t"] == "AD" else "AD", d=int(datos["d"]) ^ 1
    )
    assert otra_tarifa != e["token_qr"], "la carga alterada debe ser distinta del original"
    _rechazada(puerta.lector.validar_ok(otra_tarifa, [puerta.ingreso]), "FIRMA_INVALIDA")
    _aceptada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso]))  # el original sigue valido


def test_CA_RF_CLI_09_2_firmado_con_otra_llave_da_FIRMA_INVALIDA(puerta: SimpleNamespace) -> None:
    e = puerta.adultos.tomar_entrada()
    _rechazada(puerta.lector.validar_ok(firmado_con_otra_llave(e["token_qr"]), [puerta.ingreso]), "FIRMA_INVALIDA")
    _aceptada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso]))


def test_E09_9_2_texto_que_no_es_un_token_da_QR_ILEGIBLE(puerta: SimpleNamespace) -> None:
    _rechazada(puerta.lector.validar_ok("https://ejemplo.pe/no-es-una-entrada", [puerta.ingreso]), "QR_ILEGIBLE")


# --- CA-RF-ING-04 (CB-47, RN-37) ---------------------------------------------------------------------
def test_CA_RF_ING_04_1_salida_y_reingreso_mueven_el_aforo(puerta: SimpleNamespace) -> None:
    e = puerta.adultos.tomar_entrada()
    f = [puerta.ingreso]
    _aceptada(puerta.lector.validar_ok(e["token_qr"], f))
    base_dentro = dentro(puerta.sup, puerta.lol, puerta.ingreso)

    salida = puerta.lector.validar_ok(e["token_qr"], f, tipo="salida")
    _aceptada(salida)
    assert dentro(puerta.sup, puerta.lol, puerta.ingreso) == base_dentro - 1
    reingreso = puerta.lector.validar_ok(e["token_qr"], f, tipo="reingreso")
    _aceptada(reingreso)
    assert dentro(puerta.sup, puerta.lol, puerta.ingreso) == base_dentro
    _rechazada(puerta.lector.validar_ok(e["token_qr"], f, tipo="reingreso"), "SIN_SALIDA_REGISTRADA")
    assert dentro(puerta.sup, puerta.lol, puerta.ingreso) == base_dentro


def test_CA_RF_ING_04_2_salida_de_quien_no_ingreso_da_ENTRADA_NO_INGRESADA(puerta: SimpleNamespace) -> None:
    e = puerta.adultos.tomar_entrada()
    antes = dentro(puerta.sup, puerta.lol, puerta.ingreso)
    _rechazada(puerta.lector.validar_ok(e["token_qr"], [puerta.ingreso], tipo="salida"), "ENTRADA_NO_INGRESADA")
    assert dentro(puerta.sup, puerta.lol, puerta.ingreso) == antes


# --- CA-RF-ING-05-1 (RN-07, RN-17) ----------------------------------------------------------------------
def test_CA_RF_ING_05_1_adulto_mayor_pide_documento(puerta: SimpleNamespace) -> None:
    res = puerta.lector.validar_ok(puerta.mayor["token_qr"], [puerta.ingreso])
    _aceptada(res)
    assert res["verificar"]["documento"] is True, res
    assert res["verificar"].get("documento_texto"), "falta el texto del documento a verificar"
    assert res["verificar"]["edad_18"] is False, res  # fn_ingreso es APT
    assert res["entrada"]["tipo_entrada"] == "adulto_mayor", res


def test_CA_RF_ING_05_1_entrada_de_fn_m18_pide_mayoria_de_edad(puerta: SimpleNamespace) -> None:
    res = puerta.lector.validar_ok(puerta.de_m18[1]["token_qr"], [puerta.m18])
    _aceptada(res)
    assert res["verificar"]["edad_18"] is True and res["verificar"]["documento"] is False, res


def test_CA_RF_ING_05_1_adulto_en_pelicula_APT_no_pide_nada(puerta: SimpleNamespace) -> None:
    res = puerta.lector.validar_ok(puerta.adultos.tomar_entrada()["token_qr"], [puerta.ingreso])
    _aceptada(res)
    assert res["verificar"]["documento"] is False and res["verificar"]["edad_18"] is False, res


# --- con el reloj adelantado: RN-36, anulada y 7.2 (al final del archivo, en este orden) --------------------
def _segundos_hasta(apoyo: Apoyo, funcion_id: str, campo: str = "inicia_en") -> float:
    detalle = esperar_estado(Usuario().get(f"/funciones/{funcion_id}"), 200)
    return (fecha(detalle[campo]) - ahora_prueba(apoyo)).total_seconds()


def _ir_a(apoyo: Apoyo, puerta: SimpleNamespace, segundos_respecto_del_inicio: int) -> None:
    """Adelanta el reloj hasta `inicio + segundos` de fn_normal y renueva las
    sesiones de personal (vencen a las 12 h, V03 §2)."""
    falta = _segundos_hasta(apoyo, puerta.normal) + segundos_respecto_del_inicio
    if falta < 0:
        pytest.fail(f"el reloj ya paso ese instante por {-falta:.0f} s (otra prueba lo adelanto de mas)")
    apoyo.avanzar(int(falta))
    puerta.lector.renovar_sesion()
    puerta.sup = apoyo.personal(SUPERVISOR["LOL"])


def test_RN_36_a_31_min_antes_fuera_de_horario_y_a_30_min_aceptada(base: Apoyo, puerta: SimpleNamespace) -> None:
    """El reloj sigue corriendo mientras la prueba avanza: los bordes se toman
    con 5 a 15 s de margen hacia dentro (como la duda 28 de la fase 3)."""
    f = [puerta.normal]
    _ir_a(base, puerta, -(31 * 60 + 15))
    _rechazada(puerta.lector.validar_ok(puerta.de_normal[1]["token_qr"], f), "FUERA_DE_HORARIO")
    _ir_a(base, puerta, -(30 * 60 - 5))
    _aceptada(puerta.lector.validar_ok(puerta.de_normal[1]["token_qr"], f))


def test_CA_RF_ING_01_2_entrada_anulada_da_ENTRADA_ANULADA(puerta: SimpleNamespace) -> None:
    """Se cancelo en el accesorio (la cancelacion solo cabe hasta 120 min
    antes, RN-27); ahora la ventana de ingreso de fn_normal esta abierta."""
    _rechazada(puerta.lector.validar_ok(puerta.anulada["token_qr"], [puerta.normal]), "ENTRADA_ANULADA")


def test_RN_36_b_31_min_despues_fuera_de_horario(base: Apoyo, puerta: SimpleNamespace) -> None:
    _ir_a(base, puerta, 31 * 60 + 5)
    _rechazada(puerta.lector.validar_ok(puerta.de_normal[2]["token_qr"], [puerta.normal]), "FUERA_DE_HORARIO")


def test_7_2_entrada_no_ingresada_vence_al_terminar_la_funcion(base: Apoyo, puerta: SimpleNamespace) -> None:
    sin_usar, usada = puerta.de_normal[2], puerta.de_normal[1]
    restante = _segundos_hasta(base, puerta.normal, "termina_en")
    base.avanzar(max(int(restante) + 5, 1))
    base.trabajo("vencer_entradas")
    c = puerta.compra_normal["id"]
    assert entrada_actual(puerta.cliente_normal, c, sin_usar["id"])["estado"] == "vencida"
    assert entrada_actual(puerta.cliente_normal, c, usada["id"])["estado"] == "usada"


# --- CA-RNF-REN-04-1, parte en linea (reinicia el escenario: va ultima) -----------------------------------
@pytest.mark.lento
def test_CA_RNF_REN_04_1_200_validaciones_en_linea_p99_menor_a_1_s(base_fresco: Apoyo) -> None:
    """Version reducida del criterio (500 seguidas: la prueba de carga de la
    fase 8). 150 ingresos (todas las butacas de fn_ingreso) y 50 salidas, una
    tras otra, sin carga en paralelo."""
    fid = base_fresco.funcion_id("fn_ingreso")
    almacen = Almacen(base_fresco, fid, "ABCDEFGHI")  # 135 butacas
    ultimas: list[dict[str, Any]] = []
    for grupo in (["J-3", "J-4"], [f"J-{n}" for n in range(5, 12)], ["J-12", "J-13"]):  # sin silla de ruedas
        ultimas += entradas(base_fresco, fid, grupo)[2]
    tokens = [e["token_qr"] for (_, _, e) in almacen.disponibles] + [e["token_qr"] for e in ultimas]
    assert len(tokens) == 146
    lector = Lector(base_fresco)
    lector.registrar_ok()
    pasos = [(t, "ingreso") for t in tokens] + [(t, "salida") for t in tokens[:54]]
    tiempos: list[float] = []
    for token, tipo in pasos:
        t0 = time.perf_counter()
        r = lector.validar(token, [fid], tipo=tipo)
        # Se descuenta la pausa del ritmo de las pruebas (kc.http): no es tiempo del sistema.
        tiempos.append(time.perf_counter() - t0 - lector.u.ultima_espera_s)
        assert r.status_code == 200 and r.json()["resultado"] == "aceptada", r.text
    tiempos.sort()
    p99 = tiempos[int(len(tiempos) * 0.99) - 1]
    resumen = (f"{len(tiempos)} validaciones: p50 {statistics.median(tiempos) * 1000:.0f} ms, "
               f"p95 {tiempos[int(len(tiempos) * 0.95) - 1] * 1000:.0f} ms, p99 {p99 * 1000:.0f} ms, "
               f"max {tiempos[-1] * 1000:.0f} ms")
    print(resumen)
    assert p99 <= UMBRAL_P99_S, resumen

