"""Personal, segundo factor y permisos de punta a punta (T-010)."""

import time
import uuid
from typing import Any

import pytest
from sqlalchemy import text

from kuntur.cuentas import totp
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from semilla.cuentas import CONTRASENA_PERSONAL, SECRETO_TOTP

ADMIN = "admin@prueba.kuntur"
GERENTE = "gerente1@prueba.kuntur"


def _codigo(r: Any) -> str | None:
    return r.json().get("codigo")  # type: ignore[no-any-return]


def _totp(secreto: bytes = SECRETO_TOTP) -> str:
    return totp.codigo_en(secreto, int(time.time() // 30))


async def _sin_mfa(
    sistema: Sistema, correo: str, contrasena: str = CONTRASENA_PERSONAL
) -> Navegador:
    n = sistema.navegador()
    r = await n.post(
        "/autenticacion/personal/sesiones", json={"correo": correo, "contrasena": contrasena}
    )
    assert r.status_code == 200, r.text
    return n


async def _con_mfa(sistema: Sistema, correo: str) -> Navegador:
    r = await sistema.http.post("/api/prueba/sesiones-personal", json={"correo": correo})
    assert r.status_code == 200, r.text
    n = sistema.navegador()
    n.cookies = {"kc_sesion": r.json()["cookie_sesion"], "kc_csrf": r.json()["csrf"]}
    return n


async def _crear(admin: Navegador, **datos: Any) -> Any:
    cuerpo = {
        "correo": f"p-{uuid.uuid4().hex[:8]}@prueba.kuntur",
        "nombre": "Personal Nuevo",
        "rol": "finanzas",
        "contrasena_inicial": "Inicial-Segura-2026!",
        **datos,
    }
    return await admin.post("/admin/personal", json=cuerpo)


async def _auditoria(sistema: Sistema, accion: str) -> list[Any]:
    async with sistema.bd.transaccion() as s:
        filas = await s.execute(
            text("SELECT entidad_id, datos FROM auditoria WHERE accion = :a ORDER BY seq"),
            {"a": accion},
        )
        return list(filas)


# --- CA-RF-ADM-02-1, 2 -------------------------------------------------------------------


async def test_sin_totp_todo_es_mfa_requerido_y_con_totp_hay_token_nuevo(sistema: Sistema) -> None:
    n = await _sin_mfa(sistema, ADMIN)
    assert n.ultima is not None and n.ultima.json() == {"mfa": "verificar"}
    for ruta in ("/yo", "/yo/sesiones", "/admin/personal"):
        r = await n.get(ruta)
        assert (r.status_code, _codigo(r)) == (403, "MFA_REQUERIDO")
    malo = await n.post("/autenticacion/personal/totp/verificacion", json={"codigo": "000000"})
    if _totp() != "000000":
        assert _codigo(malo) == "CODIGO_INVALIDO"
    previo = dict(n.cookies)
    r = await n.post("/autenticacion/personal/totp/verificacion", json={"codigo": _totp()})
    assert r.status_code == 200
    assert r.json()["rol"] == "admin_ti"
    assert n.cookies["kc_sesion"] != previo["kc_sesion"]
    assert (await n.get("/admin/personal")).status_code == 200
    viejo = sistema.navegador()
    viejo.cookies = previo
    assert _codigo(await viejo.get("/yo")) == "NO_AUTENTICADO"


async def test_un_totp_usado_no_sirve_otra_vez(sistema: Sistema) -> None:
    codigo = _totp()
    primero = await _sin_mfa(sistema, GERENTE)
    r = await primero.post("/autenticacion/personal/totp/verificacion", json={"codigo": codigo})
    assert r.status_code == 200
    segundo = await _sin_mfa(sistema, GERENTE)
    r = await segundo.post("/autenticacion/personal/totp/verificacion", json={"codigo": codigo})
    assert _codigo(r) == "CODIGO_INVALIDO"


async def test_contrasena_incorrecta_o_correo_desconocido(sistema: Sistema) -> None:
    n = sistema.navegador()
    for correo, clave in ((ADMIN, "No-Es-La-Contrasena-1"), ("nadie@prueba.kuntur", "x")):
        r = await n.post(
            "/autenticacion/personal/sesiones", json={"correo": correo, "contrasena": clave}
        )
        assert (r.status_code, _codigo(r)) == (401, "CODIGO_INVALIDO")
    assert "kc_sesion" not in n.cookies


async def test_restablecer_mfa_revoca_y_obliga_a_enrolar(sistema: Sistema) -> None:
    admin = await _con_mfa(sistema, ADMIN)
    afectado = await _con_mfa(sistema, "finanzas@prueba.kuntur")
    cuenta_id = (await afectado.get("/yo")).json()["id"]
    r = await admin.post(f"/admin/personal/{cuenta_id}/restablecimiento-mfa")
    assert r.status_code == 204
    assert _codigo(await afectado.get("/yo")) == "NO_AUTENTICADO"
    assert len(await _auditoria(sistema, "personal.mfa_restablecido")) == 1

    n = await _sin_mfa(sistema, "finanzas@prueba.kuntur")
    assert n.ultima is not None and n.ultima.json() == {"mfa": "enrolar"}
    enrol = (await n.post("/autenticacion/personal/totp/enrolamiento")).json()
    assert enrol["uri_otpauth"].startswith("otpauth://totp/")
    secreto = totp.desde_base32(enrol["secreto"])
    r = await n.post("/autenticacion/personal/totp/verificacion", json={"codigo": _totp(secreto)})
    assert r.status_code == 200
    assert (await n.get("/yo")).status_code == 200
    r = await n.post("/autenticacion/personal/totp/enrolamiento")
    assert (r.status_code, _codigo(r)) == (409, "ESTADO_INVALIDO")


# --- CA-RF-ADM-01-2, 3 -------------------------------------------------------------------


@pytest.mark.usefixtures("sin_limites_de_peticiones")
async def test_crear_personal_valida_rol_sede_y_contrasena(sistema: Sistema) -> None:
    admin = await _con_mfa(sistema, ADMIN)
    for rol in ("cajero", "personal_ingreso", "supervisor_sede", "operaciones"):
        assert _codigo(await _crear(admin, rol=rol)) == "VALIDACION"
    assert _codigo(await _crear(admin, rol="finanzas", sede_id=str(uuid.uuid4()))) == "VALIDACION"
    assert _codigo(await _crear(admin, rol="cajero", sede_id=str(uuid.uuid4()))) == "VALIDACION"
    assert _codigo(await _crear(admin, rol="jefe")) == "VALIDACION"
    assert _codigo(await _crear(admin, contrasena_inicial="corta")) == "VALIDACION"
    assert _codigo(await _crear(admin, contrasena_inicial="password1234")) == "VALIDACION"
    assert _codigo(await _crear(admin, correo=GERENTE)) == "VALIDACION"
    r = await _crear(admin, rol="gerencia_comercial")
    assert r.status_code == 201
    creado = r.json()
    assert (creado["rol"], creado["debe_cambiar_contrasena"], creado["mfa_enrolado"]) == (
        "gerencia_comercial",
        True,
        False,
    )
    [(entidad, datos)] = await _auditoria(sistema, "personal.creado")
    assert entidad == creado["id"]
    assert creado["correo"] not in str(datos)
    lista = (await admin.get("/admin/personal", params={"limite": 2})).json()
    assert len(lista["items"]) == 2 and lista["cursor_siguiente"]


async def test_solo_admin_ti_gestiona_personal(sistema: Sistema) -> None:
    for correo in (GERENTE, "finanzas@prueba.kuntur"):
        otro = await _con_mfa(sistema, correo)
        assert _codigo(await otro.get("/admin/personal")) == "SIN_PERMISO"
        assert _codigo(await _crear(otro, rol="admin_ti")) == "SIN_PERMISO"
    cliente = (
        await sistema.http.post("/api/prueba/sesiones", json={"correos": ["c@prueba.kuntur"]})
    ).json()["items"][0]
    n = sistema.navegador()
    n.cookies = {"kc_sesion": cliente["cookie_sesion"], "kc_csrf": cliente["csrf"]}
    assert _codigo(await n.get("/admin/personal")) == "SIN_PERMISO"
    assert _codigo(await sistema.navegador().get("/admin/personal")) == "NO_AUTENTICADO"


async def test_yo_trae_los_permisos_del_rol(sistema: Sistema) -> None:
    # T-051: la web decide qué pantallas mostrar con esta lista.
    gerente = await _con_mfa(sistema, GERENTE)
    yo = (await gerente.get("/yo")).json()
    assert "panel.ver" in yo["permisos"] and "personal.administrar" not in yo["permisos"]
    assert yo["permisos"] == sorted(yo["permisos"])


async def test_primer_ingreso_obliga_a_cambiar_la_contrasena(sistema: Sistema) -> None:
    admin = await _con_mfa(sistema, ADMIN)
    correo = f"nuevo-{uuid.uuid4().hex[:6]}@prueba.kuntur"
    assert (await _crear(admin, correo=correo)).status_code == 201
    n = await _sin_mfa(sistema, correo, "Inicial-Segura-2026!")
    secreto = totp.desde_base32(
        (await n.post("/autenticacion/personal/totp/enrolamiento")).json()["secreto"]
    )
    r = await n.post("/autenticacion/personal/totp/verificacion", json={"codigo": _totp(secreto)})
    assert r.status_code == 200
    assert _codigo(await n.get("/yo")) == "SIN_PERMISO"
    otra = await _sin_mfa(sistema, correo, "Inicial-Segura-2026!")

    def cambio(actual: str, nueva: str) -> dict[str, str]:
        return {"actual": actual, "nueva": nueva}

    r = await n.put("/yo/contrasena", json=cambio("Otra-Cosa-123456", "Nueva-Segura-2026!"))
    assert _codigo(r) == "CODIGO_INVALIDO"
    r = await n.put("/yo/contrasena", json=cambio("Inicial-Segura-2026!", "password1234"))
    assert _codigo(r) == "VALIDACION"
    r = await n.put("/yo/contrasena", json=cambio("Inicial-Segura-2026!", "Inicial-Segura-2026!"))
    assert _codigo(r) == "VALIDACION"
    r = await n.put("/yo/contrasena", json=cambio("Inicial-Segura-2026!", "Nueva-Segura-2026!"))
    assert r.status_code == 204
    assert (await n.get("/yo")).status_code == 200
    assert _codigo(await otra.get("/yo")) == "NO_AUTENTICADO"  # cierra las demas


async def test_cambiar_rol_sede_o_estado_revoca_las_sesiones(sistema: Sistema) -> None:
    admin = await _con_mfa(sistema, ADMIN)
    sede = (await sistema.semilla())["sedes"]["LOL"]
    nuevo = (await _crear(admin, rol="cajero", sede_id=sede)).json()
    cuenta_id = nuevo["id"]
    afectado = await _con_mfa(sistema, nuevo["correo"])
    r = await admin.patch(f"/admin/personal/{cuenta_id}", json={"rol": "personal_ingreso"})
    assert r.status_code == 200
    assert (r.json()["rol"], r.json()["sede_id"]) == ("personal_ingreso", sede)
    assert _codigo(await afectado.get("/yo/sesiones")) == "NO_AUTENTICADO"

    r = await admin.patch(f"/admin/personal/{cuenta_id}", json={"rol": "finanzas"})
    assert _codigo(r) == "VALIDACION"  # finanzas no lleva sede: hay que quitarla
    r = await admin.patch(f"/admin/personal/{cuenta_id}", json={"rol": "finanzas", "sede_id": None})
    assert r.json()["sede_id"] is None

    activo = await _con_mfa(sistema, nuevo["correo"])
    r = await admin.patch(f"/admin/personal/{cuenta_id}", json={"activo": False})
    assert r.json()["activo"] is False
    assert _codigo(await activo.get("/yo")) == "NO_AUTENTICADO"
    r = await sistema.http.post("/api/prueba/sesiones-personal", json={"correo": nuevo["correo"]})
    assert r.status_code == 404
    cambios = await _auditoria(sistema, "personal.modificado")
    assert [d["despues"]["rol"] for _, d in cambios] == ["personal_ingreso", "finanzas", "finanzas"]
    assert _codigo(await admin.patch(f"/admin/personal/{uuid.uuid4()}", json={})) == "NO_ENCONTRADO"


# --- parametros (duda 17) ----------------------------------------------------------------


async def test_parametros_solo_para_gerencia_y_auditados(sistema: Sistema) -> None:
    gerente = await _con_mfa(sistema, GERENTE)
    lista = (await gerente.get("/admin/parametros")).json()["items"]
    assert len(lista) == 32
    r = await gerente.put("/admin/parametros/apartado_duracion_seg", json={"valor": 120})
    assert (r.status_code, r.json()["valor"]) == (200, 120)
    r = await gerente.put("/admin/parametros/max_asientos_por_compra", json={"valor": 0})
    assert _codigo(r) == "VALIDACION"
    r = await gerente.put("/admin/parametros/no_existe", json={"valor": 1})
    assert _codigo(r) == "NO_ENCONTRADO"
    [(clave, datos)] = await _auditoria(sistema, "parametro.modificado")
    assert (clave, datos["antes"], datos["despues"]) == ("apartado_duracion_seg", 480, 120)

    finanzas = await _con_mfa(sistema, "finanzas@prueba.kuntur")
    assert _codigo(await finanzas.get("/admin/parametros")) == "SIN_PERMISO"
    r = await finanzas.put("/admin/parametros/max_asientos_por_compra", json={"valor": 8})
    assert _codigo(r) == "SIN_PERMISO"
    assert _codigo(await sistema.navegador().get("/admin/parametros")) == "NO_AUTENTICADO"
