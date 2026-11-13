"""Fase 1, T-009: cuentas de cliente, sesiones y consentimientos.

Criterios: CA-RF-CLI-17-1 a 3, CA-RF-CLI-19-1, CA-RF-CLI-20-1, CA-RF-CLI-21-1.
(CA-RF-CLI-17-4, la llave de acceso, es E2E: pruebas/e2e.)
"""

from __future__ import annotations

import uuid

import pytest

from kc.apoyo import Apoyo
from kc.flujos import (
    cuerpo_registro,
    ingresar_cliente,
    pedir_codigo,
    registrar_cliente,
    token_registro,
    version_documento,
)
from kc.http import Usuario, codigo, esperar_error, esperar_estado, hasta

pytestmark = pytest.mark.fase1

CLIENTE_SEMILLA = "cliente1@prueba.kuntur"


def _correo(prefijo: str) -> str:
    return f"{prefijo}-{uuid.uuid4().hex[:10]}@prueba.kuntur"


def _cuenta(cuerpo: dict) -> dict:
    return cuerpo.get("cuenta", cuerpo)


# --- CA-RF-CLI-17-1 -------------------------------------------------------------
def test_CA_RF_CLI_17_1_registro_por_codigo_da_sesion_sin_contrasena(base: Apoyo) -> None:
    correo = _correo("cli17")
    u = Usuario()
    token = token_registro(base, u, correo)
    cuerpo = esperar_estado(u.post("/cuentas", json=cuerpo_registro(u, token)), 201)
    cuenta = _cuenta(cuerpo)
    assert cuenta["correo"] == correo
    assert cuenta["tipo"] == "cliente"
    assert cuenta["rol"] == "cliente"
    assert "kc_sesion" in u.cookies, "POST /cuentas no entrego la cookie de sesion"
    assert "kc_csrf" in u.cookies, "POST /cuentas no entrego la cookie kc_csrf"
    yo = _cuenta(esperar_estado(u.get("/yo"), 200))
    assert yo["id"] == cuenta["id"]


def test_CA_RF_CLI_17_1_cookie_de_sesion_httponly_secure_samesite(base: Apoyo) -> None:
    correo = _correo("cli17c")
    u = Usuario()
    token = token_registro(base, u, correo)
    r = u.post("/cuentas", json=cuerpo_registro(u, token))
    esperar_estado(r, 201)
    linea = next(c for c in r.headers.get_list("set-cookie") if c.startswith("kc_sesion="))
    atributos = linea.lower()
    assert "httponly" in atributos and "secure" in atributos and "samesite=lax" in atributos, linea


# --- CA-RF-CLI-17-2 -------------------------------------------------------------
def test_CA_RF_CLI_17_2_cuenta_existente_codigo_correcto_da_sesion(base: Apoyo) -> None:
    u = ingresar_cliente(base, CLIENTE_SEMILLA)
    yo = _cuenta(esperar_estado(u.get("/yo"), 200))
    assert yo["correo"] == CLIENTE_SEMILLA


def test_CA_RF_CLI_17_2_codigo_incorrecto(base: Apoyo) -> None:
    correo = _correo("cli17i")
    registrar_cliente(base, correo)
    u = Usuario()
    correcto = pedir_codigo(base, u, correo)
    incorrecto = f"{(int(correcto) + 1) % 1_000_000:06d}"
    r = u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": incorrecto})
    esperar_error(r, "CODIGO_INVALIDO")
    assert "kc_sesion" not in u.cookies


def test_CA_RF_CLI_17_2_codigo_vencido_a_los_11_min(base: Apoyo) -> None:
    correo = _correo("cli17v")
    registrar_cliente(base, correo)
    u = Usuario()
    correcto = pedir_codigo(base, u, correo)
    base.avanzar(11 * 60)
    r = u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": correcto})
    esperar_error(r, "CODIGO_INVALIDO")


