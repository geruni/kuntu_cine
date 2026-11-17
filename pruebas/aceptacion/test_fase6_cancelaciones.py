"""Fase 6, T-041: cancelacion y reprogramacion de funciones (E07 §6, §12; E09 §8; RN-29).

Criterios: CA-RF-OPE-02-1 a 5; CB-59, CB-60, CB-61; la parte "funcion cancelada" de
CA-RF-CLI-14-1; la regularizacion reembolsada por una cancelacion (E09 §8 (c)); la
fila de riesgo de T-041 (cancelacion masiva en lotes, idempotente). F16 de la fase 3
(`test_fase3_fallas.py`) cubre ademas "cancelar con un pago a punto de emitirse".

Escenario principal (CA-RF-OPE-02-1): `fn_normal` con 3 compras completadas, 1 oferta
publicada (de la primera compra) y 1 apartado activo de otra cuenta. Las demas pruebas
usan funciones propias (`POST /api/prueba/funciones`) para no tocar ese conteo.

Reloj (V03 §2): sin moverlo hasta las dos ultimas pruebas:
- CA-RF-OPE-02-3 adelanta hasta pasar `vence_en` (48 h, reloj de negocio) y fuerza
  `resolver_opciones_cancelacion`;
- la ultima adelanta hasta 119 min antes del inicio de la funcion destino de un cambio.
El simulador usa el reloj real: los reembolsos se completan con `procesar_reembolsos`.
"""

from __future__ import annotations

import time
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from kc import cancelaciones as cx
from kc import compras, reventa
from kc.antifraude import outbox_vacio
from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids, mapa
from kc.caja import Caja
from kc.compras import completada, completar_reembolsos, en_segundo_plano, fallas, forzar, obtener
from kc.correo import mensajes_a
from kc.flujos import ahora_prueba, dia_lima_a_las, fecha, iso
from kc.http import Usuario, describir, esperar_error, esperar_estado, hasta
from kc.simulador import Simulador
from kc.sse import Canal

pytestmark = pytest.mark.fase6


def _correo_cancelacion(u: Usuario) -> list[dict[str, Any]]:
    """Plantilla `funcion_cancelada` (E08 §2). El asunto no esta fijado: se busca "cancel"."""
    correo = str(u.datos["correo"])
    return [m for m in mensajes_a(correo) if "cancel" in ((m.get("Subject") or "") + (m.get("Snippet") or "")).lower()]


def _funcion_de(e: dict[str, Any]) -> str:
    f = e.get("funcion") or {}
    return str(f.get("id") or e.get("funcion_id"))


@pytest.fixture(scope="module")
def cancelada(base: Apoyo) -> SimpleNamespace:
    fid = base.funcion_id("fn_normal")
    compradores = con_pase(base, fid, 4, prefijo="cancela")
    c1 = completada(base, compradores[0], fid, ["A-1", "A-2"])
    c2 = completada(base, compradores[1], fid, ["B-1", "B-2"])
    c3 = completada(base, compradores[2], fid, ["C-1", "C-2"])
    oferta = reventa.publicar_ok(compradores[0], c1["entradas"][0]["id"], c1["entradas"][0]["precio"])
    m = mapa(compradores[3], fid)
    apartado = apartar_ok(compradores[3], fid, ids(m, ["D-1", "D-2"]))

    canal = Canal(compradores[2], f"cuenta:{compradores[2].datos['cuenta_id']}")
    assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
    canal.esperar(lambda n, _d: n == "resincronizar", 10)

    ope = cx.operaciones(base)
    antes = ahora_prueba(base)
    respuesta = cx.cancelar_ok(ope, fid)
    return SimpleNamespace(
        fid=fid, segunda=base.funcion_id("fn_segunda"), compradores=compradores, compras=[c1, c2, c3],
        oferta=oferta, apartado=apartado, canal=canal, respuesta=respuesta, cancelada_en=antes,
    )


