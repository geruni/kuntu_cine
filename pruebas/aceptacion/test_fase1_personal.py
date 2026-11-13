"""Fase 1, T-010: personal, segundo factor y control de acceso por rol.

Criterios: CA-RF-ADM-01-2, 3; CA-RF-ADM-02-1, 2.
Las pruebas de segundo factor usan el TOTP real (reloj real, pasos de 30 s):
cada cuenta se usa en un solo flujo para no esperar un paso nuevo.
"""

from __future__ import annotations

import uuid
from urllib.parse import parse_qs, urlparse

import pytest

from kc.apoyo import Apoyo
from kc.flujos import ingresar_personal, ingresar_personal_sin_mfa, totp_fresco, totp_incorrecto
from kc.http import Usuario, codigo, esperar_error, esperar_estado, hasta

pytestmark = pytest.mark.fase1

ADMIN = "admin@prueba.kuntur"


# --- CA-RF-ADM-01-2 -------------------------------------------------------------
def test_CA_RF_ADM_01_2_cambio_de_rol_revoca_la_sesion_y_quita_la_venta(base: Apoyo) -> None:
    admin = base.personal(ADMIN)
    cajero = base.personal("cajero.lol@prueba.kuntur")
    cajero_id = cajero.datos["cuenta_id"]
    assert cajero.datos["rol"] == "cajero"
    esperar_estado(cajero.get("/yo"), 200)

    r = admin.patch(f"/admin/personal/{cajero_id}", json={"rol": "personal_ingreso"})
    esperar_estado(r, 200)

    # CB-66: la sesion se revoca en el mismo cambio (la cache de sesion se borra).
    hasta(
        lambda: codigo(cajero.get("/yo")) == "NO_AUTENTICADO",
        maximo_s=1.0,
        cada_s=0.1,
        mensaje="la sesion del cajero sigue viva tras cambiarle el rol",
    )

    nuevo = base.personal("cajero.lol@prueba.kuntur")
    assert nuevo.datos["rol"] == "personal_ingreso"
    fn = base.funcion_id("fn_normal")
    # Ya no tiene taquilla.vender: no puede apartar para vender (E07 §6, E10 §4).
    r = nuevo.post("/apartados", json={"funcion_id": fn, "asiento_ids": [str(uuid.uuid4())]})
    esperar_error(r, "SIN_PERMISO")


def test_CA_RF_ADM_01_2_cambio_de_sede_tambien_revoca(base: Apoyo) -> None:
    admin = base.personal(ADMIN)
    cajero = base.personal("cajero.cus@prueba.kuntur")
    r = admin.patch(
        f"/admin/personal/{cajero.datos['cuenta_id']}", json={"sede_id": base.sede_id("TRU")}
    )
    esperar_estado(r, 200)
    hasta(lambda: codigo(cajero.get("/yo")) == "NO_AUTENTICADO", 1.0, 0.1, "sesion no revocada")


# --- CA-RF-ADM-01-3 -------------------------------------------------------------
@pytest.mark.parametrize("rol", ["cajero", "personal_ingreso", "supervisor_sede", "operaciones"])
def test_CA_RF_ADM_01_3_rol_con_sede_obligatoria_sin_sede_da_validacion(base: Apoyo, rol: str) -> None:
    admin = base.personal(ADMIN)
    r = admin.post(
        "/admin/personal",
        json={
            "correo": f"nuevo-{uuid.uuid4().hex[:8]}@prueba.kuntur",
            "nombre": "Personal Nuevo",
            "rol": rol,
            "contrasena_inicial": "Inicial-Segura-2026!",
        },
    )
    esperar_error(r, "VALIDACION")


def test_CA_RF_ADM_01_3_control_positivo_cajero_con_sede_se_crea(base: Apoyo) -> None:
    admin = base.personal(ADMIN)
    r = admin.post(
        "/admin/personal",
        json={
            "correo": f"nuevo-{uuid.uuid4().hex[:8]}@prueba.kuntur",
            "nombre": "Cajero Nuevo",
            "rol": "cajero",
            "sede_id": base.sede_id("LOL"),
            "contrasena_inicial": "Inicial-Segura-2026!",
        },
    )
    esperar_estado(r, 201)


@pytest.mark.parametrize(
    "correo",
    ["gerente1@prueba.kuntur", "finanzas@prueba.kuntur", "operaciones.lol@prueba.kuntur",
     "cajero.cus@prueba.kuntur"],
)
def test_CA_RF_ADM_01_3_solo_admin_ti_gestiona_personal(base: Apoyo, correo: str) -> None:
    otro = base.personal(correo)
    esperar_error(otro.get("/admin/personal"), "SIN_PERMISO")
    r = otro.post(
        "/admin/personal",
        json={
            "correo": f"intruso-{uuid.uuid4().hex[:8]}@prueba.kuntur",
            "nombre": "Intruso",
            "rol": "admin_ti",
            "contrasena_inicial": "Inicial-Segura-2026!",
        },
    )
    esperar_error(r, "SIN_PERMISO")


