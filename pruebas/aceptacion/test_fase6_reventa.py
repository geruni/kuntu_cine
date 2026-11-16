"""Fase 6, T-040: reventa (E07 §9; E09 §11; E05 §2.5; E14 §6).

Criterios: CA-RF-CLI-15-1 a 6; RN-35; CB-29 con una entrada `en_reventa`; la parte de
reventa de CA-RF-CLI-14-1 (reventa vendida) y de CA-RF-GER-15-2 (`estudiante` no es
revendible); la fila de riesgo de T-040 (nunca dos entradas vivas del mismo asiento,
`entrada_viva_uq` / INV-01) y el cuadre de dinero.

Reloj (V03 §2):
- Sin mover el reloj, primero lo que usa `fn_ingreso` (empieza 10 min despues del
  reinicio): la venta web cierra al inicio y la puerta valida con el reloj real.
- Al final, CA-RF-CLI-15-6 adelanta el reloj hasta despues del inicio de `fn_pronto`
  (90 min) y fuerza `expirar_ofertas_reventa`. El simulador usa el reloj real: los
  pagos de este archivo se hacen antes de mover el reloj.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from kc import compras, reventa
from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import a_la_vez, completada, cuadre_correcto, forzar, obtener
from kc.correo import mensajes_a
from kc.cortesias import GERENTE1, emitir_ok
from kc.flujos import ahora_prueba, fecha
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado, hasta, items
from kc.ingreso import Lector
from kc.simulador import Simulador
from kc.sse import Canal

pytestmark = pytest.mark.fase6

TIPOS_NOTIF_VENDIDA = {"reventa_vendida", "oferta.vendida"}  # plantilla o evento (duda 30)


@pytest.fixture(scope="module")
def rev(base: Apoyo) -> SimpleNamespace:
    """`fn_ingreso` se compra al empezar: la web deja de venderla a los 10 min del reinicio."""
    fid_ingreso = base.funcion_id("fn_ingreso")
    vendedor, compra, (original,) = reventa.vendedor_con_entradas(base, fid_ingreso, ["C-1"], prefijo="vende-puerta")
    lector = Lector(base)
    lector.registrar_ok()
    return SimpleNamespace(
        normal=base.funcion_id("fn_normal"),
        pronto=base.funcion_id("fn_pronto"),
        ingreso=fid_ingreso,
        vendedor_puerta=vendedor,
        compra_puerta=compra,
        original_puerta=original,
        lector=lector,
    )


def _rechazada(res: dict[str, Any], motivo: str) -> None:
    assert res.get("resultado") == "rechazada" and res.get("motivo_rechazo") == motivo, res


def _no_revendible(r: Any, motivo: str) -> None:
    esperar_error(r, "NO_REVENDIBLE")
    datos = r.json().get("datos") or {}
    assert datos.get("motivo") == motivo, f"NO_REVENDIBLE con datos.motivo = {datos.get('motivo')!r}, se esperaba {motivo}{describir(r)}"


# --- CA-RF-CLI-15-3 / CB-53 (fn_ingreso: primero) --------------------------------------------
def test_CA_RF_CLI_15_3_el_vendedor_no_entra_con_su_qr_y_el_comprador_si(base: Apoyo, rev: SimpleNamespace) -> None:
    token_original = rev.original_puerta["token_qr"]
    assert token_original, rev.original_puerta
    oferta = reventa.publicar_ok(rev.vendedor_puerta, rev.original_puerta["id"], rev.original_puerta["precio"])
    _rechazada(rev.lector.validar_ok(token_original, [rev.ingreso]), "ENTRADA_EN_REVENTA")

    comprador = reventa.comprador(base, rev.ingreso, prefijo="compra-puerta")
    final = reventa.comprar_y_pagar(comprador, oferta["id"])
    (nueva,) = final["entradas"]
    assert nueva["estado"] == "vigente" and nueva["token_qr"], nueva
    assert nueva["asiento_etiqueta"] == rev.original_puerta["asiento_etiqueta"], nueva

    _rechazada(rev.lector.validar_ok(token_original, [rev.ingreso]), "ENTRADA_ANULADA")
    assert rev.lector.validar_ok(nueva["token_qr"], [rev.ingreso])["resultado"] == "aceptada"


# --- CA-RF-CLI-15-1 -------------------------------------------------------------------------
def test_CA_RF_CLI_15_1_publicar_a_18_da_comision_1_80_y_neto_16_20(base: Apoyo, rev: SimpleNamespace) -> None:
    vendedor, compra, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["A-1"])
    assert e["tipo_entrada"] == "adulto" and e["precio"] == "18.00", e  # V03 §3.4: fn_normal, precio base
    r = reventa.publicar(vendedor, e["id"], "18.00")
    oferta = reventa._oferta(esperar_estado(r, 201))
    assert (oferta["precio"], oferta["comision"], oferta["neto"]) == ("18.00", "1.80", "16.20"), oferta
    assert oferta["estado"] == "publicada" and str(oferta["entrada_id"]) == str(e["id"]), oferta

    ahora = reventa.entrada_de(vendedor, compra["id"], e["id"])
    assert ahora["estado"] == "en_reventa" and ahora["token_qr"] is None, ahora  # RN-33, E07 §7
    assert str(oferta["id"]) in {str(o["id"]) for o in reventa.mias(vendedor)}
    otro = reventa.comprador(base, rev.normal, prefijo="mira")
    assert str(oferta["id"]) in reventa.ids_de_funcion(otro, rev.normal)


# --- CA-RF-CLI-15-2, RN-35 y CA-RF-CLI-14-1 (una sola venta) ----------------------------------
@pytest.fixture(scope="module")
def venta(base: Apoyo, rev: SimpleNamespace) -> SimpleNamespace:
    """Venta completa en `fn_normal` a 18,00, con el canal `cuenta:<vendedor>` abierto
    desde antes de la compra (CA-RF-CLI-14-1)."""
    vendedor, compra, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["A-15"], prefijo="vende-normal")
    canal = Canal(vendedor, f"cuenta:{vendedor.datos['cuenta_id']}")
    assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
    canal.esperar(lambda n, _d: n == "resincronizar", 10)
    oferta = reventa.publicar_ok(vendedor, e["id"], "18.00")
    comprador = reventa.comprador(base, rev.normal, prefijo="compra-normal")
    compra_rev = reventa.comprar_ok(comprador, oferta["id"])
    r, _ = compras.pagar(comprador, compra_rev["id"])
    pagada = compras.compra_de(r)
    assert r.status_code == 200 and pagada["estado"] == "completada", describir(r)
    return SimpleNamespace(
        vendedor=vendedor, compra=compra, original=e, oferta=oferta, comprador=comprador,
        compra_reventa=compra_rev, pagada=pagada, canal=canal,
    )


def test_CA_RF_CLI_15_2_compra_de_la_oferta_y_pago_al_vendedor(base: Apoyo, venta: SimpleNamespace, sim: Simulador) -> None:
    v = venta
    assert v.compra_reventa["origen"] == "reventa" and v.compra_reventa["total"] == "18.00", v.compra_reventa
    vence, creada = fecha(v.compra_reventa["vence_en"]), ahora_prueba(base)
    assert 0 < (vence - creada).total_seconds() <= 480 + 5, v.compra_reventa  # E07 §9: ahora + apartado_duracion_seg

    oferta = reventa.mia(v.vendedor, v.oferta["id"])
    assert oferta["estado"] == "vendida", oferta
    assert reventa.entrada_de(v.vendedor, v.compra["id"], v.original["id"])["estado"] == "anulada"
    (nueva,) = v.pagada["entradas"]
    assert nueva["estado"] == "vigente" and nueva["asiento_etiqueta"] == "A-15" and nueva["token_qr"], nueva
    assert nueva["tipo_entrada"] == "adulto" and nueva["precio"] == "18.00", nueva  # E09 §11.3

    pagos = reventa.pago_al_vendedor(v.vendedor, v.compra["id"])
    assert len(pagos) == 1 and pagos[0]["monto"] == "16.20", pagos
    reventa.esperar_pago_al_vendedor(base, v.vendedor, v.compra["id"])
    assert obtener(v.vendedor, v.compra["id"])["estado"] == "completada"  # 7.3: nunca `reembolsada`

    # En el simulador: el cargo del comprador es el precio y el reembolso va al cargo del vendedor.
    (cargo_comprador,) = [c for c in sim.cargos_de(v.pagada["codigo"]) if c.get("estado") == "aprobado"]
    assert cargo_comprador["monto_centimos"] == 1800, cargo_comprador
    cargos_vendedor = [c for c in sim.cargos_de(v.compra["codigo"]) if c.get("estado") == "aprobado"]
    reembolsos = sim.reembolsos_de_cargos(cargos_vendedor)
    assert [r["monto_centimos"] for r in reembolsos] == [1620], reembolsos


def test_RN_35_boleta_al_comprador_y_nota_de_credito_al_vendedor(base: Apoyo, venta: SimpleNamespace) -> None:
    v = venta
    boleta = reventa.esperar_comprobante(base, v.comprador, v.pagada["id"], "boleta")
    assert boleta["total"] == "18.00", boleta
    reventa.esperar_pago_al_vendedor(base, v.vendedor, v.compra["id"])
    nota = reventa.esperar_comprobante(base, v.vendedor, v.compra["id"], "nota_credito")
    assert nota["total"] == "16.20", nota
    original = next(c for c in reventa.comprobantes(v.vendedor, v.compra["id"]) if c["tipo"] in ("boleta", "factura"))
    detalle = reventa.comprobante(v.vendedor, nota["id"])
    assert reventa.afectado_id(detalle) == str(original["id"]), f"la nota de credito no afecta la boleta original: {detalle}"


def test_CA_RF_CLI_14_1_reventa_vendida_llega_al_vendedor(venta: SimpleNamespace) -> None:
    """E08 §2: bandeja + correo `reventa_vendida` al vendedor y `notificacion.nueva` por SSE."""
    v = venta
    try:
        v.canal.esperar(lambda n, _d: n == "notificacion.nueva", 30)
    finally:
        v.canal.cerrar()

    def vendida() -> list[dict[str, Any]]:
        cuerpo = esperar_estado(v.vendedor.get("/yo/notificaciones"), 200)
        return [n for n in items(cuerpo) if n.get("tipo") in TIPOS_NOTIF_VENDIDA]

    hasta(vendida, 30, cada_s=1, mensaje="notificacion de reventa vendida en la bandeja del vendedor")
    correo = str(v.vendedor.datos["correo"])
    hasta(lambda: [m for m in mensajes_a(correo) if "vend" in (m.get("Subject") or "").lower()], 30, cada_s=1,
          mensaje="correo reventa_vendida al vendedor")


# --- CA-RF-CLI-15-4 / CB-55 ---------------------------------------------------------------------
def test_CA_RF_CLI_15_4_una_tarifa_nino_no_es_revendible(base: Apoyo, rev: SimpleNamespace) -> None:
    vendedor, _, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["B-1"], tipos=["nino"])
    _no_revendible(reventa.publicar(vendedor, e["id"], e["precio"]), "tipo_entrada")


def test_CA_RF_CLI_15_4_por_mas_de_lo_pagado_no_es_revendible(base: Apoyo, rev: SimpleNamespace) -> None:
    vendedor, _, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["B-15"])
    _no_revendible(reventa.publicar(vendedor, e["id"], "18.50"), "precio_mayor_al_pagado")
    reventa.publicar_ok(vendedor, e["id"], "18.00")  # control: al precio pagado si


def test_CA_RF_CLI_15_4_la_quinta_oferta_en_la_funcion_no_es_revendible(base: Apoyo, rev: SimpleNamespace) -> None:
    vendedor, _, es = reventa.vendedor_con_entradas(base, rev.normal, ["C-5", "C-6", "C-7", "C-8", "C-9"])
    for e in es[:4]:
        reventa.publicar_ok(vendedor, e["id"], e["precio"])
    _no_revendible(reventa.publicar(vendedor, es[4]["id"], es[4]["precio"]), "maximo_ofertas")


def test_CA_RF_CLI_15_4_una_cortesia_no_es_revendible(base: Apoyo, rev: SimpleNamespace) -> None:
    """La cortesia va a un correo con cuenta (duda 78: el diseno no dice de quien es una
    cortesia; si el sistema respondiera `NO_ENCONTRADO`, el criterio no se puede cumplir)."""
    (cliente,) = con_pase(base, rev.normal, prefijo="cortesia-rev")
    ger = base.personal(GERENTE1)
    (a,) = [str(x["id"]) for x in _asientos(cliente, rev.normal, ["D-1"])]
    c = emitir_ok(ger, "Invitacion a un medio local", [(rev.normal, [a])], destinatario=str(cliente.datos["correo"]))
    (e,) = c["entradas"]
    assert e.get("es_cortesia") is True and e.get("revendible") in (False, None), e
    _no_revendible(reventa.publicar(cliente, e["id"], "1.00"), "cortesia")


def test_CA_RF_GER_15_2_una_entrada_estudiante_no_es_revendible(base: Apoyo, rev: SimpleNamespace) -> None:
    """Parte de CA-RF-GER-15-2 que esperaba T-040. Crea el tipo `estudiante` (RF-GER-15)."""
    ger = base.personal(GERENTE1)
    r = ger.post("/admin/tipos-entrada", json={
        "codigo": "estudiante", "abreviatura": "ES", "nombre": "Estudiante",
        "descuento_pct": _pct_como(ger, "20"), "documento_texto": "Carne universitario vigente",
    })
    assert r.status_code == 201 or codigo(r) == "VALIDACION", describir(r)  # VALIDACION: ya existe en este reinicio
    (vendedor,) = con_pase(base, rev.normal, prefijo="estudiante")

    def comprar() -> dict[str, Any] | None:
        # Los tipos nuevos pueden tardar lo que dura la cache de parametros (duda 4).
        try:
            return completada(base, vendedor, rev.normal, ["D-15"], tipos=["estudiante"])
        except AssertionError:
            return None

    compra = hasta(comprar, 20, cada_s=2, mensaje="compra con el tipo estudiante")
    (e,) = compra["entradas"]
    assert e["tipo_entrada"] == "estudiante", e
    _no_revendible(reventa.publicar(vendedor, e["id"], e["precio"]), "tipo_entrada")


# --- CA-RF-CLI-15-5 / CB-51 y CB-52 --------------------------------------------------------------
def test_CA_RF_CLI_15_5_dos_compradores_a_la_vez_gana_uno_y_no_se_puede_retirar(
    base: Apoyo, rev: SimpleNamespace
) -> None:
    vendedor, _, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["E-1"])
    oferta = reventa.publicar_ok(vendedor, e["id"], "18.00")
    uno = reventa.comprador(base, rev.normal, prefijo="carrera-a")
    dos = reventa.comprador(base, rev.normal, prefijo="carrera-b")
    rs = a_la_vez([lambda: reventa.comprar(uno, oferta["id"]), lambda: reventa.comprar(dos, oferta["id"])])
    errores = [x for x in rs if isinstance(x, Exception)]
    assert not errores, errores
    estados = sorted(r.status_code for r in rs)
    assert estados == [201, 409], [describir(r) for r in rs]
    perdedor = next(r for r in rs if r.status_code != 201)
    esperar_error(perdedor, "OFERTA_NO_DISPONIBLE")

    # Con reserva vigente: no aparece en la lista de la funcion y el vendedor no la retira.
    assert str(oferta["id"]) not in reventa.ids_de_funcion(uno, rev.normal)
    esperar_error(reventa.retirar(vendedor, oferta["id"]), "OFERTA_NO_DISPONIBLE")

    # El ganador paga: la prueba no deja compras `iniciada` (RN-23).
    ganador, r_ganador = (uno, rs[0]) if rs[0].status_code == 201 else (dos, rs[1])
    r, _ = compras.pagar(ganador, compras.compra_de(r_ganador)["id"])
    assert compras.compra_de(r)["estado"] == "completada", describir(r)


# --- RN-33: retirar ----------------------------------------------------------------------------
def test_RN_33_retirar_la_oferta_devuelve_la_entrada_vigente(base: Apoyo, rev: SimpleNamespace) -> None:
    vendedor, compra, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["E-15"])
    oferta = reventa.publicar_ok(vendedor, e["id"], "15.00")
    otro = reventa.comprador(base, rev.normal, prefijo="ajeno")
    esperar_error(reventa.retirar(otro, oferta["id"]), "NO_ENCONTRADO")  # E10 §3 regla 3

    retirada = reventa._oferta(esperar_estado(reventa.retirar(vendedor, oferta["id"]), 200))
    assert retirada["estado"] == "retirada", retirada
    ahora = reventa.entrada_de(vendedor, compra["id"], e["id"])
    assert ahora["estado"] == "vigente" and ahora["token_qr"], ahora
    assert str(oferta["id"]) not in reventa.ids_de_funcion(otro, rev.normal)
    esperar_error(reventa.retirar(vendedor, oferta["id"]), "ESTADO_INVALIDO")
    esperar_error(reventa.comprar(otro, oferta["id"]), "OFERTA_NO_DISPONIBLE")


# --- CB-29 con una entrada en reventa ---------------------------------------------------------------
def test_CB_29_cancelar_una_compra_con_una_entrada_en_reventa_da_ESTADO_INVALIDO(
    base: Apoyo, rev: SimpleNamespace
) -> None:
    """E09 §7: "alguna entrada de la compra esta `en_reventa` → ESTADO_INVALIDO (retire la
    oferta primero)". Pendiente de la fase 3: necesitaba T-040."""
    vendedor, compra, (e1, _e2) = reventa.vendedor_con_entradas(base, rev.normal, ["G-1", "G-2"])
    oferta = reventa.publicar_ok(vendedor, e1["id"], e1["precio"])
    esperar_error(vendedor.post(f"/compras/{compra['id']}/cancelacion"), "ESTADO_INVALIDO")
    esperar_estado(reventa.retirar(vendedor, oferta["id"]), 200)
    cancelada = esperar_estado(vendedor.post(f"/compras/{compra['id']}/cancelacion"), 200)
    cancelada = cancelada.get("compra", cancelada)
    assert {e["estado"] for e in cancelada["entradas"]} == {"anulada"}, cancelada["entradas"]