# --- CA-RF-OPE-02-1 ----------------------------------------------------------------------------
def test_CA_RF_OPE_02_1_entradas_anuladas_oferta_retirada_apartado_liberado_y_3_opciones(
    base: Apoyo, cancelada: SimpleNamespace
) -> None:
    k = cancelada
    assert k.respuesta.get("compras_afectadas") == 3, k.respuesta
    for u, c in zip(k.compradores[:3], k.compras, strict=True):
        o = cx.esperar_opcion(base, u, c["id"], 30)
        assert o["estado"] == "pendiente" and str(o["funcion_id"]) == k.fid, o
        assert o.get("funcion_sugerida_id") is None, o
        plazo = fecha(o["vence_en"]) - k.cancelada_en
        assert abs(plazo - timedelta(hours=cx.PLAZO_ELECCION_H)) <= timedelta(seconds=120), o
        assert {e["estado"] for e in obtener(u, c["id"])["entradas"]} == {"anulada"}, c["id"]

    assert reventa.mia(k.compradores[0], k.oferta["id"])["estado"] == "retirada"
    ap = esperar_estado(k.compradores[3].get(f"/apartados/{k.apartado['id']}"), 200)
    assert ap.get("apartado", ap)["estado"] != "activo", ap
    assert cx.opciones(k.compradores[3]) == [], "un apartado sin compra no recibe opcion"

    for u in k.compradores[:3]:
        hasta(lambda u=u: cx.notificaciones_cancelada(u), 30, cada_s=1, mensaje=f"notificacion a {u.etiqueta}")
        hasta(lambda u=u: _correo_cancelacion(u), 30, cada_s=1, mensaje=f"correo funcion_cancelada a {u.etiqueta}")


def test_CA_RF_CLI_14_1_funcion_cancelada_llega_a_la_bandeja_y_por_sse(cancelada: SimpleNamespace) -> None:
    try:
        cancelada.canal.esperar(lambda n, _d: n == "notificacion.nueva", 30)
    finally:
        cancelada.canal.cerrar()
    assert cx.notificaciones_cancelada(cancelada.compradores[2])


# --- CA-RF-OPE-02-2: reembolso -------------------------------------------------------------------
def test_CA_RF_OPE_02_2_eligir_reembolso_devuelve_el_100_por_ciento(base: Apoyo, cancelada: SimpleNamespace) -> None:
    u, c = cancelada.compradores[0], cancelada.compras[0]
    o = cx.esperar_opcion(base, u, c["id"])
    elegida = cx.elegir_ok(cx.elegir_reembolso(u, o["id"]))
    assert elegida["estado"] == "reembolso_elegido", elegida
    (r,) = cx.reembolsos(u, c["id"], "cancelacion_funcion")
    assert r["monto"] == c["total"], (r, c["total"])
    final = completar_reembolsos(base, u, c["id"])
    assert final["estado"] == "reembolsada", final
    esperar_error(cx.elegir_reembolso(u, o["id"]), "ESTADO_INVALIDO")  # ya elegida
    assert len(cx.reembolsos(u, c["id"], "cancelacion_funcion")) == 1  # E09 §8: clave 'funcion:<opcion_id>'


# --- CA-RF-OPE-02-2: cambio (primero los errores, despues el cambio) -------------------------------
def test_CA_RF_OPE_02_2_cambio_a_otra_pelicula_o_con_otra_cantidad_da_VALIDACION(
    base: Apoyo, cancelada: SimpleNamespace
) -> None:
    u, c = cancelada.compradores[1], cancelada.compras[1]
    o = cx.esperar_opcion(base, u, c["id"])
    otra = base.funcion(pelicula="kuntur")  # E09 §8: misma pelicula
    esperar_error(cx.elegir_cambio(u, o["id"], str(otra["funcion_id"]), ids(otra, ["F-1", "F-2"])), "VALIDACION")
    m = mapa(u, cancelada.segunda)
    esperar_error(cx.elegir_cambio(u, o["id"], cancelada.segunda, ids(m, ["F-1"])), "VALIDACION")  # 1 ≠ 2
    assert cx.opcion_de(u, c["id"])["estado"] == "pendiente"


