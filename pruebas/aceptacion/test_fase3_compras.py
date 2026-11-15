"""Fase 3, T-022 y T-023: crear la compra, pagarla, emitir entradas con QR.

Criterios: CA-RF-CLI-07-1; CA-RF-CLI-26-1, 26-2 (RUC y silla de ruedas; la
parte de DNI esta en `test_fase3_limites.py`); CA-RF-CLI-09-1; CA-RF-CLI-11-1;
CA-RNF-COM-02-1 (parte API); fila 7.3 de V02 §11.

Cada prueba usa una funcion propia (`Apoyo.funcion`) salvo CA-RF-CLI-26-1, que
pide `fn_normal` porque fija sus precios (V03 §3.4).
"""

from __future__ import annotations

from typing import Any

import pytest

from kc import config
from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, estados, ids, mapa, por_etiqueta
from kc.compras import (
    centimos,
    completada,
    compra_de,
    crear,
    crear_ok,
    nueva,
    obtener,
    pagar,
    ruc_con_dv_errado,
    ruc_valido,
)
from kc.flujos import fecha
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado, items
from kc.qr import CLAVES_CARGA, carga, firma_valida
from kc.simulador import TARJETA_APROBADA, TARJETA_FRAUDE, YAPE_APROBADO, Simulador

pytestmark = pytest.mark.fase3


def _verificar_completada(sim: Simulador, c: dict[str, Any], etiquetas: list[str]) -> None:
    assert c["estado"] == "completada", c
    assert len(c["entradas"]) == len(c["items"]) == len(etiquetas), c
    assert {e["asiento_etiqueta"] for e in c["entradas"]} == set(etiquetas)
    for e in c["entradas"]:
        assert e["estado"] == "vigente" and e["token_qr"], e
    assert len(sim.cargos_de(c["codigo"])) == 1, sim.cargos_de(c["codigo"])


# --- CA-RF-CLI-07-1 --------------------------------------------------------------
def test_CA_RF_CLI_07_1_pagar_con_yape_completa_la_compra(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("E-1", "E-2"))
    r, _ = pagar(u, c["id"], "yape", YAPE_APROBADO, sim=sim)
    pagada = compra_de(esperar_estado_ok(r, 200))
    _verificar_completada(sim, pagada, ["E-1", "E-2"])
    _vendidos_para_otro(base, u, ["E-1", "E-2"])


