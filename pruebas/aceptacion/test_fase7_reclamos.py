"""Fase 7, T-047: Libro de Reclamaciones (CA-RF-CLI-22-1, 2; CA-RNF-LEG-03-1 parte API; CB-72).

Reloj (V03 §2; el plazo en dias habiles es de negocio, E03 §7.4; Mailpit y el envio de correos
usan el tiempo real):
- Sin mover el reloj: registro, constancia (≤ 30 s, sin forzar `enviar_correos`), seguimiento,
  atencion, respuesta, permisos.
- Al final, `vigilar_reclamos` adelanta el reloj hasta el dia habil anterior al vencimiento, a
  las 08:05 (hora de Lima). "Proximo a vencer" no esta definido (duda): se usa el ultimo dia
  habil antes de `vence_en`.
- Despues, con el escenario reiniciado, el plazo contado desde un sabado.
"""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from kc import auditoria as au
from kc import reclamos as rc
from kc.apoyo import Apoyo
from kc.flujos import LIMA, ahora_prueba, dia_lima_a_las
from kc.http import Usuario, esperar_error, esperar_estado, hasta, items

pytestmark = pytest.mark.fase7

RESPUESTA = "Lamentamos la demora. Se devolvio el importe de la entrada y se reforzo el control de horarios."
OBLIGATORIOS = ("tipo", "sede_id", "nombre", "doc_tipo", "doc_numero", "domicilio", "correo", "bien_tipo",
                "descripcion", "pedido")  # E06 §11: NOT NULL (E07 §10.1)


@pytest.fixture(scope="module")
def lol(base: Apoyo) -> str:
    return base.sede_id("LOL")


@pytest.fixture(scope="module")
def sup(base: Apoyo) -> Usuario:
    return base.personal(rc.SUPERVISOR["LOL"])


@pytest.fixture(scope="module")
def publico_reclama(base: Apoyo, lol: str) -> SimpleNamespace:
    """Un reclamo sin cuenta, presentado al empezar el archivo."""
    persona = rc.datos_reconocibles()
    u = Usuario(etiqueta="reclamante")
    antes = ahora_prueba(base)
    creado = rc.presentar_ok(u, rc.cuerpo(lol, persona))
    return SimpleNamespace(u=u, persona=persona, creado=creado, antes=antes)


# --- CA-RF-CLI-22-1 --------------------------------------------------------------------------
def test_CA_RF_CLI_22_1_numero_vence_a_15_dias_habiles_y_seguimiento_registrado(
    base: Apoyo, publico_reclama: SimpleNamespace
) -> None:
    c = publico_reclama.creado
    m = rc.NUMERO.match(str(c.get("numero")))
    assert m, f"numero con formato LR-<año>-NNNNNN (E02 §14): {c}"
    assert int(m.group(1)) == publico_reclama.antes.astimezone(LIMA).year, c
    assert c.get("codigo_seguimiento"), c

    seg = rc.seguimiento_ok(publico_reclama.u, c["numero"], c["codigo_seguimiento"])
    assert seg["estado"] == "registrado" and seg["numero"] == c["numero"], seg
    assert seg["tipo"] == "reclamo" and seg.get("respuesta") is None, seg
    faltan = [k for k in rc.CAMPOS_SEGUIMIENTO if k not in seg]
    assert not faltan, f"al seguimiento le faltan {faltan} (E07 §10)"
    registrado = rc.lima(seg["registrado_en"])
    assert abs((registrado - publico_reclama.antes).total_seconds()) < 120, (registrado, publico_reclama.antes)
    vence = rc.lima(c["vence_en"])
    assert rc.lima(seg["vence_en"]) == vence
    assert vence.date() in rc.vencimientos_aceptados(registrado), (
        f"vence_en {vence} no esta a 15 dias habiles de {registrado} (E02 §10, AV-09): "
        f"se aceptan {sorted(rc.vencimientos_aceptados(registrado))}"
    )
    # El seguimiento es publico pero no muestra datos personales del reclamante (E10 §7).
    texto = json.dumps(seg, ensure_ascii=False)
    for k in ("nombre", "doc_numero", "telefono", "domicilio", "correo"):
        assert publico_reclama.persona[k] not in texto, f"el seguimiento muestra {k}"


def test_CA_RF_CLI_22_1_llega_la_constancia_por_correo_en_30_s(publico_reclama: SimpleNamespace) -> None:
    """E08 §2: `reclamo_constancia` al correo del reclamante (V03 §6: ≤ 30 s)."""
    numero = publico_reclama.creado["numero"]
    m = rc.esperar_correo_con(publico_reclama.persona["correo"], numero, 30)
    texto = rc.texto_de(m)
    assert publico_reclama.persona["doc_numero"] not in texto, "la constancia no lleva el documento (E08 §2 regla 4)"


