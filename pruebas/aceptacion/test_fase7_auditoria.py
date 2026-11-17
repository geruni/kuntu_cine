"""Fase 7, T-046: consulta de auditoria (CA-RF-FIN-04-1) y cadena integra (CA-RF-ADM-03-1, 2;
INV-17; CB-68).

Las acciones se generan con las rutas de las fases anteriores (E02 §15) y se buscan por
`accion` y `entidad_id`. Ningun registro debe traer datos personales (E09 §12).

Reloj: ninguna prueba lo mueve, salvo la ultima (ancla diaria), que lo adelanta hasta las
00:06 del dia siguiente (hora de Lima): `ancla_auditoria` corre a las 00:05 (E02 §9).

CB-68 (un registro alterado o borrado por un administrador de la base): la verificadora solo
tiene SQL de lectura y V03 §2 no ofrece una ruta para alterar un registro. Esa mitad se omite
y queda como duda; la otra mitad (la aplicacion no puede alterarla) se mira en el catalogo.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from kc import auditoria as au
from kc import precios as pr
from kc.apoyo import Apoyo
from kc.asientos import con_pase, ids
from kc.caja import Caja
from kc.cancelaciones import cancelar_ok, operaciones
from kc.compras import completada, completar_reembolsos
from kc.cortesias import bloquear_ok, desbloquear, emitir_ok
from kc.flujos import LIMA, ahora_prueba, dia_lima_a_las
from kc.http import esperar_error, esperar_estado
from kc.sql import filas

pytestmark = pytest.mark.fase7

GERENTE = "gerente1@prueba.kuntur"
FINANZAS = "finanzas@prueba.kuntur"
CON_PERMISO = (GERENTE, FINANZAS, au.ADMIN)  # auditoria.ver (E10 §4)
SIN_PERMISO = ("cajero.lol@prueba.kuntur", "supervisor.lol@prueba.kuntur", "operaciones.lol@prueba.kuntur",
               "ingreso.lol@prueba.kuntur")


def _parametro(ger: Any, clave: str) -> Any:
    cuerpo = esperar_estado(ger.get("/admin/parametros"), 200)
    lista = cuerpo if isinstance(cuerpo, list) else cuerpo.get("items", cuerpo)
    if isinstance(lista, dict):
        return lista[clave]
    return next(p.get("valor") for p in lista if p.get("clave") == clave)


@pytest.fixture(scope="module")
def hechos(base: Apoyo) -> SimpleNamespace:
    """Una accion de cada tipo que generan las fases 0 a 6, con datos personales reconocibles
    alrededor (correo y nombre del personal nuevo, correo del cliente)."""
    h = SimpleNamespace(personales=[])
    ger = base.personal(GERENTE)
    admin = base.personal(au.ADMIN)
    ope = operaciones(base)

    # parametro.modificado (RF-GER-16): se cambia y se devuelve.
    antes = _parametro(ger, "cortesia_umbral_masiva")
    esperar_estado(ger.put("/admin/parametros/cortesia_umbral_masiva", json={"valor": int(antes) + 1}), 200)
    esperar_estado(ger.put("/admin/parametros/cortesia_umbral_masiva", json={"valor": antes}), 200)
    h.parametro = "cortesia_umbral_masiva"

    # precio.version_publicada / aprobada (RF-GER-06): una copia sin cambios.
    v = pr.borrador(ger)
    pr.publicar_vigente(base, ger, v)
    h.version_id = str(v["id"])

    # personal.creado, personal.modificado, personal.mfa_restablecido (RF-ADM-01, 02).
    sufijo = uuid.uuid4().hex[:8]
    correo_nuevo, nombre_nuevo = f"auditado-{sufijo}@prueba.kuntur", f"Wilfredo Ccahuana {sufijo}"
    creado = esperar_estado(admin.post("/admin/personal", json={
        "correo": correo_nuevo, "nombre": nombre_nuevo, "rol": "cajero", "sede_id": base.sede_id("LOL"),
        "contrasena_inicial": "Inicial-Segura-2026!"}), 201)
    h.personal_id = str(creado.get("id") or creado.get("cuenta", {}).get("id"))
    esperar_estado(admin.patch(f"/admin/personal/{h.personal_id}", json={"sede_id": base.sede_id("CUS")}), 200)
    esperar_estado(admin.post(f"/admin/personal/{h.personal_id}/restablecimiento-mfa"), 204)
    h.personales += [correo_nuevo, nombre_nuevo]

    # funcion.creada (RF-OPE-01) y funcion.cancelada (RF-OPE-02).
    fn = base.funcion()
    h.funcion_id = str(fn["funcion_id"])
    otra = base.funcion()
    cancelar_ok(ope, str(otra["funcion_id"]))
    h.cancelada_id = str(otra["funcion_id"])

    # asiento.bloqueado / desbloqueado (RF-OPE-03).
    bloquear_ok(ope, h.funcion_id, ids(fn, ["J-8"]))
    esperar_estado(desbloquear(ope, h.funcion_id, ids(fn, ["J-8"])), 200)

    # cortesia.emitida (RF-GER-09).
    sup = base.personal("supervisor.lol@prueba.kuntur")
    h.cortesia_id = str(emitir_ok(sup, "Invitados de la prensa local", [(h.funcion_id, ids(fn, ["J-9"]))])["id"])

    # reembolso.creado (RN-27): un cliente cancela su compra.
    (cli,) = con_pase(base, h.funcion_id, prefijo="aud")
    c = completada(base, cli, h.funcion_id, ["A-1"])
    cancelada = esperar_estado(cli.post(f"/compras/{c['id']}/cancelacion"), 200)
    cancelada = cancelada.get("compra", cancelada)
    h.reembolso_id = str(cancelada["reembolsos"][0]["id"])
    completar_reembolsos(base, cli, c["id"])
    h.personales.append(str(cli.datos["correo"]))

    # caja.turno_abierto / caja.turno_cerrado (RF-TAQ-04).
    caja = Caja(base, "LOL")
    caja.cerrar_si_hay()
    turno = caja.abrir_ok("100.00")
    h.turno_id = str(turno["id"])
    esperar_estado(caja.cerrar("100.00"), 200)
    caja.cerrar_sesion()
    return h


def _uno(u: Any, accion: str, entidad_id: str) -> dict[str, Any]:
    regs = au.de_entidad(u, accion, entidad_id)
    assert regs, f"sin registro {accion} de {entidad_id}"
    return regs[0]


# --- CA-RF-FIN-04-1 ----------------------------------------------------------------------------
def test_CA_RF_FIN_04_1_contiene_precios_cortesias_y_reembolsos_con_actor_y_fecha(base: Apoyo, hechos: SimpleNamespace) -> None:
    fin = base.personal(FINANZAS)
    ger_id = str(base.personal(GERENTE).datos["cuenta_id"])
    precio = [r for a in ("precio.version_publicada", "precio.version_aprobada")
              for r in au.de_entidad(fin, a, hechos.version_id)]
    assert precio, "sin registro del cambio de precio"
    assert any(str(r.get("actor_id")) == ger_id for r in precio), precio
    cortesia = _uno(fin, "cortesia.emitida", hechos.cortesia_id)
    reembolso = _uno(fin, "reembolso.creado", hechos.reembolso_id)
    for r in (*precio, cortesia, reembolso):
        faltan = [c for c in au.CAMPOS if c not in r]
        assert not faltan, f"al registro le faltan {faltan}: {r}"
        assert r["ocurrido_en"] and r["actor_rol"], r
    sup_id = str(base.personal("supervisor.lol@prueba.kuntur").datos["cuenta_id"])
    assert str(cortesia["actor_id"]) == sup_id and cortesia["actor_rol"] == "supervisor_sede", cortesia


@pytest.mark.parametrize("accion,campo", [
    ("parametro.modificado", None),
    ("personal.creado", "personal_id"), ("personal.modificado", "personal_id"),
    ("personal.mfa_restablecido", "personal_id"),
    ("funcion.cancelada", "cancelada_id"),
    ("asiento.bloqueado", "funcion_id"), ("asiento.desbloqueado", "funcion_id"),
    ("caja.turno_abierto", "turno_id"), ("caja.turno_cerrado", "turno_id"),
])
def test_E02_15_las_acciones_de_las_fases_anteriores_quedan_sin_datos_personales(
    base: Apoyo, hechos: SimpleNamespace, accion: str, campo: str | None
) -> None:
    fin = base.personal(FINANZAS)
    if campo is None:
        regs = [r for r in au.registros(fin, accion=accion) if hechos.parametro in str(r)]
        assert len(regs) >= 2, f"{accion}: se cambio y se devolvio {hechos.parametro}: {regs}"
    else:
        regs = au.de_entidad(fin, accion, getattr(hechos, campo))
        assert regs, f"sin registro {accion} de {getattr(hechos, campo)}"
    for r in regs:
        au.sin_datos_personales(r, hechos.personales)


def test_E02_15_funcion_creada_por_la_ruta_de_operaciones(base: Apoyo) -> None:
    """`funcion.creada` (E02 §15) con `POST /admin/funciones` (la funcion de V03 §2 es de apoyo)."""
    ope = operaciones(base)
    inicio = dia_lima_a_las(ahora_prueba(base), 40, 21, 0)
    cuerpo = {"pelicula_id": base.pelicula_id("quipu"), "sala_id": base.sala_id("LOL", 7), "inicia_en": inicio.isoformat(),
              "formato": "2D", "idioma": "doblada"}
    creada = esperar_estado(ope.post("/admin/funciones", json=cuerpo), 201)
    fid = str(creada.get("id") or creada.get("funcion_id"))
    reg = _uno(base.personal(FINANZAS), "funcion.creada", fid)
    assert str(reg["actor_id"]) == str(ope.datos["cuenta_id"]), reg


def test_CA_RF_FIN_04_1_filtra_por_accion_entidad_actor_y_fecha(base: Apoyo, hechos: SimpleNamespace) -> None:
    fin = base.personal(FINANZAS)
    solo = au.registros(fin, accion="cortesia.emitida")
    assert solo and {r["accion"] for r in solo} == {"cortesia.emitida"}, {r["accion"] for r in solo}
    entidad = _uno(fin, "reembolso.creado", hechos.reembolso_id)["entidad"]
    por_entidad = au.registros(fin, entidad=entidad)
    assert por_entidad and {r["entidad"] for r in por_entidad} == {entidad}
    sup_id = str(base.personal("supervisor.lol@prueba.kuntur").datos["cuenta_id"])
    por_actor = au.registros(fin, actor_id=sup_id)
    assert por_actor and {str(r["actor_id"]) for r in por_actor} == {sup_id}
    hoy = ahora_prueba(base).astimezone(LIMA).date()
    assert au.registros(fin, desde=(hoy + timedelta(days=1)).isoformat()) == [], "desde manana no hay registros"
    assert au.registros(fin, hasta=(hoy - timedelta(days=1)).isoformat()) == [], "hasta ayer no hay registros"
    assert au.registros(fin, accion="cortesia.emitida", desde=hoy.isoformat(), hasta=hoy.isoformat())


def test_E07_1_la_auditoria_se_pagina_sin_repetir_ni_perder_registros(base: Apoyo, hechos: SimpleNamespace) -> None:
    fin = base.personal(FINANZAS)
    todos = au.registros(fin)
    assert len(todos) >= 5, len(todos)
    primera = esperar_estado(fin.get("/admin/auditoria", params={"limite": 2}), 200)
    assert len(primera["items"]) == 2 and primera.get("cursor_siguiente"), primera
    paginado = au.registros(fin, limite=2)
    seqs = [r["seq"] for r in paginado]
    assert len(seqs) == len(set(seqs)) == len(todos), (len(seqs), len(set(seqs)), len(todos))
    assert set(seqs) == {r["seq"] for r in todos}


@pytest.mark.parametrize("correo", SIN_PERMISO)
def test_CA_RF_FIN_04_1_sin_auditoria_ver_da_SIN_PERMISO(base: Apoyo, correo: str) -> None:
    u = base.personal(correo)
    esperar_error(u.get("/admin/auditoria"), "SIN_PERMISO")
    esperar_error(u.get("/admin/auditoria/verificacion"), "SIN_PERMISO")


def test_E10_4_auditoria_ver_gerencia_finanzas_y_admin_ti_si_un_cliente_no(base: Apoyo) -> None:
    for correo in CON_PERMISO:
        esperar_estado(base.personal(correo).get("/admin/auditoria", params={"limite": 1}), 200)
    esperar_error(base.cliente_nuevo("aud-cli").get("/admin/auditoria"), "SIN_PERMISO")


# --- CA-RF-ADM-03-1 (INV-17) ------------------------------------------------------------------
def test_CA_RF_ADM_03_1_tras_varias_acciones_la_cadena_esta_integra(base: Apoyo, hechos: SimpleNamespace) -> None:
    fin = base.personal(FINANZAS)
    v = au.integra(fin)
    todos = au.registros(fin)
    assert v.get("registros") == len(todos), (v, len(todos))
    seqs = sorted(r["seq"] for r in todos)
    assert seqs == list(range(seqs[0], seqs[0] + len(seqs))), "seq consecutivos, sin huecos (E06 §10)"
    ultimo = max(todos, key=lambda r: r["seq"])
    assert str(v.get("ultimo_hash")).lower() == str(ultimo["hash"]).lower(), (v, ultimo)
    for correo in (GERENTE, au.ADMIN):
        assert au.verificacion(base.personal(correo)).get("integra") is True


# --- CA-RF-ADM-03-2 / CB-68 ---------------------------------------------------------------------
def test_CA_RF_ADM_03_2_el_usuario_de_la_aplicacion_no_puede_alterar_la_auditoria() -> None:
    """E06 §1 regla 6 y §10: `kuntur_app` solo tiene SELECT e INSERT en `auditoria` y
    `auditoria_ancla`, y el disparador `auditoria_inmutable` impide UPDATE, DELETE y TRUNCATE.
    Se lee del catalogo con SQL de solo lectura (no se intenta alterar nada)."""
    (fila,) = filas(
        "SELECT has_table_privilege('kuntur_app','auditoria','UPDATE'), has_table_privilege('kuntur_app','auditoria','DELETE'),"
        " has_table_privilege('kuntur_app','auditoria','TRUNCATE'), has_table_privilege('kuntur_app','auditoria','INSERT'),"
        " has_table_privilege('kuntur_app','auditoria_ancla','UPDATE'), has_table_privilege('kuntur_app','auditoria_ancla','DELETE')"
    )
    assert fila == ["f", "f", "f", "t", "f", "f"], f"privilegios de kuntur_app (UPDATE, DELETE, TRUNCATE, INSERT, ancla U, ancla D): {fila}"
    disparadores = filas(
        "SELECT t.tgenabled, t.tgtype FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid"
        " WHERE c.relname = 'auditoria' AND t.tgname = 'auditoria_inmutable'"
    )
    assert disparadores and disparadores[0][0] in ("O", "A"), f"disparador auditoria_inmutable activo: {disparadores}"


def test_CA_RF_ADM_03_2_un_registro_alterado_o_borrado_da_integra_false() -> None:
    pytest.skip(
        "CB-68: alterar `datos` o borrar un registro exige un administrador de la base. La verificadora "
        "solo tiene SQL de lectura (V03 §1) y V03 §2 no ofrece una ruta de apoyo para hacerlo (duda 92)."
    )


# --- Al final: ancla diaria (mueve el reloj) ------------------------------------------------------
def test_E09_12_ancla_auditoria_envia_por_correo_el_hash_de_cierre_del_dia(base: Apoyo, hechos: SimpleNamespace) -> None:
    """E09 §12 y CB-68: el ancla fuera de la base permite detectar que alguien borro el final de
    la cadena. Se comprueba que el correo a `admin_ti` trae el hash del ultimo registro del dia."""
    fin = base.personal(FINANZAS)
    ahora = ahora_prueba(base)
    dia = ahora.astimezone(LIMA).date()
    del_dia = [r for r in au.registros(fin) if au_lima(r["ocurrido_en"]) == dia]
    assert del_dia
    cierre = max(del_dia, key=lambda r: r["seq"])
    antes = len(au.correos_ancla())

    objetivo = dia_lima_a_las(ahora, 1, 0, 6)
    base.avanzar(int((objetivo - ahora).total_seconds()) + 1)
    base.trabajo("ancla_auditoria")
    mensajes = au.esperar_correo_ancla(antes)
    hashes = set().union(*(au.hashes_en(m) for m in mensajes))
    assert str(cierre["hash"]).lower() in hashes, f"el ancla no trae el hash del seq {cierre['seq']}: {hashes}"

    # Correrlo otra vez el mismo dia no envia otro ancla (E06 §10: una por fecha).
    base.trabajo("ancla_auditoria")
    base.trabajo("enviar_correos")  # los dos trabajos forzados terminan antes de responder (V03 §2)
    assert len([m for m in au.correos_ancla()[: len(au.correos_ancla()) - antes] if au.hashes_en(m)]) == len(mensajes)
    au.integra(base.personal(FINANZAS))


def au_lima(texto: str) -> Any:
    from datetime import datetime

    return datetime.fromisoformat(texto).astimezone(LIMA).date()