def test_CA_RF_CLI_07_1_pagar_con_tarjeta_completa_la_compra(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("F-1", "F-2"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_APROBADA, sim=sim)
    pagada = compra_de(esperar_estado_ok(r, 200))
    _verificar_completada(sim, pagada, ["F-1", "F-2"])
    assert pagada["pago"]["medio"] == "tarjeta" and pagada["pago"]["estado"] == "aprobado", pagada["pago"]


def _vendidos_para_otro(apoyo: Apoyo, comprador: Usuario, etiquetas: list[str]) -> None:
    """El mapa se mira con OTRO cliente con pase: al completarse la compra se
    consume el pase del comprador (S-40, E09 §5.3 `fila.liberar_cupo`) y su
    mapa responde, con razon, `PASE_REQUERIDO` (duda 36)."""
    fid = str(comprador.datos["funcion"]["funcion_id"])
    (otro,) = con_pase(apoyo, fid, prefijo="mira")
    assert estados(otro, fid, etiquetas) == {e: "vendido" for e in etiquetas}


def esperar_estado_ok(r: Any, estado: int) -> Any:
    esperar_estado(r, estado)
    return r


# --- CA-RF-CLI-26-1 --------------------------------------------------------------
def test_CA_RF_CLI_26_1_el_total_es_la_suma_de_precios_por_tipo(base: Apoyo) -> None:
    fid = base.funcion_id("fn_normal")
    (u,) = con_pase(base, fid)
    fn_mapa = mapa(u, fid)
    # B-5..B-7: mitad izquierda del segmento central; no deja ningun asiento solo.
    ap = apartar_ok(u, fid, ids(fn_mapa, ["B-5", "B-6", "B-7"]))
    tipos = ["adulto", "nino", "adulto_mayor"]
    c = crear_ok(u, ap, tipos)

    esperados = [a["precios_por_tipo"][t] for a, t in zip(ap["asientos"], tipos, strict=True)]
    assert esperados == ["18.00", "12.50", "12.50"], f"precios de fn_normal (V03 §3.4): {esperados}"
    assert c["total"] == "43.00", c
    assert centimos(c["total"]) == sum(centimos(p) for p in esperados)
    por_asiento = {i["asiento_id"]: i for i in c["items"]}
    for a, t in zip(ap["asientos"], tipos, strict=True):
        assert por_asiento[a["asiento_id"]]["tipo_entrada"] == t
        assert por_asiento[a["asiento_id"]]["precio"] == a["precios_por_tipo"][t]


def test_CA_RF_CLI_26_1_el_cliente_no_puede_enviar_precios(base: Apoyo) -> None:
    """E07 §6.2 y V01 §6 (manipulacion de precio): un campo `precio` es desconocido."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["C-1"]))
    cuerpo = {
        "apartado_id": ap["id"],
        "items": [{"asiento_id": ap["asientos"][0]["asiento_id"], "tipo_entrada": "adulto", "precio": "1.00"}],
        "comprobante": {"tipo": "boleta", "dni": None},
        "correo_entrega": None,
    }
    esperar_error(u.post("/compras", json=cuerpo), "VALIDACION")


# --- CA-RF-CLI-26-2 --------------------------------------------------------------
@pytest.mark.parametrize(
    "ruc",
    [pytest.param("2012345678", id="10_digitos"), pytest.param(ruc_con_dv_errado(), id="digito_verificador")],
)
def test_CA_RF_CLI_26_2_factura_con_ruc_invalido_es_validacion(base: Apoyo, ruc: str) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["D-1"]))
    r = crear(u, ap, comprobante={"tipo": "factura", "ruc": ruc, "razon_social": "Empresa de Prueba S.A.C."})
    esperar_error(r, "VALIDACION")
    # Con un RUC valido la misma compra se crea (control: el rechazo era por el RUC).
    crear_ok(u, ap, comprobante={"tipo": "factura", "ruc": ruc_valido(), "razon_social": "Empresa de Prueba S.A.C."})


def test_CA_RF_CLI_26_2_silla_de_ruedas_con_tipo_adulto_es_restringido(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["J-15", "J-14"]))  # silla de ruedas y su acompanante (V03 §3.2)
    tipos = ["adulto" for _ in ap["asientos"]]
    esperar_error(crear(u, ap, tipos), "ASIENTO_RESTRINGIDO")
    silla = next(a for a in ap["asientos"] if a["etiqueta"] == "J-15")
    assert silla["tipos_permitidos"] == ["discapacidad"], silla


# --- CA-RF-CLI-09-1 --------------------------------------------------------------
def test_CA_RF_CLI_09_1_token_qr_con_formato_y_firma_que_verifica(base: Apoyo, publico: Usuario) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["G-1"])
    entrada = c["entradas"][0]
    token = entrada["token_qr"]
    assert entrada["estado"] == "vigente" and token, entrada

    llaves = esperar_estado(publico.get("/entradas/llaves-publicas"), 200)["llaves"]
    _, kid, _, _ = token.split(".")
    llave = next((ll for ll in llaves if ll["kid"] == kid), None)
    assert llave is not None, f"kid {kid} no esta en {[ll['kid'] for ll in llaves]}"
    assert llave["algoritmo"] == "Ed25519", llave
    assert firma_valida(token, llave["clave_publica"]), "la firma no verifica con la llave publica"

    datos, crudo = carga(token)
    assert list(datos) == CLAVES_CARGA, f"claves u orden distintos de E09 §9.1: {list(datos)}"
    assert " " not in crudo, "la carga debe ser JSON compacto"
    detalle = esperar_estado(publico.get(f"/funciones/{fid}"), 200)
    assert datos["e"] == entrada["id"] and datos["f"] == fid, datos
    assert datos["s"] == "LOL" and datos["a"] == "G-1" and datos["t"] == "AD", datos
    assert datos["d"] == 0, f"adulto y pelicula M14: sin banderas ({datos['d']})"
    if "numero" in (detalle.get("sala") or {}):
        assert datos["l"] == detalle["sala"]["numero"], (datos, detalle["sala"])
    assert datos["i"] == int(fecha(detalle["inicia_en"]).timestamp()), (datos, detalle["inicia_en"])
    assert abs(datos["m"] - int(fecha(entrada["emitida_en"]).timestamp())) <= 1, (datos, entrada["emitida_en"])

    # Carga alterada con la firma original: no verifica (la otra mitad es CA-RF-CLI-09-2, T-032).
    otro = dict(datos, a="A-1")
    import base64
    import json

    carga_alterada = base64.urlsafe_b64encode(json.dumps(otro, separators=(",", ":")).encode()).rstrip(b"=").decode()
    p = token.split(".")
    assert not firma_valida(".".join([p[0], p[1], carga_alterada, p[3]]), llave["clave_publica"])


def test_CA_RF_CLI_09_1_llaves_publicas_es_publica_y_con_cache(publico: Usuario) -> None:
    r = publico.get("/entradas/llaves-publicas")
    cuerpo = esperar_estado(r, 200)
    assert cuerpo["llaves"], cuerpo
    assert "max-age=300" in r.headers.get("Cache-Control", ""), r.headers.get("Cache-Control")  # E07 §7


# --- CA-RF-CLI-11-1 --------------------------------------------------------------
def test_CA_RF_CLI_11_1_mis_entradas_y_mi_historial_solo_traen_lo_propio(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base, fid, 2)
    c1 = completada(base, a, fid, ["H-1", "H-2"])
    c2 = completada(base, a, fid, ["H-5"])
    cb = completada(base, b, fid, ["I-1"])

    entradas_a = items(esperar_estado(a.get("/yo/entradas"), 200))
    ids_a = {e["id"] for e in entradas_a}
    esperadas = {e["id"] for e in c1["entradas"] + c2["entradas"]}
    assert ids_a == esperadas, f"/yo/entradas de A: {ids_a} (esperadas {esperadas})"
    assert not ids_a & {e["id"] for e in cb["entradas"]}

    compras_a = {c["id"] for c in items(esperar_estado(a.get("/yo/compras"), 200))}
    assert {c1["id"], c2["id"]} <= compras_a and cb["id"] not in compras_a, compras_a
    # La compra ajena no existe para A (V01 §6, recursos ajenos).
    esperar_error(a.get(f"/compras/{cb['id']}"), "NO_ENCONTRADO")
    esperar_error(a.get(f"/entradas/{cb['entradas'][0]['id']}"), "NO_ENCONTRADO")


# --- CA-RNF-COM-02-1 (parte API) -------------------------------------------------
def test_CA_RNF_COM_02_1_con_la_pasarela_simulada_se_completa_una_compra(base: Apoyo, sim: Simulador) -> None:
    """La parte `Doc` (prueba de contrato del puerto e `import-linter`) vive en
    `servidor/`, que la verificadora no abre: queda para revision manual."""
    assert (config.variable("KC_PASARELA") or "simulada") == "simulada"
    u, c, _ = nueva(base, ("E-9",))
    r, _ = pagar(u, c["id"], sim=sim)
    assert compra_de(esperar_estado_ok(r, 200))["estado"] == "completada"


# --- 7.3 de V02 §11: transiciones no listadas -----------------------------------------
def test_7_3_pagar_una_compra_completada_con_otra_clave_es_estado_invalido(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("C-9",))
    r, _ = pagar(u, c["id"], sim=sim)
    esperar_estado(r, 200)
    r2, _ = pagar(u, c["id"], sim=sim)
    esperar_error(r2, "ESTADO_INVALIDO")
    assert len(sim.cargos_de(c["codigo"])) == 1


def test_7_3_pagar_una_compra_expirada_es_estado_invalido(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("D-9",))
    base.avanzar(481)
    base.trabajo("expirar_apartados")
    assert obtener(u, c["id"])["estado"] == "expirada"
    r, _ = pagar(u, c["id"], sim=sim)
    esperar_error(r, "ESTADO_INVALIDO")
    assert sim.cargos_de(c["codigo"]) == []


def test_7_3_pagar_una_compra_fallida_es_estado_invalido(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("E-1", "E-2"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_FRAUDE, sim=sim)  # no reintentable → fallida (S-10)
    esperar_error(r, "PAGO_RECHAZADO")
    assert r.json()["datos"]["compra_estado"] == "fallida", describir(r)
    assert obtener(u, c["id"])["estado"] == "fallida"
    r2, _ = pagar(u, c["id"], sim=sim)
    esperar_error(r2, "ESTADO_INVALIDO")


def test_7_3_pagar_una_compra_reembolsada_es_estado_invalido(base: Apoyo, sim: Simulador) -> None:
    """Espera T-025 (cancelacion y `procesar_reembolsos`)."""
    from kc.compras import completar_reembolsos

    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["F-9"])
    esperar_estado(u.post(f"/compras/{c['id']}/cancelacion"), 200)
    completar_reembolsos(base, u, c["id"])
    r, _ = pagar(u, c["id"], sim=sim)
    esperar_error(r, "ESTADO_INVALIDO")


def test_7_3_crear_otra_compra_sobre_el_mismo_apartado_es_estado_invalido(base: Apoyo) -> None:
    """E07 §6: `ESTADO_INVALIDO` (el apartado ya tiene compra)."""
    u, _c, ap = nueva(base, ("G-9",))
    esperar_error(crear(u, ap), "ESTADO_INVALIDO")


def test_E07_6_2_sin_idempotency_key_el_pago_se_rechaza(base: Apoyo, sim: Simulador) -> None:
    """E07 §1: los `POST` [idem] exigen la cabecera. E07 no fija el codigo:
    se acepta `VALIDACION` (duda 27)."""
    u, c, _ = nueva(base, ("H-9",))
    token = sim.tokenizar("yape", YAPE_APROBADO)
    r = u.post(f"/compras/{c['id']}/pagos", json={"medio": "yape", "token": token})
    assert r.status_code >= 400, describir(r)
    assert codigo(r) == "VALIDACION", describir(r)
    assert sim.cargos_de(c["codigo"]) == []


def test_E07_6_3_efectivo_fuera_de_taquilla_es_validacion(base: Apoyo) -> None:
    u, c, _ = nueva(base, ("I-9",))
    r = u.post(
        f"/compras/{c['id']}/pagos",
        json={"medio": "efectivo", "monto_recibido": "50.00"},
        headers={"Idempotency-Key": "0193a5b2-0000-7000-8000-000000000001"},
    )
    esperar_error(r, "VALIDACION")


def test_V01_6_compra_y_pago_ajenos_no_existen(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("A-1",))
    otro = base.cliente_nuevo("ajeno")
    esperar_error(otro.get(f"/compras/{c['id']}"), "NO_ENCONTRADO")
    r, _ = pagar(otro, c["id"], sim=sim)
    esperar_error(r, "NO_ENCONTRADO")
    assert obtener(u, c["id"])["estado"] == "iniciada"


def test_CA_RF_CLI_07_1_el_mapa_muestra_vendido_y_la_entrada_su_precio(base: Apoyo, sim: Simulador) -> None:
    u, c, ap = nueva(base, ("B-1", "B-2"), tipos=["adulto", "nino"])
    r, _ = pagar(u, c["id"], sim=sim)
    pagada = compra_de(esperar_estado_ok(r, 200))
    precios = {a["asiento_id"]: a["precios_por_tipo"] for a in ap["asientos"]}
    for e in pagada["entradas"]:
        item = next(i for i in pagada["items"] if i["etiqueta"] == e["asiento_etiqueta"])
        assert e["precio"] == precios[item["asiento_id"]][e["tipo_entrada"]], e
    _vendidos_para_otro(base, u, ["B-1", "B-2"])


# --- E08 §3: canal `compra:<id>` --------------------------------------------------
def test_E08_3_canal_de_la_compra_avisa_compra_actualizada(base: Apoyo, sim: Simulador) -> None:
    from kc.sse import Canal

    u, c, _ = nueva(base, ("J-5",))
    canal = Canal(u, f"compra:{c['id']}")
    try:
        assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
        canal.esperar(lambda n, _d: n == "resincronizar", 10)
        r, _ = pagar(u, c["id"], sim=sim)
        esperar_estado(r, 200)
        _, _, datos = canal.esperar(
            lambda n, d: n == "compra.actualizada" and d.get("estado") == "completada", 5
        )
    finally:
        canal.cerrar()
    assert datos["compra_id"] == c["id"] and datos["canal"] == f"compra:{c['id']}", datos


def test_E08_3_canal_de_una_compra_ajena_es_no_encontrado(base: Apoyo) -> None:
    from kc.sse import Canal

    _u, c, _ = nueva(base, ("J-9",))
    otro = base.cliente_nuevo("ajeno")
    canal = Canal(otro, f"compra:{c['id']}")
    try:
        assert canal.estado_http == 404 and canal.codigo_error == "NO_ENCONTRADO", (canal.estado_http, canal.codigo_error)
    finally:
        canal.cerrar()