# --- E07 §9: quien puede ----------------------------------------------------------------------------
def test_E07_9_comprar_sin_pase_da_PASE_REQUERIDO(base: Apoyo, rev: SimpleNamespace) -> None:
    vendedor, _, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["H-1"])
    oferta = reventa.publicar_ok(vendedor, e["id"], e["precio"])
    esperar_error(reventa.comprar(base.cliente_nuevo("sin-pase"), oferta["id"]), "PASE_REQUERIDO")


def test_E07_9_el_vendedor_no_compra_su_oferta_y_nadie_publica_una_entrada_ajena(
    base: Apoyo, rev: SimpleNamespace
) -> None:
    vendedor, _, (e,) = reventa.vendedor_con_entradas(base, rev.normal, ["H-15"])
    otro = reventa.comprador(base, rev.normal, prefijo="ajeno")
    esperar_error(reventa.publicar(otro, e["id"], e["precio"]), "NO_ENCONTRADO")  # E10 §3 regla 3
    esperar_error(reventa.publicar(Usuario(etiqueta="anonimo"), e["id"], e["precio"]), "NO_AUTENTICADO")
    oferta = reventa.publicar_ok(vendedor, e["id"], e["precio"])
    r = reventa.comprar(vendedor, oferta["id"])
    # E07 §9 "cliente (no el vendedor)" no fija el codigo (duda 77).
    assert r.status_code != 201 and codigo(r) in {"VALIDACION", "OFERTA_NO_DISPONIBLE", "SIN_PERMISO"}, describir(r)
    assert str(oferta["id"]) not in {str(o["id"]) for o in reventa.mias(otro)}
    esperar_error(reventa.comprar(otro, "00000000-0000-4000-8000-000000000000"), "NO_ENCONTRADO")


