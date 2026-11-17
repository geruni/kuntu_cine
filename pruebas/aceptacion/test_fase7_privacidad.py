"""Fase 7, T-048: privacidad del titular (CA-RF-CLI-20-2 a 4, CB-69, CA-RNF-LEG-01-1,
CA-RNF-LEG-04-1 parte API) y registros sin datos personales (RNF-SEG-08, V03 §4).

- `POST /autenticacion/codigos` admite 3 por correo cada 10 min con tiempo real (E09 §13;
  duda 277): ningun correo de este archivo pide mas de 3.
- Reloj: solo la prueba del reembolso pendiente lo adelanta 2 min (espera creciente de
  `procesar_reembolsos`, E09 §5.8). El codigo de borrado debe ser de los ultimos 10 min de
  negocio (E10 §2.3): se pide justo antes de usarlo.
- La ultima prueba revisa los registros de `api-1`, `api-2`, `worker`, `proxy` y `db` desde que
  empezo el archivo, con los datos personales, cookies, codigos y tokens usados aqui.
"""

from __future__ import annotations

import json
import random
import re
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from kc import auditoria as au
from kc import privacidad as pv
from kc import reclamos as rc
from kc.apoyo import Apoyo
from kc.asientos import ambito, con_pase
from kc.compras import completada, completar_reembolsos, forzar, nueva, obtener, pagar
from kc.flujos import ingresar_personal_sin_mfa, pedir_codigo, registrar_cliente, version_documento
from kc.http import Usuario, esperar_error, esperar_estado, hasta, items
from kc.simulador import Simulador
from kc.sql import filas, literal

pytestmark = pytest.mark.fase7

FINANZAS = "finanzas@prueba.kuntur"
RASTROS: dict[str, str] = {}  # nombre → valor que no debe aparecer en ningun registro


def _rastrear(nombre: str, valor: Any) -> None:
    if valor:
        RASTROS[f"{nombre} #{len(RASTROS)}"] = str(valor)


def _rastrear_usuario(u: Usuario) -> None:
    for k in ("kc_sesion", "kc_csrf"):
        _rastrear(f"cookie {k}", u.cookies.get(k))
    _rastrear("correo", u.datos.get("correo"))