def test_CB_60_cambio_a_asientos_ocupados_da_ASIENTO_NO_DISPONIBLE_y_puede_elegir_otros(
    base: Apoyo, cancelada: SimpleNamespace
) -> None:
    u, c = cancelada.compradores[1], cancelada.compras[1]
    o = cx.esperar_opcion(base, u, c["id"])
    (otro,) = con_pase(base, cancelada.segunda, prefijo="ocupa")
    completada(base, otro, cancelada.segunda, ["E-1", "E-2"])
    m = mapa(u, cancelada.segunda)
    esperar_error(cx.elegir_cambio(u, o["id"], cancelada.segunda, ids(m, ["E-1", "E-2"])), "ASIENTO_NO_DISPONIBLE")
    assert cx.opcion_de(u, c["id"])["estado"] == "pendiente"


def test_CA_RF_OPE_02_2_cambio_a_fn_segunda_sin_cobro_y_luego_cancela_con_el_plazo_de_la_destino(
    base: Apoyo, cancelada: SimpleNamespace, sim: Simulador
) -> None:
    u, c = cancelada.compradores[1], cancelada.compras[1]
    o = cx.esperar_opcion(base, u, c["id"])
    cargos_antes = len(sim.cargos_de(c["codigo"]))
    m = mapa(u, cancelada.segunda)
    elegida = cx.elegir_ok(cx.elegir_cambio(u, o["id"], cancelada.segunda, ids(m, ["F-1", "F-2"])))
    assert elegida["estado"] == "cambio_elegido", elegida

    despues = obtener(u, c["id"])
    assert despues["estado"] == "completada", despues
    nuevas = [e for e in despues["entradas"] if e["estado"] == "vigente"]
    assert len(nuevas) == 2 and all(_funcion_de(e) == cancelada.segunda for e in nuevas), despues["entradas"]
    assert sorted(e["precio"] for e in nuevas) == sorted(i["precio"] for i in c["items"]), despues
    assert len(sim.cargos_de(c["codigo"])) == cargos_antes, "el cambio no cobra (S-21)"

    # RN-27 con la funcion destino: fn_segunda empieza el dia D (mas de 2 h) → se acepta.
    r = u.post(f"/compras/{c['id']}/cancelacion")
    cancelada_c = compras.compra_de(r)
    assert r.status_code == 200, describir(r)
    assert {e["estado"] for e in cancelada_c["entradas"] if _funcion_de(e) == cancelada.segunda} == {"anulada"}
    (rr,) = cx.reembolsos(u, c["id"], "cancelacion_cliente")
    assert rr["monto"] == c["total"], rr


# --- CA-RF-OPE-02-4 ----------------------------------------------------------------------------------
def test_CA_RF_OPE_02_4_reprogramar_crea_una_funcion_enlazada_y_la_sugiere(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="reprog")
    c = completada(base, u, fid, ["A-1", "A-2"])
    det = esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)
    nueva_inicio = dia_lima_a_las(fecha(det["inicia_en"]), 1, 15, 0)  # RN-01: entre 11:00 y 23:30
    nueva = cx.reprogramar_ok(cx.operaciones(base), fid, iso(nueva_inicio))
    nueva_id = str(nueva.get("id") or nueva.get("funcion_id"))
    assert nueva_id and nueva_id != fid, nueva
    if "reprogramada_desde_id" in nueva:
        assert str(nueva["reprogramada_desde_id"]) == fid, nueva
    # E07 §4: `GET /funciones/{id}` es [cache 10 s] (Redis y micro-cache del proxy); la
    # lectura de antes de reprogramar puede seguir servida hasta 10 s (duda 253).
    hasta(
        lambda: esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)["estado"] == "cancelada",
        15, cada_s=1, mensaje="la funcion original queda cancelada (cache de 10 s)",
    )
    o = cx.esperar_opcion(base, u, c["id"])
    assert str(o.get("funcion_sugerida_id")) == nueva_id, o


def test_CA_RF_OPE_02_4_cancelar_fn_empezada_da_ESTADO_INVALIDO(base: Apoyo) -> None:
    esperar_error(cx.cancelar(cx.operaciones(base), base.funcion_id("fn_empezada")), "ESTADO_INVALIDO")