# --- fila de riesgo de T-040, INV-13 y cuadre (antes de mover el reloj) ------------------------------
def test_T040_nunca_dos_entradas_vivas_del_mismo_asiento_y_el_dinero_cuadra(base: Apoyo) -> None:
    """`entrada_viva_uq` (INV-01): la original se anula antes de emitir la nueva. INV-02 e
    INV-13 sobre todas las reventas de este archivo; cuadre de V03 §5.2."""
    forzar(base, "procesar_reembolsos")
    forzar(base, "despachar_outbox")
    cuerpo = base.invariantes()
    violadas = [v for v in cuerpo.get("violaciones", []) if v.get("id") in ("INV-01", "INV-02", "INV-06", "INV-07", "INV-13")]
    assert not violadas, violadas
    cuadre_correcto(base)


# --- CA-RF-CLI-15-6 / CB-54 (mueve el reloj: al final) -------------------------------------------------
def test_CA_RF_CLI_15_6_al_iniciar_la_funcion_la_oferta_expira_y_la_entrada_vuelve(
    base: Apoyo, rev: SimpleNamespace
) -> None:
    """Tambien la parte "una entrada de `fn_empezada`" de CA-RF-CLI-15-4: `fn_empezada` solo
    la vende la taquilla (sin cuenta), asi que se usa `fn_pronto` despues de su inicio
    (duda 76)."""
    vendedor, compra, (e1, e2) = reventa.vendedor_con_entradas(base, rev.pronto, ["A-1", "A-2"])
    oferta = reventa.publicar_ok(vendedor, e1["id"], e1["precio"])

    inicia = fecha(esperar_estado(Usuario().get(f"/funciones/{rev.pronto}"), 200)["inicia_en"])
    base.avanzar(int((inicia - ahora_prueba(base)).total_seconds()) + 60)
    base.trabajo("expirar_ofertas_reventa")

    assert reventa.mia(vendedor, oferta["id"])["estado"] == "expirada"
    ahora = reventa.entrada_de(vendedor, compra["id"], e1["id"])
    assert ahora["estado"] == "vigente" and ahora["token_qr"], ahora  # CB-54: el vendedor puede ingresar
    _no_revendible(reventa.publicar(vendedor, e2["id"], e2["precio"]), "funcion_iniciada")

    cuerpo = base.invariantes()
    violadas = [v for v in cuerpo.get("violaciones", []) if v.get("id") in ("INV-01", "INV-02", "INV-13")]
    assert not violadas, violadas


# --- utilidades ---------------------------------------------------------------------------------------
def _asientos(u: Usuario, fid: str, etiquetas: list[str]) -> list[dict[str, Any]]:
    m = esperar_estado(u.get(f"/funciones/{fid}/mapa"), 200)
    por = {a["etiqueta"]: a for a in m["asientos"]}
    return [por[e] for e in etiquetas]


def _pct_como(ger: Usuario, valor: str) -> Any:
    """E07 no fija si `descuento_pct` es texto o numero: se imita lo que da el GET."""
    tipos = items(esperar_estado(ger.get("/admin/tipos-entrada"), 200))
    ejemplo = next(t for t in tipos if t["codigo"] == "nino")["descuento_pct"]
    return f"{int(valor)}.00" if isinstance(ejemplo, str) else int(valor)