@pytest.fixture(scope="module")
def inicio(base: Apoyo) -> str:
    """Hora real (UTC) del comienzo del archivo, para `docker compose logs --since`."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _funcion(apoyo: Apoyo) -> dict[str, Any]:
    return apoyo.funcion()


def _comprar(apoyo: Apoyo, u: Usuario, fn: dict[str, Any], etiquetas: list[str]) -> dict[str, Any]:
    apoyo.pases(ambito(str(fn["funcion_id"])), [str(u.datos["cuenta_id"])])
    c = completada(apoyo, u, str(fn["funcion_id"]), etiquetas)
    for e in c["entradas"]:
        _rastrear("token_qr", e.get("token_qr"))
    return c


# --- CA-RF-CLI-20-2 -----------------------------------------------------------------------------
def test_CA_RF_CLI_20_2_descarga_sus_datos_completos_y_nada_de_otros(base: Apoyo, inicio: str) -> None:
    lol = base.sede_id("LOL")
    fn = _funcion(base)
    titulares = []
    for etiqueta in ("A-1", "A-15"):
        nombre = f"Zoraida Quispehuaman {uuid.uuid4().hex[:6]}"
        u = pv.cliente_registrado(base, "datos", marketing=True, nombre=nombre)
        telefono = f"9{random.randint(10000000, 99999999)}"
        esperar_estado(u.patch("/yo", json={"telefono": telefono}), 200)
        c = _comprar(base, u, fn, [etiqueta])
        persona = {**rc.datos_reconocibles(), "correo": u.datos["correo"], "nombre": nombre}
        r = rc.presentar_ok(u, rc.cuerpo(lol, persona))
        titulares.append(SimpleNamespace(u=u, nombre=nombre, telefono=telefono, compra=c, reclamo=r, persona=persona))
        _rastrear_usuario(u)
        for k in ("nombre", "doc_numero", "telefono", "domicilio"):
            _rastrear(k, persona[k])
        _rastrear("telefono", telefono)
        _rastrear("codigo_seguimiento", r["codigo_seguimiento"])
    a, b = titulares

    r = pv.mis_datos(a.u)
    cuerpo = esperar_estado(r, 200)
    assert "attachment" in r.headers.get("content-disposition", "").lower(), r.headers
    for parte in ("cuenta", "consentimientos", "compras", "entradas", "reclamos", "sesiones"):
        assert parte in cuerpo, f"GET /yo/datos no trae {parte} (E07 §3): {list(cuerpo)}"
    texto = json.dumps(cuerpo, ensure_ascii=False)
    assert a.u.datos["correo"] in texto and a.nombre in texto, "faltan el correo o el nombre del titular"
    assert a.compra["codigo"] in texto and a.compra["entradas"][0]["id"] in texto
    assert a.reclamo["numero"] in texto
    terminos = version_documento(Usuario(), "terminos")
    consent = json.dumps(cuerpo["consentimientos"])
    assert terminos in consent and re.search(r"\d{4}-\d{2}-\d{2}T", consent), (
        f"consentimientos con version y fecha (CA-RNF-LEG-01-1): {cuerpo['consentimientos']}")
    assert items(cuerpo["sesiones"]) if isinstance(cuerpo["sesiones"], dict) else cuerpo["sesiones"]
    # Nada de otro cliente.
    for ajeno in (b.u.datos["correo"], b.nombre, b.compra["codigo"], b.reclamo["numero"], b.telefono):
        assert ajeno not in texto, f"GET /yo/datos trae datos de otro cliente: {ajeno}"
    # Ni secretos: el token de sesion se guarda solo como hash (E10 §2.3).
    assert a.u.cookies["kc_sesion"] not in texto


# --- CA-RF-CLI-20-4 / CB-69 ----------------------------------------------------------------------
def test_CA_RF_CLI_20_4_con_una_entrada_vigente_futura_no_se_borra(base: Apoyo, inicio: str) -> None:
    fn = _funcion(base)
    (u,) = con_pase(base, str(fn["funcion_id"]), prefijo="borra-no")
    c = _comprar(base, u, fn, ["B-1"])
    _rastrear_usuario(u)
    codigo = pedir_codigo(base, u, u.datos["correo"])
    _rastrear("codigo de acceso", codigo)
    esperar_error(pv.borrar(u, codigo), "CUENTA_CON_ENTRADAS_VIGENTES")
    assert pv.sesion_viva(u), "la cuenta no se borro: la sesion sigue"
    fila = pv.cuenta_sql(str(u.datos["cuenta_id"]))
    assert fila and fila["correo"] == u.datos["correo"] and fila["estado"] != "eliminada", fila
    assert obtener(u, c["id"])["entradas"][0]["estado"] == "vigente"


def test_E10_2_3_borrar_exige_el_codigo_correcto(base: Apoyo, inicio: str) -> None:
    u = base.cliente_nuevo("borra-codigo")
    _rastrear_usuario(u)
    esperar_error(pv.borrar(u, "000000"), "CODIGO_INVALIDO")
    esperar_error(u.delete("/yo", json={}), "VALIDACION")
    assert pv.sesion_viva(u)


# --- CA-RF-CLI-20-3 (+ CB-69 con un reembolso sin completar) ----------------------------------------
@pytest.fixture(scope="module")
def borrada(base: Apoyo, inicio: str) -> SimpleNamespace:
    """Un cliente con una compra con DNI (boleta), que cancela: mientras su reembolso no se
    completa no puede borrar la cuenta (E10 §7.2); despues, si."""
    sim = Simulador()
    dni = f"4{random.randint(1000000, 9999999)}"
    fn = _funcion(base)
    u, c, _ = nueva(base, ("C-1",), comprobante={"tipo": "boleta", "dni": dni}, fn=fn, prefijo="borra-si")
    _rastrear("dni", dni)
    esperar_estado(pagar(u, c["id"])[0], 200)
    otra = base.sesiones(correos=[u.datos["correo"]])[0]  # otra sesion de la misma cuenta
    for x in (u, otra):
        _rastrear_usuario(x)
    fin = base.personal(FINANZAS)
    comprobantes = hasta(lambda: [x for x in items(esperar_estado(fin.get(f"/compras/{c['id']}/comprobantes"), 200))
                                  if x.get("estado") == "emitido"], 30, cada_s=1, mensaje="boleta emitida (V03 §6)")
    try:
        sim.falla("caida")  # el reembolso de la cancelacion no se completa
        esperar_estado(u.post(f"/compras/{c['id']}/cancelacion"), 200)
        forzar(base, "procesar_reembolsos")
        codigo = pedir_codigo(base, u, u.datos["correo"])
        _rastrear("codigo de acceso", codigo)
        bloqueado = pv.borrar(u, codigo)
    finally:
        sim.sin_fallas()
        sim.cerrar()
    base.avanzar(120)  # proximo_intento_en del reembolso (E09 §5.8)
    completar_reembolsos(base, u, c["id"], 90)
    codigo = pedir_codigo(base, u, u.datos["correo"])
    _rastrear("codigo de acceso", codigo)
    r = pv.borrar(u, codigo)
    return SimpleNamespace(u=u, otra=otra, compra=c, dni=dni, comprobantes=comprobantes, bloqueado=bloqueado, r=r,
                           fin=fin, cuenta_id=str(u.datos["cuenta_id"]), correo=str(u.datos["correo"]))


def test_CB_69_un_reembolso_sin_completar_impide_borrar(borrada: SimpleNamespace) -> None:
    esperar_error(borrada.bloqueado, "CUENTA_CON_ENTRADAS_VIGENTES")


def test_CA_RF_CLI_20_3_borrar_cierra_sus_sesiones_y_anonimiza_la_cuenta(borrada: SimpleNamespace) -> None:
    assert borrada.r.status_code == 204, f"{borrada.r.status_code} {borrada.r.text[:300]}"
    for x in (borrada.u, borrada.otra):
        esperar_error(x.get("/yo"), "NO_AUTENTICADO")
        esperar_error(x.get("/yo/datos"), "NO_AUTENTICADO")
    fila = pv.cuenta_sql(borrada.cuenta_id)
    assert fila == {"correo": None, "nombre": None, "sin_dni": True, "sin_telefono": True, "estado": "eliminada",
                    "eliminada_en": True}, fila
    (compra,) = filas(f"SELECT (receptor_doc_cifrado IS NULL)::text, (correo_entrega IS NULL)::text FROM compra"
                      f" WHERE id = {literal(borrada.compra['id'])}")
    assert compra == ["true", "true"], f"la compra conserva datos personales: {compra}"


def test_CA_RF_CLI_20_3_sus_comprobantes_siguen_existiendo(borrada: SimpleNamespace) -> None:
    """RN-45: los comprobantes se conservan por obligacion tributaria."""
    assert borrada.r.status_code == 204
    despues = items(esperar_estado(borrada.fin.get(f"/compras/{borrada.compra['id']}/comprobantes"), 200))
    assert {x["id"] for x in borrada.comprobantes} <= {x["id"] for x in despues}, despues
    for x in borrada.comprobantes:
        esperar_estado(borrada.fin.get(f"/comprobantes/{x['id']}"), 200)


def test_CA_RF_CLI_20_3_queda_en_auditoria_sin_datos_personales(borrada: SimpleNamespace) -> None:
    assert borrada.r.status_code == 204
    reg = au.esperar_registro(borrada.fin, "cuenta.eliminada", borrada.cuenta_id)
    au.sin_datos_personales(reg, [borrada.correo, borrada.dni])


def test_CA_RF_CLI_20_3_puede_registrarse_otra_vez_con_el_mismo_correo(base: Apoyo, borrada: SimpleNamespace) -> None:
    assert borrada.r.status_code == 204
    nueva_u = registrar_cliente(base, borrada.correo)
    _rastrear_usuario(nueva_u)
    nueva_id = str(nueva_u.datos["cuenta"]["id"])
    assert nueva_id != borrada.cuenta_id, "debe ser una cuenta nueva"
    assert esperar_estado(nueva_u.get("/yo/compras"), 200)["items"] == [], "la cuenta nueva no hereda compras"
    assert pv.cuenta_sql(borrada.cuenta_id)["estado"] == "eliminada"  # type: ignore[index]


# --- CA-RNF-LEG-04-1 (parte API) ----------------------------------------------------------------
def test_CA_RNF_LEG_04_1_la_politica_de_cancelacion_publicada_dice_RN_27_a_30(publico: Usuario) -> None:
    doc = esperar_estado(publico.get("/documentos-legales/politica_cancelacion"), 200)
    assert doc.get("tipo") == "politica_cancelacion" and doc.get("version") and doc.get("vigente_desde"), doc
    texto = doc["contenido_md"].lower()
    reglas = {
        "RN-27 (hasta 2 horas antes)": r"2\s*(horas|h)\b|120\s*min",
        "RN-27 (reembolso del 100 %)": r"100\s*%|totalidad|integr|complet",
        "RN-28 (pasado el plazo, revender)": r"revend|reventa",
        "RN-29 (48 h para elegir reembolso o cambio)": r"48\s*(horas|h)\b",
        "RN-29 (cambio a otra funcion)": r"cambi",
        "RN-30 (el reembolso anula las entradas)": r"anula",
    }
    faltan = [k for k, patron in reglas.items() if not re.search(patron, texto)]
    assert not faltan, f"la politica de cancelacion no recoge {faltan}"


# --- Al final: RNF-SEG-08 ------------------------------------------------------------------------
def test_RNF_SEG_08_ningun_dato_personal_ni_secreto_en_los_registros(base: Apoyo, inicio: str) -> None:
    """V03 §4: con un correo, nombre, DNI y telefono reconocibles, `docker compose logs` no debe
    contener ninguno, ni cookies, codigos o tokens. Se revisa todo lo de este archivo."""
    personal, _ = ingresar_personal_sin_mfa(FINANZAS)  # una contrasena real por la API
    _rastrear("contrasena del personal", "Kuntur-Prueba-2026!")
    _rastrear_usuario(personal)
    assert len(RASTROS) >= 10, RASTROS
    hallados = pv.apariciones(pv.registros_desde(inicio), RASTROS)
    assert not hallados, "datos personales o secretos en los registros:\n" + "\n".join(hallados[:20])
