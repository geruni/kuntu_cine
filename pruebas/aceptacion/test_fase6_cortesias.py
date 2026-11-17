"""Fase 6, T-042: bloqueos y cortesias (E07 §12, §13, §14; E09 §16; E10 §5; RN-20).

Criterios: CA-RF-OPE-03-1; CA-RF-GER-09-1 a 4; CA-RNF-LEG-02-2; CB-63, CB-64; INV-14 e
INV-15. El estado `bloqueado` por SSE (CA-RF-CLI-03-1) esta en `test_fase2_apartados.py`
y la regularizacion de una cortesia (RN-17), en `test_fase4_taquilla.py`.

Cupo (E09 §16): `piso(150 × 5 / 100)` = 7 por funcion de sala regular. Las pruebas de
cupo usan funciones propias y vacias (`POST /api/prueba/funciones`). No mueven el reloj;
la primera usa `fn_ingreso`, cuya ventana de ingreso cierra 40 min despues del reinicio.
"""

from __future__ import annotations

import pytest

from kc import cortesias as co
from kc import reventa
from kc.apoyo import Apoyo
from kc.asientos import apartar, con_pase, ids, mapa, por_etiqueta
from kc.compras import a_la_vez, completada
from kc.correo import detalle, mensajes_a
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado, hasta, items
from kc.ingreso import Lector
from kc.qr import carga
from kc.simulador import Simulador

pytestmark = pytest.mark.fase6

MOTIVO = "Invitacion a la prensa local"


def _sup(apoyo: Apoyo, sede: str = "LOL") -> Usuario:
    return apoyo.personal(co.SUPERVISOR[sede])


_miradores: dict[str, Usuario] = {}


def _mirador(apoyo: Apoyo, fid: str) -> Usuario:
    """El mapa es del cliente con pase (E07 §4.2): el personal de gestion no lo ve. Un
    cliente con pase por funcion hace de "mirador"."""
    if fid not in _miradores:
        (_miradores[fid],) = con_pase(apoyo, fid, prefijo="mira")
    return _miradores[fid]


def _ids(apoyo: Apoyo, fid: str, etiquetas: list[str]) -> list[str]:
    return ids(mapa(_mirador(apoyo, fid), fid), etiquetas)


def _estados(apoyo: Apoyo, fid: str, etiquetas: list[str]) -> dict[str, str]:
    p = por_etiqueta(mapa(_mirador(apoyo, fid), fid))
    return {e: p[e]["estado"] for e in etiquetas}


def _siete(fila: str) -> list[str]:
    """7 asientos de una fila que no aislan a ninguno (E09 §3.1 no aplica a cortesias,
    pero asi el resto de la sala sigue vendible): el segmento central entero."""
    return [f"{fila}-{n}" for n in range(5, 12)]


# --- CA-RF-GER-09-1 (primero: fn_ingreso) ----------------------------------------------------
def test_CA_RF_GER_09_1_una_cortesia_es_valida_en_la_puerta(base: Apoyo) -> None:
    fid = base.funcion_id("fn_ingreso")
    sup = _sup(base)
    c = co.emitir_ok(sup, MOTIVO, [(fid, _ids(base, fid, ["J-7"]))])
    (e,) = c["entradas"]
    lector = Lector(base)
    lector.registrar_ok()
    res = lector.validar_ok(e["token_qr"], [fid])
    assert res["resultado"] == "aceptada", res


def test_CA_RF_GER_09_1_dos_cortesias_con_correo(base: Apoyo, sim: Simulador) -> None:
    fid = base.funcion_id("fn_normal")
    sup = _sup(base)
    destinatario = f"invitado-{fid[:8]}@prueba.kuntur"
    gratuitos_antes = len(co.documentos_gratuitos(sim))
    asientos = _ids(base, fid, ["J-5", "J-6"])
    r = co.pedir(sup, MOTIVO, [(fid, asientos)], destinatario)
    c = co._cortesia(esperar_estado(r, 201))
    assert c["estado"] == "emitida" and len(c["entradas"]) == 2, c
    for e in c["entradas"]:
        assert e["es_cortesia"] is True and e["precio"] == "0.00" and e["estado"] == "vigente", e
        q = carga(e["token_qr"])[0]
        assert q.get("t") == "CO" and q.get("f") == fid, q  # E09 §9.1: `CO` = cortesia
    assert _estados(base, fid, ["J-5", "J-6"]) == {"J-5": "vendido", "J-6": "vendido"}

    # Correo `cortesia_emitida` en ≤ 30 s con las 2 entradas (E09 §16; V03 §6).
    (m,) = hasta(lambda: mensajes_a(destinatario), 30, cada_s=1, mensaje="correo cortesia_emitida")
    d = detalle(m["ID"])
    texto = f"{d.get('Text', '')} {d.get('HTML', '')}"
    imagenes = len(d.get("Inline") or []) + len(d.get("Attachments") or [])
    assert imagenes >= 2 or ("J-5" in texto and "J-6" in texto), f"el correo no trae las 2 entradas: {m.get('Subject')}"

    # CA-RNF-LEG-02-2: comprobante gratuito (AV-04).
    doc = co.esperar_documento_gratuito(base, sim, gratuitos_antes)
    assert doc.get("es_gratuita") is True and doc.get("total_centimos") == 0, doc