def test_CA_RF_CLI_22_2_codigo_incorrecto_o_numero_ajeno_dan_NO_ENCONTRADO(
    base: Apoyo, publico_reclama: SimpleNamespace
) -> None:
    c = publico_reclama.creado
    u = Usuario(etiqueta="curioso")
    esperar_error(rc.seguimiento(u, c["numero"], "codigo-equivocado-123"), "NO_ENCONTRADO")
    esperar_error(rc.seguimiento(u, c["numero"], str(c["codigo_seguimiento"])[:-1] + "x"), "NO_ENCONTRADO")
    esperar_error(u.get(f"/reclamos/{c['numero']}"), "NO_ENCONTRADO")
    año = rc.NUMERO.match(c["numero"]).group(1)  # type: ignore[union-attr]
    esperar_error(rc.seguimiento(u, f"LR-{año}-999999", c["codigo_seguimiento"]), "NO_ENCONTRADO")


def test_CA_RF_CLI_22_1_cliente_con_cuenta_lo_ve_en_su_lista_y_en_su_bandeja(base: Apoyo, lol: str) -> None:
    cliente = base.cliente_nuevo("reclama")
    otro = base.cliente_nuevo("reclama-otro")
    persona = {**rc.datos_reconocibles(), "correo": str(cliente.datos["correo"])}
    c = rc.presentar_ok(cliente, rc.cuerpo(lol, persona, tipo="queja", bien_tipo="servicio", monto_reclamado=None))
    mios = items(esperar_estado(cliente.get("/yo/reclamos"), 200))
    assert c["numero"] in {x.get("numero") for x in mios}, mios
    assert c["numero"] not in {x.get("numero") for x in items(esperar_estado(otro.get("/yo/reclamos"), 200))}
    seg = rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])
    assert seg["tipo"] == "queja", seg
    # E08 §2: "Reclamo registrado / respondido → Reclamante, bandeja: si (si tiene cuenta)".
    hasta(lambda: (base.trabajo("despachar_outbox") and False) or rc.avisos_de_reclamo(cliente, c["numero"]), 30,
          cada_s=1, mensaje="constancia en la bandeja del cliente")
    rc.esperar_correo_con(persona["correo"], c["numero"], 30)


# --- CA-RNF-LEG-03-1 (parte API): el formulario exige los campos de E07 §10.1 -------------------------
@pytest.mark.parametrize("campo", OBLIGATORIOS)
def test_CA_RNF_LEG_03_1_falta_un_campo_obligatorio_da_VALIDACION(base: Apoyo, lol: str, campo: str) -> None:
    cuerpo = rc.cuerpo(lol)
    del cuerpo[campo]
    r = rc.presentar(Usuario(), cuerpo)
    esperar_error(r, "VALIDACION")
    campos = [e.get("campo", "") for e in r.json().get("datos", {}).get("errores", [])]
    assert any(campo in c for c in campos), f"VALIDACION sin el campo {campo}: {campos}"


@pytest.mark.parametrize("cambio", [
    {"tipo": "sugerencia"}, {"bien_tipo": "otro"}, {"es_menor": True, "apoderado_nombre": None},
    {"monto_reclamado": "18.5"}, {"campo_desconocido": 1}, {"descripcion": "   "},
])
def test_CA_RNF_LEG_03_1_valores_invalidos_dan_VALIDACION(base: Apoyo, lol: str, cambio: dict[str, Any]) -> None:
    esperar_error(rc.presentar(Usuario(), rc.cuerpo(lol, **cambio)), "VALIDACION")


def test_CA_RNF_LEG_03_1_menor_con_apoderado_se_acepta(base: Apoyo, lol: str) -> None:
    """E06 §11: `es_menor` exige `apoderado_nombre` (control positivo del caso anterior)."""
    rc.presentar_ok(Usuario(), rc.cuerpo(lol, es_menor=True, apoderado_nombre="Rosa Mamani Ccori"))