# --- E09 §8 (c): regularizacion de una funcion cancelada ------------------------------------------------
def test_E09_8_la_regularizacion_de_una_funcion_cancelada_se_reembolsa_sola(base: Apoyo) -> None:
    """E09 §8 (c): la compra `regularizacion` recibe un reembolso total automatico
    (`cancelacion_funcion`), sin opcion de cambio. Se pago en efectivo: queda
    `pendiente_en_taquilla` (E09 §5.8) y, al pagarlo el cajero, la compra queda `reembolsada`."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    caja = Caja(base)
    try:
        if caja.actual().status_code != 200:
            caja.abrir_ok("200.00")
        venta = caja.vender(fid, ids(fn, ["A-1"]), tipos=["nino"])
        r = caja.regularizar(venta["entradas"][0]["id"])
        reg = compras.compra_de(r)
        assert r.status_code == 201 and reg["origen"] == "regularizacion", describir(r)
        r = caja.pagar_efectivo(reg["id"], reg["total"])
        assert compras.compra_de(r)["estado"] == "completada", describir(r)

        cx.cancelar_ok(cx.operaciones(base), fid)

        def reembolso() -> dict[str, Any] | None:
            cx.procesar(base)
            forzar(base, "procesar_reembolsos")
            rs = [x for x in obtener(caja.u, reg["id"]).get("reembolsos", []) if x.get("motivo") == "cancelacion_funcion"]
            return rs[0] if rs and rs[0].get("estado") == "pendiente_en_taquilla" else None

        rr = hasta(reembolso, 60, cada_s=1, mensaje="reembolso de la regularizacion pendiente en taquilla")
        assert rr["monto"] == reg["total"], rr
        esperar_estado(caja.pagar_reembolso(rr["id"]), 200)
        hasta(lambda: (cx.procesar(base), obtener(caja.u, reg["id"])["estado"] == "reembolsada")[1], 30, cada_s=1,
              mensaje="regularizacion reembolsada")
    finally:
        caja.cerrar_si_hay()


# --- CB-59 ---------------------------------------------------------------------------------------------
def test_CB_59_cancelar_con_pagos_en_curso_termina_reembolsada(base: Apoyo, sim: Simulador) -> None:
    """E09 §8: la compra con el pago en vuelo pasa a `reembolsando` al emitirse; la
    `iniciada` sin intento pasa a `expirada`; el apartado se libera."""
    u, c, _ = compras.nueva(base, ("E-14", "E-15"))
    fid = str(u.datos["funcion"]["funcion_id"])
    fn = u.datos["funcion"]
    (v,) = con_pase(base, fid, prefijo="sin-intento")
    sin_intento = compras.crear_ok(v, apartar_ok(v, fid, ids(fn, ["A-1", "A-2"])))
    (w,) = con_pase(base, fid, prefijo="solo-aparta")
    apartado = apartar_ok(w, fid, ids(fn, ["B-1", "B-2"]))

    fallas(base, {"despues_de_cobrar": "demorar:5000"})
    resultado = en_segundo_plano(lambda: compras.pagar(u, c["id"], timeout=60)[0])
    try:
        hasta(lambda: sim.cargos_de(c["codigo"]), 10, mensaje="cargo creado (la emision esta demorada)")
        cx.cancelar_ok(cx.operaciones(base), fid)
    finally:
        resultado(60)
    final = completar_reembolsos(base, u, c["id"])
    assert all(e["estado"] != "vigente" for e in final.get("entradas", [])), final
    hasta(lambda: (cx.procesar(base), obtener(v, sin_intento["id"])["estado"] == "expirada")[1], 30, cada_s=1,
          mensaje="compra iniciada sin intento → expirada")
    ap = esperar_estado(w.get(f"/apartados/{apartado['id']}"), 200)
    assert ap.get("apartado", ap)["estado"] != "activo", ap
    compras.cuadre_correcto(base)


# --- CA-RF-OPE-02-5 / CB-61 ------------------------------------------------------------------------------
def test_CA_RF_OPE_02_5_interrumpida_a_la_mitad_cada_compra_tiene_1_opcion_y_1_notificacion(
    base: Apoyo, sim: Simulador
) -> None:
    """El punto `outbox_antes_de_marcar` (E09 §5.6) tumba el proceso despues de correr los
    suscriptores de `funcion.cancelada` y antes de marcarlo: el evento se entrega otra vez."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    usuarios = con_pase(base, fid, 3, prefijo="cb61")
    hechas = [completada(base, u, fid, [f"{fila}-1", f"{fila}-2"]) for u, fila in zip(usuarios, "ABC", strict=True)]
    outbox_vacio(base, 30)  # que el punto de falla caiga en `funcion.cancelada` y no en otro evento

    fallas(base, {"outbox_antes_de_marcar": "matar:una_vez"})
    cx.cancelar_ok(cx.operaciones(base), fid)
    for _ in range(3):
        forzar(base, "despachar_outbox")
    compras.esperar_listo()
    for u, c in zip(usuarios, hechas, strict=True):
        cx.esperar_opcion(base, u, c["id"], 60)
    for _ in range(3):
        forzar(base, "despachar_outbox")
    time.sleep(2)  # tiempo real: un ciclo mas del worker (despachar_outbox cada 1 s)

    esperar_error(cx.cancelar(cx.operaciones(base), fid), "ESTADO_INVALIDO")  # repetirla no duplica
    for u, c in zip(usuarios, hechas, strict=True):
        propias = [o for o in cx.opciones(u) if str(o["compra_id"]) == str(c["id"])]
        assert len(propias) == 1, propias
        assert len(cx.notificaciones_cancelada(u)) == 1, cx.notificaciones_cancelada(u)
    base.http.delete("/fallas")