def test_CA_RF_GER_09_1_la_cortesia_queda_en_auditoria(base: Apoyo) -> None:
    """Espera T-046 (`GET /admin/auditoria`)."""
    fid = str(base.funcion()["funcion_id"])
    sup = _sup(base)
    c = co.emitir_ok(sup, MOTIVO, [(fid, _ids(base, fid, ["A-1"]))])
    ger = base.personal(co.GERENTE1)  # auditoria.ver (E10 §4)
    cuerpo = esperar_estado(ger.get("/admin/auditoria", params={"accion": "cortesia.emitida"}), 200)
    assert any(str(x.get("entidad_id")) == str(c["id"]) for x in items(cuerpo)), "sin registro cortesia.emitida"


# --- CA-RF-GER-09-2 / CB-64 ----------------------------------------------------------------------
def test_CA_RF_GER_09_2_sin_motivo_o_corto_da_VALIDACION(base: Apoyo) -> None:
    fid = str(base.funcion()["funcion_id"])
    sup = _sup(base)
    asiento = _ids(base, fid, ["A-1"])
    sin_motivo = sup.post("/admin/cortesias", json={"items": [{"funcion_id": fid, "asiento_ids": asiento}]})
    esperar_error(sin_motivo, "VALIDACION")
    # E07 §14 "motivo < 10 caracteres"; E06 §9 `length(trim(motivo)) >= 10` (duda 266).
    esperar_error(co.pedir(sup, "Prensa 12", [(fid, asiento)]), "VALIDACION")  # 9 caracteres
    co.emitir_ok(sup, "Prensa 123", [(fid, asiento)])  # control: 10 caracteres, el borde