def test_CA_RF_CLI_17_2_codigo_ya_usado(base: Apoyo) -> None:
    correo = _correo("cli17u")
    registrar_cliente(base, correo)
    u = Usuario()
    correcto = pedir_codigo(base, u, correo)
    esperar_estado(u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": correcto}), 200)
    otro = Usuario()
    r = otro.post("/autenticacion/sesiones", json={"correo": correo, "codigo": correcto})
    esperar_error(r, "CODIGO_INVALIDO")


def test_CB67_pedir_otro_codigo_invalida_el_anterior(base: Apoyo) -> None:
    # E10 §2.1: "Pedir otro codigo invalida el anterior".
    correo = _correo("cb67")
    registrar_cliente(base, correo)
    u = Usuario()
    primero = pedir_codigo(base, u, correo)
    segundo = pedir_codigo(base, u, correo)
    if primero == segundo:
        pytest.skip("los dos codigos aleatorios coincidieron")
    esperar_error(
        u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": primero}), "CODIGO_INVALIDO"
    )
    esperar_estado(u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": segundo}), 200)


# --- CA-RF-CLI-17-3 -------------------------------------------------------------
def test_CA_RF_CLI_17_3_pedir_codigo_responde_igual_exista_o_no_la_cuenta(base: Apoyo) -> None:
    u = Usuario()
    existe = u.post("/autenticacion/codigos", json={"correo": CLIENTE_SEMILLA})
    no_existe = u.post("/autenticacion/codigos", json={"correo": _correo("nadie")})
    assert existe.status_code == 202, existe.text
    assert no_existe.status_code == 202, no_existe.text
    assert existe.content == no_existe.content
    assert existe.json() == {}
    # No se comparan tiempos: "tarda lo mismo" (E10 §2.1) no tiene umbral medible en V02.


# --- CA-RF-CLI-19-1 -------------------------------------------------------------
def test_CA_RF_CLI_19_1_listar_y_cerrar_otra_sesion(base: Apoyo) -> None:
    correo = _correo("cli19")
    a = registrar_cliente(base, correo)
    b = ingresar_cliente(base, correo)

    sesiones = esperar_estado(a.get("/yo/sesiones"), 200)["items"]
    assert len(sesiones) == 2, sesiones
    actuales = [s for s in sesiones if s["actual"]]
    assert len(actuales) == 1, sesiones
    otra = next(s for s in sesiones if not s["actual"])

    esperar_estado(b.get("/yo"), 200)
    esperar_estado(a.delete(f"/yo/sesiones/{otra['id']}"), 204)
    hasta(
        lambda: codigo(b.get("/yo")) == "NO_AUTENTICADO",
        maximo_s=1.0,
        cada_s=0.1,
        mensaje="la sesion cerrada sigue sirviendo despues de 1 s",
    )
    # La sesion que la cerro sigue viva.
    esperar_estado(a.get("/yo"), 200)
    restantes = esperar_estado(a.get("/yo/sesiones"), 200)["items"]
    assert [s["id"] for s in restantes] == [actuales[0]["id"]]


def test_CA_RF_CLI_19_1_no_puede_cerrar_sesion_de_otra_cuenta(base: Apoyo) -> None:
    a = registrar_cliente(base, _correo("cli19a"))
    b = registrar_cliente(base, _correo("cli19b"))
    sesion_b = esperar_estado(b.get("/yo/sesiones"), 200)["items"][0]
    esperar_error(a.delete(f"/yo/sesiones/{sesion_b['id']}"), "NO_ENCONTRADO")
    esperar_estado(b.get("/yo"), 200)


def test_CA_RF_CLI_19_1_cerrar_sesion_actual(base: Apoyo) -> None:
    u = registrar_cliente(base, _correo("cli19x"))
    esperar_estado(u.delete("/autenticacion/sesiones/actual"), 204)
    esperar_error(u.get("/yo"), "NO_AUTENTICADO")


def test_E07_1_post_con_sesion_sin_csrf_responde_sin_permiso(base: Apoyo) -> None:
    # E07 §1 / E10 §2.3: sin X-KC-CSRF -> 403 SIN_PERMISO (V01 §6, CSRF).
    u = registrar_cliente(base, _correo("csrf"))
    csrf = u.cookies.pop("kc_csrf")
    r = u.put("/yo/consentimientos/marketing", json={"otorgado": True})
    esperar_error(r, "SIN_PERMISO")
    u.cookies["kc_csrf"] = csrf
    r = u.put(
        "/yo/consentimientos/marketing",
        json={"otorgado": True},
        headers={"X-KC-CSRF": "valor-que-no-coincide"},
    )
    esperar_error(r, "SIN_PERMISO")


# --- CA-RF-CLI-20-1 -------------------------------------------------------------
def test_CA_RF_CLI_20_1_retirar_marketing_no_toca_terminos_ni_privacidad(base: Apoyo) -> None:
    u = registrar_cliente(base, _correo("cli20"), marketing=True)
    antes = esperar_estado(u.get("/yo/consentimientos"), 200)
    assert antes["marketing"]["otorgado"] is True

    r = u.put("/yo/consentimientos/marketing", json={"otorgado": False})
    respuesta = esperar_estado(r, 200)
    assert respuesta["marketing"]["otorgado"] is False

    despues = esperar_estado(u.get("/yo/consentimientos"), 200)
    assert despues["marketing"]["otorgado"] is False
    assert despues["terminos"] == antes["terminos"]
    assert despues["privacidad"] == antes["privacidad"]


# --- CA-RF-CLI-21-1 -------------------------------------------------------------
@pytest.mark.parametrize(
    "caso",
    ["sin_terminos", "sin_privacidad", "terminos_nulo", "no_declara_mayor_edad", "sin_declaracion"],
)
def test_CA_RF_CLI_21_1_registro_sin_aceptar_da_validacion(base: Apoyo, caso: str) -> None:
    correo = _correo("cli21")
    u = Usuario()
    token = token_registro(base, u, correo)
    cuerpo = cuerpo_registro(u, token)
    if caso == "sin_terminos":
        del cuerpo["consentimientos"]["terminos"]
    elif caso == "sin_privacidad":
        del cuerpo["consentimientos"]["privacidad"]
    elif caso == "terminos_nulo":
        cuerpo["consentimientos"]["terminos"] = None
    elif caso == "no_declara_mayor_edad":
        cuerpo["declara_mayor_edad"] = False
    else:
        del cuerpo["declara_mayor_edad"]
    esperar_error(u.post("/cuentas", json=cuerpo), "VALIDACION")
    assert "kc_sesion" not in u.cookies


def test_CA_RF_CLI_21_1_al_aceptar_queda_consentimiento_con_version_vigente(base: Apoyo) -> None:
    u = registrar_cliente(base, _correo("cli21ok"))
    publico = Usuario()
    consent = esperar_estado(u.get("/yo/consentimientos"), 200)
    assert consent["terminos"]["version"] == version_documento(publico, "terminos")
    assert consent["privacidad"]["version"] == version_documento(publico, "privacidad")
    assert consent["terminos"]["registrado_en"]
    assert consent["privacidad"]["registrado_en"]


def test_CA_RNF_LEG_01_1_registro_no_exige_dni_telefono_ni_nacimiento(base: Apoyo) -> None:
    # Parte de CA-RNF-LEG-01-1 que cubre T-009: el registro solo exige correo y nombre.
    u = registrar_cliente(base, _correo("leg01"))
    assert esperar_estado(u.get("/yo"), 200)


def test_E07_1_campo_desconocido_en_registro_da_validacion(base: Apoyo) -> None:
    # E07 §1: campos desconocidos en la entrada -> VALIDACION.
    u = Usuario()
    token = token_registro(base, u, _correo("extra"))
    cuerpo = cuerpo_registro(u, token)
    cuerpo["rol"] = "admin_ti"
    esperar_error(u.post("/cuentas", json=cuerpo), "VALIDACION")