# --- E07 §12 y E07 §6: quien puede --------------------------------------------------------------------------
def test_E10_4_cancelar_y_reprogramar_solo_operaciones_de_la_sede(base: Apoyo) -> None:
    fid = str(base.funcion()["funcion_id"])
    inicio = iso(dia_lima_a_las(ahora_prueba(base), 40, 15))
    for correo in ("cajero.lol@prueba.kuntur", "gerente1@prueba.kuntur", "supervisor.lol@prueba.kuntur",
                   "operaciones.cus@prueba.kuntur"):
        p = base.personal(correo)
        esperar_error(cx.cancelar(p, fid), "SIN_PERMISO")
        esperar_error(cx.reprogramar(p, fid, inicio), "SIN_PERMISO")
    cliente = base.cliente_nuevo("no-ope")
    esperar_error(cx.cancelar(cliente, fid), "SIN_PERMISO")
    assert esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)["estado"] == "en_venta"


def test_E10_3_la_opcion_de_otro_da_NO_ENCONTRADO(base: Apoyo, cancelada: SimpleNamespace) -> None:
    o = cx.esperar_opcion(base, cancelada.compradores[2], cancelada.compras[2]["id"])
    esperar_error(cx.elegir_reembolso(cancelada.compradores[3], o["id"]), "NO_ENCONTRADO")
    assert cx.opcion_de(cancelada.compradores[2], cancelada.compras[2]["id"])["estado"] == "pendiente"


def test_CB_61_cancelar_otra_vez_fn_normal_da_ESTADO_INVALIDO(base: Apoyo, cancelada: SimpleNamespace) -> None:
    esperar_error(cx.cancelar(cx.operaciones(base), cancelada.fid), "ESTADO_INVALIDO")


# --- fila de riesgo de T-041: cancelacion masiva (lenta) --------------------------------------------------------
GRUPOS_FILA = [[1], [2], [3, 4], [5], [6], [7], [8], [9], [10, 11], [12], [13], [14, 15]]  # sin aislar (RN-11)