def test_CA_RF_GER_09_2_la_octava_cortesia_supera_el_cupo_sumando_operaciones(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    sup = _sup(base)
    assert co.cupo(150) == 7
    co.emitir_ok(sup, MOTIVO, [(fid, ids(fn, ["A-1", "A-2", "A-3"]))])
    co.emitir_ok(sup, MOTIVO, [(fid, ids(fn, ["B-1", "B-2", "B-3", "B-4"]))])
    r = co.pedir(sup, MOTIVO, [(fid, ids(fn, ["C-1"]))])
    esperar_error(r, "CUPO_CORTESIA_EXCEDIDO")
    assert _estados(base, fid, ["C-1"]) == {"C-1": "libre"}


def test_CA_RF_GER_09_2_un_cajero_o_un_supervisor_de_otra_sede_dan_SIN_PERMISO(base: Apoyo) -> None:
    fid_lol = str(base.funcion()["funcion_id"])
    fid_cus = base.funcion_id("fn_cusco")
    asiento_lol = _ids(base, fid_lol, ["A-1"])
    asiento_cus = _ids(base, fid_cus, ["A-1"])
    esperar_error(co.pedir(base.personal("cajero.lol@prueba.kuntur"), MOTIVO, [(fid_lol, asiento_lol)]), "SIN_PERMISO")
    esperar_error(co.pedir(_sup(base), MOTIVO, [(fid_cus, asiento_cus)]), "SIN_PERMISO")
    # Varias funciones: basta una de otra sede (E09 §16).
    esperar_error(co.pedir(_sup(base), MOTIVO, [(fid_lol, asiento_lol), (fid_cus, asiento_cus)]), "SIN_PERMISO")
    esperar_error(co.pedir(base.cliente_nuevo("no-cortesia"), MOTIVO, [(fid_lol, asiento_lol)]), "SIN_PERMISO")
    esperar_error(_sup(base).get("/admin/cortesias", params={"funcion_id": fid_cus}), "SIN_PERMISO")
    assert _estados(base, fid_lol, ["A-1"]) == {"A-1": "libre"}


def test_E07_14_cortesia_sobre_un_asiento_vendido_da_ASIENTO_NO_DISPONIBLE(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="ocupa")
    completada(base, u, fid, ["A-1"])
    esperar_error(co.pedir(_sup(base), MOTIVO, [(fid, ids(fn, ["A-1", "A-2"]))]), "ASIENTO_NO_DISPONIBLE")
    assert _estados(base, fid, ["A-2"]) == {"A-2": "libre"}  # todo o nada


# --- CA-RF-GER-09-3 / CB-63 / CB-64 / E10 §5 --------------------------------------------------------------
def test_CA_RF_GER_09_3_21_cortesias_en_3_funciones_piden_aprobacion_de_otro_gerente(base: Apoyo) -> None:
    fns = [base.funcion() for _ in range(3)]
    fids = [str(f["funcion_id"]) for f in fns]
    g1, g2 = base.personal(co.GERENTE1), base.personal(co.GERENTE2)
    pedido = [(fid, ids(fn, _siete("E"))) for fid, fn in zip(fids, fns, strict=True)]
    sol = co.solicitar_masiva(g1, MOTIVO, pedido)
    for fid in fids:
        assert set(_estados(base, fid, _siete("E")).values()) == {"bloqueado"}, fid  # S-25

    # CB-64: las pendientes cuentan para el cupo.
    esperar_error(co.pedir(g1, MOTIVO, [(fids[0], ids(fns[0], ["A-1"]))]), "CUPO_CORTESIA_EXCEDIDO")

    # E10 §5: nadie aprueba ni rechaza su propia solicitud.
    esperar_error(co.aprobar(g1, sol["solicitud_aprobacion_id"]), "AUTOAPROBACION_PROHIBIDA")
    esperar_error(co.rechazar(g1, sol["solicitud_aprobacion_id"]), "AUTOAPROBACION_PROHIBIDA")
    pendientes = items(esperar_estado(co.aprobaciones(g2, "pendiente"), 200))
    propia = next((p for p in pendientes if str(p["id"]) == str(sol["solicitud_aprobacion_id"])), None)
    assert propia is not None and propia["tipo"] == "cortesia_masiva", pendientes

    esperar_estado(co.aprobar(g2, sol["solicitud_aprobacion_id"], "Aprobado para el estreno"), 200)
    for fid in fids:
        assert set(_estados(base, fid, _siete("E")).values()) == {"vendido"}, fid
    emitida = co.buscar(g2, fids[0], sol["cortesia_id"])
    assert emitida is not None and emitida["estado"] == "emitida", emitida
    entradas = emitida.get("entradas") or []
    assert len(entradas) in (7, 21) and all(e["es_cortesia"] and e["token_qr"] for e in entradas), emitida
    esperar_error(co.aprobar(g2, sol["solicitud_aprobacion_id"]), "ESTADO_INVALIDO")  # ya resuelta


def test_CA_RF_GER_09_3_al_rechazar_los_asientos_vuelven_a_libre_y_dos_a_la_vez_resuelve_uno(base: Apoyo) -> None:
    fns = [base.funcion() for _ in range(3)]
    fids = [str(f["funcion_id"]) for f in fns]
    sup = _sup(base)
    g1, g2 = base.personal(co.GERENTE1), base.personal(co.GERENTE2)
    sol = co.solicitar_masiva(sup, MOTIVO, [(fid, ids(fn, _siete("F"))) for fid, fn in zip(fids, fns, strict=True)])
    rs = a_la_vez([lambda: co.rechazar(g1, sol["solicitud_aprobacion_id"]),
                   lambda: co.rechazar(g2, sol["solicitud_aprobacion_id"])])
    assert not [x for x in rs if isinstance(x, Exception)], rs
    assert sorted(r.status_code for r in rs) == [200, 409], [describir(r) for r in rs]
    assert codigo(next(r for r in rs if r.status_code == 409)) == "ESTADO_INVALIDO"
    for fid in fids:
        assert set(_estados(base, fid, _siete("F")).values()) == {"libre"}, fid
    rechazada = co.buscar(g2, fids[0], sol["cortesia_id"])
    assert rechazada is not None and rechazada["estado"] == "rechazada", rechazada


def test_E10_4_aprobaciones_solo_gerencia(base: Apoyo) -> None:
    for correo in (co.SUPERVISOR["LOL"], "finanzas@prueba.kuntur", "admin@prueba.kuntur"):
        esperar_error(co.aprobaciones(base.personal(correo)), "SIN_PERMISO")
    esperar_error(co.aprobaciones(base.cliente_nuevo("aprob")), "SIN_PERMISO")


# --- CA-RF-GER-09-4 -------------------------------------------------------------------------------------
def test_CA_RF_GER_09_4_una_cortesia_no_se_revende_ni_tiene_compra(base: Apoyo) -> None:
    """La cortesia va al correo de un cliente con cuenta (duda 78)."""
    fid = base.funcion_id("fn_normal")
    (cliente,) = con_pase(base, fid, prefijo="cortesia")
    c = co.emitir_ok(_sup(base), MOTIVO, [(fid, _ids(base, fid, ["I-1"]))], str(cliente.datos["correo"]))
    (e,) = c["entradas"]
    assert e.get("compra_id") is None, f"una cortesia no tiene compra (RN-20): {e}"
    r = reventa.publicar(cliente, e["id"], "1.00")
    esperar_error(r, "NO_REVENDIBLE")
    assert (r.json().get("datos") or {}).get("motivo") == "cortesia", describir(r)


# --- CA-RF-OPE-03-1 -------------------------------------------------------------------------------------
def test_CA_RF_OPE_03_1_bloquear_dos_asientos_libres(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="bloqueo")
    sug = esperar_estado(u.post(f"/funciones/{fid}/sugerencias", json={"cantidad": 2, "preferencia": "centro"}), 200)
    elegidos = [str(i) for i in sug["asiento_ids"]]
    assert len(elegidos) == 2, sug
    ope = base.personal("operaciones.lol@prueba.kuntur")
    co.bloquear_ok(ope, fid, elegidos, "Butacas con el respaldo roto")

    estados = {str(a["id"]): a["estado"] for a in mapa(u, fid)["asientos"]}
    assert [estados[i] for i in elegidos] == ["bloqueado", "bloqueado"]
    esperar_error(apartar(u, fid, elegidos), "ASIENTO_NO_DISPONIBLE")
    otra = esperar_estado(u.post(f"/funciones/{fid}/sugerencias", json={"cantidad": 2, "preferencia": "centro"}), 200)
    assert not set(map(str, otra["asiento_ids"])) & set(elegidos), otra

    esperar_estado(co.desbloquear(ope, fid, elegidos), 200, 204)
    estados = {str(a["id"]): a["estado"] for a in mapa(u, fid)["asientos"]}
    assert [estados[i] for i in elegidos] == ["libre", "libre"]
    esperar_error(co.desbloquear(ope, fid, elegidos), "ESTADO_INVALIDO")  # ya no estan bloqueados


def test_CA_RF_OPE_03_1_bloquear_un_asiento_vendido_da_ASIENTO_NO_DISPONIBLE(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="vendido")
    completada(base, u, fid, ["A-1"])
    ope = base.personal("operaciones.lol@prueba.kuntur")
    esperar_error(co.bloquear(ope, fid, ids(fn, ["A-1", "A-2"])), "ASIENTO_NO_DISPONIBLE")
    assert _estados(base, fid, ["A-1", "A-2"]) == {"A-1": "vendido", "A-2": "libre"}


def test_E10_4_bloquear_solo_operaciones_de_la_sede_y_con_motivo(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    asiento = ids(fn, ["A-1"])
    for correo in ("cajero.lol@prueba.kuntur", co.SUPERVISOR["LOL"], co.GERENTE1, "operaciones.cus@prueba.kuntur"):
        esperar_error(co.bloquear(base.personal(correo), fid, asiento), "SIN_PERMISO")
    ope = base.personal("operaciones.lol@prueba.kuntur")
    esperar_error(ope.post(f"/admin/funciones/{fid}/bloqueos", json={"asiento_ids": asiento}), "VALIDACION")


# --- invariantes ---------------------------------------------------------------------------------------
def test_INV_14_e_INV_15_cupo_y_separacion_de_funciones(base: Apoyo) -> None:
    violadas = [v for v in base.invariantes().get("violaciones", []) if v.get("id") in ("INV-01", "INV-02", "INV-14", "INV-15")]
    assert not violadas, violadas