# --- CA-RF-ADM-02-1 -------------------------------------------------------------
@pytest.mark.lento
def test_CA_RF_ADM_02_1_sin_totp_todo_responde_mfa_requerido(base: Apoyo) -> None:
    correo = "operaciones.cus@prueba.kuntur"
    u, cuerpo = ingresar_personal_sin_mfa(correo)
    assert cuerpo["mfa"] == "verificar"
    for ruta in ("/admin/peliculas", "/admin/salas", "/yo/sesiones"):
        esperar_error(u.get(ruta), "MFA_REQUERIDO")

    esperar_error(
        u.post("/autenticacion/personal/totp/verificacion", json={"codigo": totp_incorrecto()}),
        "CODIGO_INVALIDO",
    )
    esperar_error(u.get("/admin/peliculas"), "MFA_REQUERIDO")

    sesion_previa = u.cookies["kc_sesion"]
    esperar_estado(
        u.post("/autenticacion/personal/totp/verificacion", json={"codigo": totp_fresco(correo)}), 200
    )
    # E10 §2.2: tras el TOTP se emite un token de sesion nuevo.
    assert u.cookies["kc_sesion"] != sesion_previa
    esperar_estado(u.get("/admin/peliculas"), 200)


def test_CA_RF_ADM_02_1_contrasena_incorrecta(base: Apoyo) -> None:
    u = Usuario()
    r = u.post(
        "/autenticacion/personal/sesiones",
        json={"correo": "supervisor.cus@prueba.kuntur", "contrasena": "No-Es-La-Contrasena-1"},
    )
    esperar_error(r, "CODIGO_INVALIDO")


# --- CA-RF-ADM-02-2 -------------------------------------------------------------
@pytest.mark.lento
def test_CA_RF_ADM_02_2_un_totp_usado_no_sirve_otra_vez(base: Apoyo) -> None:
    correo = "gerente2@prueba.kuntur"
    primero, _ = ingresar_personal_sin_mfa(correo)
    codigo_usado = totp_fresco(correo)
    esperar_estado(
        primero.post("/autenticacion/personal/totp/verificacion", json={"codigo": codigo_usado}), 200
    )
    segundo, _ = ingresar_personal_sin_mfa(correo)
    r = segundo.post("/autenticacion/personal/totp/verificacion", json={"codigo": codigo_usado})
    esperar_error(r, "CODIGO_INVALIDO")


@pytest.mark.lento
def test_CA_RF_ADM_02_2_tras_restablecer_mfa_debe_enrolar_de_nuevo(base: Apoyo) -> None:
    correo = "supervisor.lol@prueba.kuntur"
    admin = base.personal(ADMIN)
    afectado = base.personal(correo)
    esperar_estado(afectado.get("/yo"), 200)

    esperar_estado(
        admin.post(f"/admin/personal/{afectado.datos['cuenta_id']}/restablecimiento-mfa"), 204
    )
    # E10 §2.3: restablecer el segundo factor revoca las sesiones.
    hasta(lambda: codigo(afectado.get("/yo")) == "NO_AUTENTICADO", 1.0, 0.1, "sesion no revocada")

    u, cuerpo = ingresar_personal_sin_mfa(correo)
    assert cuerpo["mfa"] == "enrolar", cuerpo
    enrol = esperar_estado(u.post("/autenticacion/personal/totp/enrolamiento"), 200)
    assert enrol["uri_otpauth"].startswith("otpauth://totp/")
    secreto = enrol["secreto"]
    assert parse_qs(urlparse(enrol["uri_otpauth"]).query)["secret"][0] == secreto
    esperar_estado(
        u.post("/autenticacion/personal/totp/verificacion", json={"codigo": totp_fresco(correo, secreto)}),
        200,
    )
    esperar_estado(u.get("/yo"), 200)
    # Un enrolamiento ya confirmado no se repite.
    esperar_error(u.post("/autenticacion/personal/totp/enrolamiento"), "ESTADO_INVALIDO")


@pytest.mark.lento
def test_CA_RF_ADM_02_flujo_completo_con_totp_da_acceso(base: Apoyo) -> None:
    u = ingresar_personal("finanzas@prueba.kuntur")
    cuenta = esperar_estado(u.get("/yo"), 200)
    assert cuenta.get("cuenta", cuenta)["rol"] == "finanzas"
