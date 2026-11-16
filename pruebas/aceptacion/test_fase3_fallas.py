"""Fase 3, T-023 a T-027: matriz de fallas en la compra (V01 §4.4).

Criterios: CA-RF-CLI-08-1 (filas F01 a F13, F15 a F19 y F21; F14 esta en
`test_fase3_pagos.py` porque abre el cortacircuitos; F20 es de caos, con
`docker compose restart db`, y queda para la fase 8); CA-RF-CLI-08-2;
CA-RNF-FIA-02-1 (cuadre al final de la matriz).

Para cada fila: compra propia, activar la falla, pagar y esperar el estado
final (acelerando con `POST /api/prueba/trabajos/conciliar_pagos`, V01 §4.4).
Tras cada fila se exige el criterio global: cuadre de dinero correcto (V03
§5.2) e INV-04 a INV-09 sin filas.

Por tarea: F02, F04, F05, F06, F15 → T-023 · F01, F07 a F13, F21 → T-024 ·
F03, F16 a F18 → T-025 (F16 ademas espera T-041, cancelar funciones) · F19 → T-027.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from kc.apoyo import Apoyo
from kc.asientos import con_pase, estados
from kc.compras import (
    a_la_vez,
    centimos,
    clon,
    completada,
    completar_reembolsos,
    compra_de,
    cuadre_correcto,
    en_segundo_plano,
    esperar_estado_compra,
    esperar_listo,
    fallas,
    forzar,
    hubo_matar,
    invariantes_de_pago,
    nueva,
    obtener,
    pagar,
    pagar_tolerante,
)
from kc.correo import con_pdf, mensajes_a
from kc.http import Usuario, codigo, describir, esperar_estado, hasta, items
from kc.simulador import (
    TARJETA_500,
    TARJETA_LENTA,
    TARJETA_MUDA,
    TARJETA_PENDIENTE,
    YAPE_APROBADO,
    Simulador,
)

pytestmark = pytest.mark.fase3

CONCILIACION_FORZADA_S = 60  # V03 §6: 10 s forzando; se deja margen por los reinicios de procesos


@pytest.fixture
def global_ok(base: Apoyo, sim: Simulador) -> Iterator[Simulador]:
    """Criterio global de V01 §4.4 tras cada fila."""
    yield sim
    if hubo_matar():
        esperar_listo()  # que el cuadre no reciba el 502 del proxy (duda 117)
    cuadre_correcto(base)
    invariantes_de_pago(base)


def _completada_sin_duplicados(c: dict[str, Any], n: int) -> None:
    assert c["estado"] == "completada", c
    ids_entradas = [e["id"] for e in c["entradas"]]
    assert len(ids_entradas) == len(set(ids_entradas)) == len(c["items"]) == n, c["entradas"]
    assert {e["asiento_etiqueta"] for e in c["entradas"]} == {i["etiqueta"] for i in c["items"]}


def _un_cargo(sim: Simulador, c: dict[str, Any]) -> dict[str, Any]:
    cargos = sim.cargos_de(c["codigo"])
    assert len(cargos) == 1, f"se esperaba 1 cargo para {c['codigo']}: {cargos}"
    return cargos[0]


def _cargo_y_reembolso_total(sim: Simulador, c: dict[str, Any]) -> None:
    cargo = _un_cargo(sim, c)
    reembolsos = sim.reembolsos_de_cargos([cargo])
    assert len(reembolsos) == 1, f"se esperaba 1 reembolso: {reembolsos}"
    assert reembolsos[0]["monto_centimos"] == cargo["monto_centimos"], (reembolsos, cargo)


# --- T-024: pago sin compra (primero, con el reloj sin desfase) ----------------------
def test_CA_RF_CLI_08_1_F21_cargo_desconocido_se_reembolsa_completo(base: Apoyo, global_ok: Simulador) -> None:
    """Version corta de CA-RF-FIN-01-1 (completa en `test_fase3_avisos.py`). Va
    primero: el paso C de la conciliacion mira los ultimos 15 min y el
    simulador usa el reloj real (duda 25); aqui el reloj aun no se adelanto."""
    cargo = global_ok.crear_cargo(2500, f"EXTERNO-{uuid.uuid4().hex[:8]}")
    forzar(base, "conciliar_pagos")

    def reembolsado() -> bool:
        forzar(base, "procesar_reembolsos")
        actual = next(x for x in global_ok.cargos() if x["id"] == cargo["id"])
        return actual.get("reembolsado_centimos") == 2500

    hasta(reembolsado, 60, cada_s=2, mensaje="cargo desconocido reembolsado por completo")


# --- T-023 ----------------------------------------------------------------------
def test_CA_RF_CLI_08_1_F02_cae_despues_de_cobrar_y_termina_completada(base: Apoyo, global_ok: Simulador) -> None:
    u, c, _ = nueva(base, ("A-1", "A-2"))
    fallas(base, {"despues_de_cobrar": "matar:una_vez"})
    pagar_tolerante(u, c["id"])
    esperar_listo()
    final = esperar_estado_compra(base, u, c["id"], ("completada",), CONCILIACION_FORZADA_S, forzar_conciliacion=True)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F04_cae_con_el_cobro_registrado_y_la_retoma_conciliar(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("B-1", "B-2"))
    fallas(base, {"despues_de_registrar_cobro": "matar:una_vez"})
    pagar_tolerante(u, c["id"])
    esperar_listo()
    final = esperar_estado_compra(base, u, c["id"], ("completada",), CONCILIACION_FORZADA_S, forzar_conciliacion=True)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F05_error_durante_la_emision_se_completa_sin_duplicar(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("C-1", "C-2"))
    fallas(base, {"durante_emision": "abortar:una_vez"})
    r, _ = pagar_tolerante(u, c["id"])
    if r is not None and r.status_code == 200:
        assert compra_de(r)["estado"] in ("cobrada", "completada"), describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada",), CONCILIACION_FORZADA_S, forzar_conciliacion=True)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)
    fid = str(u.datos["funcion"]["funcion_id"])
    # Con otro cliente: el pase del comprador se consumio al completar (S-40, duda 36).
    (mirador,) = con_pase(base, fid, prefijo="mira")
    assert estados(mirador, fid, ["C-1", "C-2"]) == {"C-1": "vendido", "C-2": "vendido"}


def test_CA_RF_CLI_08_1_F06_cae_despues_de_emitir_y_el_cliente_la_ve_completada(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("D-1", "D-2"))
    fallas(base, {"despues_de_emitir": "matar:una_vez"})
    pagar_tolerante(u, c["id"])
    esperar_listo()
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 10)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F15_diez_envios_con_la_misma_clave_un_cargo(base: Apoyo, global_ok: Simulador) -> None:
    u, c, _ = nueva(base, ("E-1", "E-2"))
    token = global_ok.tokenizar("yape", YAPE_APROBADO)
    clave = str(uuid.uuid4())
    clones = [clon(u) for _ in range(10)]
    respuestas = a_la_vez([(lambda cl=cl: pagar(cl, c["id"], "yape", clave=clave, token=token)[0]) for cl in clones])
    for r in respuestas:
        assert isinstance(r, httpx.Response), r
        assert r.status_code in (200, 202) or codigo(r) == "IDEMPOTENCIA_EN_CURSO", describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 10)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


# --- T-024: respuestas lentas, avisos y conciliacion ----------------------------------
def test_CA_RF_CLI_08_1_F01_cae_antes_de_cobrar_y_termina_fallida_sin_cargo(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("F-1", "F-2"))
    fid = str(u.datos["funcion"]["funcion_id"])
    fallas(base, {"antes_de_cobrar": "matar:una_vez"})
    pagar_tolerante(u, c["id"])
    esperar_listo()
    base.avanzar(181)  # E09 §5.7 A: sin cargo y con mas de 180 s → rechazado `sin_cargo`
    final = esperar_estado_compra(base, u, c["id"], ("fallida",), CONCILIACION_FORZADA_S,
                                  forzar_conciliacion=True, avanzar_seg=0)
    assert final["pago"]["estado"] == "rechazado", final["pago"]
    assert final["pago"]["motivo_rechazo"] == "sin_cargo", final["pago"]
    assert global_ok.cargos_de(c["codigo"]) == []
    assert estados(u, fid, ["F-1", "F-2"]) == {"F-1": "libre", "F-2": "libre"}


def test_CA_RF_CLI_08_1_F07_respuesta_a_los_30_s_da_202_y_completa_el_aviso(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("G-1", "G-2"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_LENTA, sim=global_ok)
    esperar_estado(r, 202)
    cuerpo = compra_de(r)
    # El simulador aprueba el cargo al instante y solo demora la respuesta; el
    # aviso sale ≈ 1 s despues (E08 §5.3), antes de los 10 s del servidor. Por
    # eso el `202` puede traer la compra ya `completada` (duda 45).
    assert (cuerpo["estado"], cuerpo["pago"]["estado"]) in (
        ("iniciada", "en_proceso"), ("completada", "aprobado")
    ), cuerpo
    # Sin forzar la conciliacion: lo resuelve el aviso.
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 45)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F08_respuesta_500_y_completa_el_aviso(base: Apoyo, global_ok: Simulador) -> None:
    u, c, _ = nueva(base, ("H-1", "H-2"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_500, sim=global_ok)
    assert r.status_code in (200, 202), describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 20)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F09_sin_respuesta_ni_aviso_lo_resuelve_la_conciliacion(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("I-1", "I-2"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_MUDA, sim=global_ok)
    assert r.status_code == 202, describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada", "reembolsada"), CONCILIACION_FORZADA_S,
                                  forzar_conciliacion=True)
    if final["estado"] == "completada":
        _completada_sin_duplicados(final, 2)
        _un_cargo(global_ok, c)
    else:
        _cargo_y_reembolso_total(global_ok, c)


def test_CA_RF_CLI_08_1_F10_pendiente_se_aprueba_a_los_20_s_y_completa_el_aviso(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("J-5", "J-6"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_PENDIENTE, sim=global_ok)
    esperar_estado(r, 202)
    assert compra_de(r)["pago"]["estado"] == "en_proceso", r.text
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 40)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F11_cae_al_recibir_el_aviso_y_termina_completada(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("A-14", "A-15"))
    fallas(base, {"aviso_antes_de_procesar": "matar:una_vez"})
    token = global_ok.tokenizar("tarjeta", TARJETA_LENTA)
    r, clave = pagar(u, c["id"], "tarjeta", token=token)
    if r.status_code == 502 and not r.headers.get("X-Traza-Id"):
        # El `matar` tumbo la replica que atendia este POST y el proxy no lo reintenta
        # (E11 §2.2; dudas 73 y 230). El cliente reintenta con la MISMA clave (E07 §6.3).
        esperar_listo()
        r, _ = pagar(u, c["id"], "tarjeta", clave=clave, token=token)
        assert r.status_code in (200, 202), describir(r)
    else:
        assert r.status_code == 202, describir(r)
    # Reintento del aviso (5 s) o conciliacion: ambos caminos valen.
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 90)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F12_avisos_triplicados_completan_una_sola_vez(base: Apoyo, global_ok: Simulador) -> None:
    """Con la tarjeta `…0127` la compra solo puede completarse por el aviso, que
    llega 3 veces."""
    u, c, _ = nueva(base, ("B-14", "B-15"))
    global_ok.falla("avisos_duplicados")
    pagar(u, c["id"], "tarjeta", TARJETA_500, sim=global_ok)
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 20)
    # Se espera a que la bandeja de salida quede vacia: para entonces llegaron las 3 copias.
    hasta(lambda: esperar_estado(base.http.get("/outbox"), 200).get("pendientes") == 0, 30,
          mensaje="outbox sin pendientes")
    final = obtener(u, c["id"])
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


def test_CA_RF_CLI_08_1_F13_avisos_con_firma_invalida_se_rechazan_y_completa_la_conciliacion(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("C-14", "C-15"))
    global_ok.falla("avisos_firma_invalida")
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_500, sim=global_ok)
    assert r.status_code == 202, describir(r)
    # El aviso sale ≈ 1 s despues del cargo; si se aceptara, la compra se completaria sola.
    time.sleep(4)  # tiempo real de la pasarela (E08 §5.3), no del reloj de prueba
    assert obtener(u, c["id"])["estado"] == "iniciada", "un aviso con firma invalida cambio la compra"
    final = esperar_estado_compra(base, u, c["id"], ("completada",), CONCILIACION_FORZADA_S, forzar_conciliacion=True)
    _completada_sin_duplicados(final, 2)
    _un_cargo(global_ok, c)


# --- T-025: reembolsos -------------------------------------------------------------
def test_CA_RF_CLI_08_1_F03_cobro_tras_vencer_el_apartado_termina_reembolsada(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("D-14", "D-15"))
    fid = str(u.datos["funcion"]["funcion_id"])
    global_ok.falla("sin_avisos")
    fallas(base, {"despues_de_cobrar": "matar:una_vez"})
    pagar_tolerante(u, c["id"])
    esperar_listo()
    base.avanzar(601)  # vence el apartado (480 s) y su gracia (120 s)
    forzar(base, "expirar_apartados")
    (mirador,) = con_pase(base, fid)
    assert estados(mirador, fid, ["D-14", "D-15"]) == {"D-14": "libre", "D-15": "libre"}
    # E05 §2.3 regla 1: con un intento en proceso la compra no sale de `iniciada`.
    assert obtener(u, c["id"])["estado"] == "iniciada"
    forzar(base, "conciliar_pagos")
    final = completar_reembolsos(base, u, c["id"])
    assert len(final["reembolsos"]) == 1 and final["reembolsos"][0]["monto"] == final["total"], final["reembolsos"]
    assert final["reembolsos"][0]["motivo"] == "falla_post_cobro", final["reembolsos"]
    _cargo_y_reembolso_total(global_ok, c)


def test_CA_RF_CLI_08_1_F16_funcion_cancelada_antes_de_emitir_termina_reembolsada(
    base: Apoyo, global_ok: Simulador
) -> None:
    """Espera T-041 (`POST /admin/funciones/{id}/cancelacion`)."""
    u, c, _ = nueva(base, ("E-14", "E-15"))
    fid = str(u.datos["funcion"]["funcion_id"])
    fallas(base, {"despues_de_cobrar": "demorar:5000"})
    resultado = en_segundo_plano(lambda: pagar(u, c["id"], timeout=60)[0])
    try:
        hasta(lambda: global_ok.cargos_de(c["codigo"]), 10, mensaje="cargo creado (la emision esta demorada)")
        ope = base.personal("operaciones.lol@prueba.kuntur")
        # E07 §12: la cancelacion responde `202 {funcion_id, estado, compras_afectadas}` (antes se esperaba 200).
        esperar_estado(ope.post(f"/admin/funciones/{fid}/cancelacion", json={"motivo": "Falla del proyector"}), 202)
    finally:
        # Si la cancelacion falla (T-041 aun no existe), el pago sigue en curso
        # con 5 s de demora: hay que esperarlo, o el cierre mide el cuadre con
        # la compra aun `iniciada` y reporta un cobro sin destino falso (duda 44).
        resultado(60)
    final = completar_reembolsos(base, u, c["id"])
    assert all(e["estado"] != "vigente" for e in final["entradas"]), final["entradas"]
    _cargo_y_reembolso_total(global_ok, c)


def _cancelada_con_reembolso_pendiente(apoyo: Apoyo) -> tuple[Usuario, dict[str, Any]]:
    fn = apoyo.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(apoyo, fid)
    c = completada(apoyo, u, fid, ["F-14", "F-15"])
    esperar_estado(u.post(f"/compras/{c['id']}/cancelacion"), 200)
    return u, c


def test_CA_RF_CLI_08_1_F17_cae_antes_de_reembolsar_y_el_reembolso_se_completa(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c = _cancelada_con_reembolso_pendiente(base)
    fallas(base, {"antes_de_reembolsar": "matar:una_vez"})
    forzar(base, "procesar_reembolsos")
    esperar_listo()
    base.avanzar(121)  # E09 §5.8: un reembolso `en_proceso` con mas de 2 min se consulta
    final = completar_reembolsos(base, u, c["id"])
    assert [r["estado"] for r in final["reembolsos"]] == ["completado"], final["reembolsos"]
    _cargo_y_reembolso_total(global_ok, c)


def test_CA_RF_CLI_08_1_F18_cae_despues_de_reembolsar_y_no_reembolsa_dos_veces(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c = _cancelada_con_reembolso_pendiente(base)
    fallas(base, {"despues_de_reembolsar": "matar:una_vez"})
    forzar(base, "procesar_reembolsos")
    esperar_listo()
    base.avanzar(121)
    final = completar_reembolsos(base, u, c["id"])
    assert [r["estado"] for r in final["reembolsos"]] == ["completado"], final["reembolsos"]
    _cargo_y_reembolso_total(global_ok, c)  # exactamente 1 reembolso en el simulador


# --- T-027: entrega duplicada de un evento --------------------------------------------
def test_CA_RF_CLI_08_1_F19_evento_entregado_dos_veces_un_comprobante_una_notificacion_un_correo(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c, _ = nueva(base, ("G-14", "G-15"))
    fallas(base, {"outbox_antes_de_marcar": "abortar:una_vez"})
    r, _ = pagar(u, c["id"], sim=global_ok)
    esperar_estado(r, 200)
    comprobantes = hasta(
        lambda: [x for x in items(esperar_estado(u.get(f"/compras/{c['id']}/comprobantes"), 200))
                 if x["estado"] == "emitido"],
        30, mensaje="comprobante emitido",
    )
    hasta(lambda: esperar_estado(base.http.get("/outbox"), 200).get("pendientes") == 0, 30,
          mensaje="outbox sin pendientes")
    forzar(base, "enviar_correos")
    assert len(items(esperar_estado(u.get(f"/compras/{c['id']}/comprobantes"), 200))) == 1, comprobantes

    notifs = items(esperar_estado(u.get("/yo/notificaciones"), 200))
    de_compra = [n for n in notifs if "compra" in n["tipo"] and "complet" in n["tipo"]]
    assert len(de_compra) == 1, f"notificaciones de compra completada: {notifs}"

    correo = str(u.datos["correo"])
    mensajes = hasta(lambda: (m if len(m := mensajes_a(correo)) >= 2 else None), 30, cada_s=1,
                     mensaje="correo de entradas y de comprobante")
    con = [m for m in mensajes if con_pdf(m)]
    sin = [m for m in mensajes if not con_pdf(m)]
    assert len(con) == 1 and len(sin) == 1, f"se esperaban 1 correo de entradas y 1 con PDF: {[m['Subject'] for m in mensajes]}"


# --- CA-RF-CLI-08-2 -------------------------------------------------------------------
def _reembolsando(apoyo: Apoyo, sim: Simulador) -> tuple[Usuario, dict[str, Any]]:
    """Compra que pasa a `reembolsando`: pago lento (…0119) y el apartado vence
    antes de la aprobacion (CA-RNF-FIA-02-2, segunda parte)."""
    u, c, _ = nueva(apoyo, ("H-14", "H-15"))
    pendiente = en_segundo_plano(lambda: pagar(u, c["id"], "tarjeta", TARJETA_LENTA, sim=sim)[0])
    hasta(lambda: obtener(u, c["id"]).get("pago"), 10, mensaje="intento registrado")
    apoyo.avanzar(700)
    forzar(apoyo, "expirar_apartados")
    pendiente(30)
    esperar_estado_compra(apoyo, u, c["id"], ("reembolsando", "reembolsada"), 60)
    return u, c


def test_CA_RF_CLI_08_2_compra_reembolsando_avisa_y_termina_reembolsada_por_el_total(
    base: Apoyo, global_ok: Simulador
) -> None:
    u, c = _reembolsando(base, global_ok)
    hasta(
        lambda: [n for n in items(esperar_estado(u.get("/yo/notificaciones"), 200)) if "reembols" in n["tipo"]],
        30, mensaje="notificacion de reembolso",
    )
    final = completar_reembolsos(base, u, c["id"])
    assert len(final["reembolsos"]) == 1, final["reembolsos"]
    assert centimos(final["reembolsos"][0]["monto"]) == centimos(final["total"]), final
    assert final["reembolsos"][0]["estado"] == "completado"
    _cargo_y_reembolso_total(global_ok, c)


def test_CA_RF_CLI_08_2_compra_reembolsando_tiene_nota_de_credito(base: Apoyo, global_ok: Simulador) -> None:
    """Ambigua (duda 24): una compra que nunca llego a `completada` no tuvo
    boleta, y E09 §17.1 emite la nota de credito "sobre el comprobante de la
    compra". Se prueba el criterio tal como esta escrito."""
    u, c = _reembolsando(base, global_ok)
    completar_reembolsos(base, u, c["id"])
    notas = hasta(
        lambda: [x for x in items(esperar_estado(u.get(f"/compras/{c['id']}/comprobantes"), 200))
                 if x["tipo"] == "nota_credito"],
        30, mensaje="nota de credito",
    )
    assert len(notas) == 1, notas


# --- CA-RNF-FIA-02-1: al terminar la matriz ------------------------------------------------
def test_CA_RNF_FIA_02_1_tras_la_matriz_cero_cobros_sin_entrada_ni_reembolso(base: Apoyo) -> None:
    forzar(base, "conciliar_pagos")
    forzar(base, "procesar_reembolsos")
    cuadre_correcto(base)
    invariantes_de_pago(base)