@pytest.mark.lento
def test_CA_RF_OPE_02_1_cancelacion_masiva_de_108_compras(base: Apoyo) -> None:
    """108 compras en una sala de 150 (filas A a I, 12 compras por fila). E09 §8: lotes de
    100, una transaccion por compra. El diseno no fija el tiempo para una cancelacion
    grande (duda 80): se exige el de CA-RF-OPE-02-1 multiplicado por 4 (120 s)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    usuarios = base.sesiones(cantidad=108, prefijo=f"masiva{int(time.time())}")
    base.pases("general", [str(u.datos["cuenta_id"]) for u in usuarios])
    grupos = [[f"{fila}-{n}" for n in g] for fila in "ABCDEFGHI" for g in GRUPOS_FILA]
    hechas = [completada(base, u, fid, g) for u, g in zip(usuarios, grupos, strict=True)]

    t0 = time.monotonic()
    respuesta = cx.cancelar_ok(cx.operaciones(base), fid)
    assert respuesta.get("compras_afectadas") == 108, respuesta
    faltan = {str(c["id"]): u for u, c in zip(usuarios, hechas, strict=True)}

    def todas() -> bool:
        cx.procesar(base)
        for cid, u in list(faltan.items()):
            if cx.opcion_de(u, cid):
                del faltan[cid]
        return not faltan

    hasta(todas, 120, cada_s=2, mensaje=f"opciones de las 108 compras (faltan {len(faltan)})")
    print(f"108 opciones en {time.monotonic() - t0:.1f} s")
    violadas = [v for v in base.invariantes().get("violaciones", []) if v.get("id") in ("INV-01", "INV-02", "INV-13")]
    assert not violadas, violadas


# --- con el reloj adelantado (al final) ------------------------------------------------------------------------
def test_CA_RF_OPE_02_3_sin_eleccion_a_las_48_h_se_reembolsa_solo(base: Apoyo, cancelada: SimpleNamespace) -> None:
    u, c = cancelada.compradores[2], cancelada.compras[2]
    o = cx.esperar_opcion(base, u, c["id"])
    falta = (fecha(o["vence_en"]) - ahora_prueba(base)).total_seconds()
    base.avanzar(int(falta) + 60)
    esperar_error(cx.elegir_reembolso(u, o["id"]), "FUERA_DE_PLAZO")  # E07 §6
    base.trabajo("resolver_opciones_cancelacion")
    assert cx.opcion_de(u, c["id"])["estado"] == "reembolso_automatico"
    (r,) = cx.reembolsos(u, c["id"], "cancelacion_funcion")
    assert r["monto"] == c["total"], r
    assert completar_reembolsos(base, u, c["id"])["estado"] == "reembolsada"
    base.trabajo("resolver_opciones_cancelacion")  # otra vez: no duplica
    assert len(cx.reembolsos(u, c["id"], "cancelacion_funcion")) == 1


def test_CA_RF_OPE_02_2_tras_un_cambio_el_plazo_de_cancelar_usa_la_funcion_destino(base: Apoyo) -> None:
    """La original empieza en 40 dias; la destino, en la madrugada siguiente (fuera de la
    cartelera: 05:00 de Lima). A 119 min de la destino → `FUERA_DE_PLAZO`, aunque falten
    semanas para la original (`compra.funcion_id`, que no cambia: E09 §8)."""
    ahora = ahora_prueba(base)
    destino_inicio = dia_lima_a_las(ahora, 1, 5, 0)
    if (destino_inicio - ahora) < timedelta(hours=4):
        destino_inicio = dia_lima_a_las(ahora, 2, 5, 0)
    origen = base.funcion(pelicula="andes", sala=1, inicia_en_seg=40 * 86400 + 3600)
    destino = base.funcion(
        pelicula="andes", sala=3, inicia_en_seg=int((destino_inicio - ahora).total_seconds())
    )
    fid, did = str(origen["funcion_id"]), str(destino["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="plazo-destino")
    c = completada(base, u, fid, ["A-1", "A-2"])
    cx.cancelar_ok(cx.operaciones(base), fid)
    o = cx.esperar_opcion(base, u, c["id"])
    cx.elegir_ok(cx.elegir_cambio(u, o["id"], did, ids(destino, ["A-1", "A-2"])))

    inicia = fecha(esperar_estado(Usuario().get(f"/funciones/{did}"), 200)["inicia_en"])
    base.avanzar(int((inicia - timedelta(minutes=119) - ahora_prueba(base)).total_seconds()))
    esperar_error(u.post(f"/compras/{c['id']}/cancelacion"), "FUERA_DE_PLAZO")