# --- CA-RF-CLI-22-2: atencion y respuesta desde la sede ---------------------------------------------
def test_CA_RF_CLI_22_2_el_supervisor_lo_atiende_y_responde_y_el_cliente_lo_ve(
    base: Apoyo, sup: Usuario, publico_reclama: SimpleNamespace
) -> None:
    c, persona = publico_reclama.creado, publico_reclama.persona
    completo = rc.buscar(sup, c["numero"])
    assert completo, "el reclamo de LOL no aparece en GET /admin/reclamos del supervisor de LOL"
    assert completo.get("estado") == "registrado", completo
    assert completo.get("nombre") == persona["nombre"], "reclamo_completo trae los datos del reclamante (E07 §10)"
    assert c["numero"] in {x["numero"] for x in rc.de_sede(sup, "registrado")}
    # Aviso en la bandeja del supervisor de la sede (E08 §1.2 `reclamo.registrado`).
    hasta(lambda: (base.trabajo("despachar_outbox") and False) or rc.avisos_de_reclamo(sup, c["numero"], str(completo["id"])),
          30, cada_s=1, mensaje="aviso del reclamo al supervisor de LOL")

    esperar_estado(rc.atender(sup, completo["id"]), 200)
    assert rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])["estado"] == "en_atencion"
    assert c["numero"] in {x["numero"] for x in rc.de_sede(sup, "en_atencion")}

    esperar_error(rc.responder(sup, completo["id"], "Muy corta, 19 car."), "VALIDACION")  # < 20 caracteres
    assert rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])["estado"] == "en_atencion"
    esperar_estado(rc.responder(sup, completo["id"], RESPUESTA), 200)
    seg = rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])
    assert seg["estado"] == "respondido" and seg["respuesta"] == RESPUESTA and seg["respondido_en"], seg
    # Correo `reclamo_respuesta` (E08 §2) en ≤ 30 s.
    m = rc.esperar_correo_con(persona["correo"], RESPUESTA[:40], 30)
    assert c["numero"] in rc.texto_de(m)
    # Auditoria `reclamo.respondido` (E02 §15) sin datos personales.
    reg = au.esperar_registro(base.personal("finanzas@prueba.kuntur"), "reclamo.respondido", str(completo["id"]))
    assert str(reg["actor_id"]) == str(sup.datos["cuenta_id"]), reg
    au.sin_datos_personales(reg, [persona[k] for k in ("nombre", "doc_numero", "telefono", "domicilio", "correo")])


def test_CA_RF_CLI_22_2_un_reclamo_respondido_no_se_responde_otra_vez(
    base: Apoyo, sup: Usuario, lol: str
) -> None:
    """E05 no fija las transiciones del reclamo (duda): se supone que `respondido` es final."""
    c = rc.presentar_ok(Usuario(), rc.cuerpo(lol))
    rid = rc.buscar(sup, c["numero"])["id"]  # type: ignore[index]
    esperar_estado(rc.atender(sup, rid), 200)
    esperar_estado(rc.responder(sup, rid, RESPUESTA), 200)
    esperar_error(rc.responder(sup, rid, RESPUESTA + " Segunda version de la respuesta."), "ESTADO_INVALIDO")
    assert rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])["respuesta"] == RESPUESTA


# --- CB-72 y E10 §4: reclamo.gestionar (sede para el supervisor; todas para finanzas) ------------------
def test_CB_72_el_supervisor_de_otra_sede_no_ve_ni_atiende_el_reclamo(
    base: Apoyo, sup: Usuario, lol: str
) -> None:
    c = rc.presentar_ok(Usuario(), rc.cuerpo(lol))
    rid = str(rc.buscar(sup, c["numero"])["id"])  # type: ignore[index]
    cus = base.personal(rc.SUPERVISOR["CUS"])
    assert rc.buscar(cus, c["numero"]) is None, "el supervisor de CUS ve un reclamo de LOL"
    esperar_error(rc.atender(cus, rid), "SIN_PERMISO")
    esperar_error(rc.responder(cus, rid, RESPUESTA), "SIN_PERMISO")
    assert rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])["estado"] == "registrado"
    # Finanzas gestiona reclamos de todas las sedes (E10 §4, S-27).
    fin = base.personal("finanzas@prueba.kuntur")
    assert rc.buscar(fin, c["numero"]), "finanzas no ve el reclamo de LOL"
    esperar_estado(rc.atender(fin, rid), 200)


@pytest.mark.parametrize("correo", ["cajero.lol@prueba.kuntur", "operaciones.lol@prueba.kuntur",
                                    "gerente1@prueba.kuntur", "admin@prueba.kuntur", "ingreso.lol@prueba.kuntur"])
def test_E10_4_sin_reclamo_gestionar_da_SIN_PERMISO(base: Apoyo, lol: str, correo: str) -> None:
    c = rc.presentar_ok(Usuario(), rc.cuerpo(lol))
    rid = str(rc.buscar(base.personal(rc.SUPERVISOR["LOL"]), c["numero"])["id"])  # type: ignore[index]
    u = base.personal(correo)
    esperar_error(u.get("/admin/reclamos"), "SIN_PERMISO")
    esperar_error(rc.atender(u, rid), "SIN_PERMISO")


def test_E10_4_un_cliente_no_gestiona_reclamos_y_un_id_inexistente_da_NO_ENCONTRADO(base: Apoyo, sup: Usuario) -> None:
    esperar_error(base.cliente_nuevo("rc-cli").get("/admin/reclamos"), "SIN_PERMISO")
    esperar_error(Usuario().get("/admin/reclamos"), "NO_AUTENTICADO")
    esperar_error(rc.atender(sup, "00000000-0000-7000-8000-000000000000"), "NO_ENCONTRADO")
    esperar_error(Usuario().get("/yo/reclamos"), "NO_AUTENTICADO")


# --- Al final: vigilar_reclamos (mueve el reloj) -----------------------------------------------------
def test_CA_RNF_LEG_03_1_un_reclamo_proximo_a_vencer_avisa_al_supervisor(base: Apoyo, lol: str) -> None:
    sup = base.personal(rc.SUPERVISOR["LOL"])
    pendiente = rc.presentar_ok(Usuario(), rc.cuerpo(lol))
    respondido = rc.presentar_ok(Usuario(), rc.cuerpo(lol))
    rid_p = str(rc.buscar(sup, pendiente["numero"])["id"])  # type: ignore[index]
    rid_r = str(rc.buscar(sup, respondido["numero"])["id"])  # type: ignore[index]
    esperar_estado(rc.atender(sup, rid_r), 200)
    esperar_estado(rc.responder(sup, rid_r, RESPUESTA), 200)
    base.trabajo("despachar_outbox")
    antes_p = len(rc.avisos_de_reclamo(sup, pendiente["numero"], rid_p))
    cus = base.personal(rc.SUPERVISOR["CUS"])

    # Hasta el dia habil anterior al vencimiento, 08:05 (hora de Lima); sigue sin vencer.
    vence = rc.lima(pendiente["vence_en"])
    dia = vence.date() - timedelta(days=1)
    while dia.weekday() >= 5:
        dia -= timedelta(days=1)
    ahora = ahora_prueba(base)
    objetivo = dia_lima_a_las(ahora, (dia - ahora.astimezone(LIMA).date()).days, 8, 5)
    assert objetivo < vence, (objetivo, vence)
    base.avanzar(int((objetivo - ahora).total_seconds()) + 1)
    base.trabajo("vigilar_reclamos")
    base.trabajo("despachar_outbox")

    sup = base.personal(rc.SUPERVISOR["LOL"])  # la sesion de personal vence a las 12 h (V03 §2)
    hasta(lambda: len(rc.avisos_de_reclamo(sup, pendiente["numero"], rid_p)) > antes_p, 30, cada_s=1,
          mensaje="aviso de reclamo proximo a vencer al supervisor de LOL")
    assert not [n for n in rc.avisos_de_reclamo(sup, respondido["numero"], rid_r) if "venc" in json.dumps(n).lower()], \
        "un reclamo ya respondido no esta por vencer"
    cus = base.personal(rc.SUPERVISOR["CUS"])
    assert not rc.avisos_de_reclamo(cus, pendiente["numero"], rid_p), "el aviso es solo para la sede del reclamo"


def test_CA_RF_CLI_22_1_el_plazo_cuenta_dias_habiles_desde_un_sabado(base_fresco: Apoyo) -> None:
    """Registrado un sabado, los 15 dias habiles empiezan el lunes (no 15 dias corridos)."""
    ahora = ahora_prueba(base_fresco)
    hoy = ahora.astimezone(LIMA).date()
    dias = (5 - hoy.weekday()) % 7 or 7  # el proximo sabado
    objetivo = dia_lima_a_las(ahora, dias, 10, 0)
    base_fresco.avanzar(int((objetivo - ahora).total_seconds()) + 1)
    c = rc.presentar_ok(Usuario(), rc.cuerpo(base_fresco.sede_id("LOL")))
    registrado = rc.lima(rc.seguimiento_ok(Usuario(), c["numero"], c["codigo_seguimiento"])["registrado_en"])
    assert registrado.weekday() == 5, registrado
    vence = rc.lima(c["vence_en"])
    assert vence.date() in rc.vencimientos_aceptados(registrado), (vence, sorted(rc.vencimientos_aceptados(registrado)))
    assert vence.date() > (registrado + timedelta(days=15)).date(), "15 dias habiles son mas que 15 dias corridos"
