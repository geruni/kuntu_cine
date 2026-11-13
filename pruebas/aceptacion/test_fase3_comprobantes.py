"""Fase 3, T-026: comprobantes electronicos (simulados).

Criterios: CA-RF-CLI-10-1, 10-2, 10-3; CA-RNF-LEG-02-1 (al final del archivo,
sobre todo lo emitido en el).

`base = total / 1,18` se redondea al centimo con la regla comercial (mitad hacia
arriba); E09 §1 no lo dice para el IGV (duda 29).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import centimos, completada, completar_reembolsos, compra_de, nueva, pagar, ruc_valido
from kc.http import Usuario, describir, esperar_estado, hasta, items
from kc.simulador import Simulador

pytestmark = pytest.mark.fase3

RAZON_SOCIAL = "Distribuidora Andina de Prueba S.A.C."


def _emitidos(u: Usuario, compra_id: str, tipo: str, maximo_s: float = 30) -> list[dict[str, Any]]:
    return hasta(
        lambda: [x for x in items(esperar_estado(u.get(f"/compras/{compra_id}/comprobantes"), 200))
                 if x["tipo"] == tipo and x["estado"] == "emitido"],
        maximo_s, cada_s=1, mensaje=f"{tipo} emitido para la compra {compra_id}",
    )


def _coherente(comp: dict[str, Any]) -> None:
    total, base, igv = (centimos(comp[k]) for k in ("total", "base_imponible", "igv"))
    assert total == base + igv, comp
    esperado = int((Decimal(total) / Decimal("1.18")).quantize(Decimal(1), ROUND_HALF_UP))
    assert base == esperado, f"base {base} ≠ round({total} / 1,18) = {esperado}"


def _en_simulador(sim: Simulador, serie: str, numero: int) -> dict[str, Any]:
    docs = [d for d in sim.documentos() if d.get("serie") == serie and d.get("numero") == numero]
    assert len(docs) == 1, f"el simulador tiene {len(docs)} documentos {serie}-{numero}"
    return docs[0]


def test_CA_RF_CLI_10_1_compra_con_boleta_tiene_boleta_B001_emitida(base: Apoyo, sim: Simulador) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["A-1", "A-2", "A-3", "A-4"], tipos=["adulto", "nino", "adulto", "adulto_mayor"])
    (boleta,) = _emitidos(u, c["id"], "boleta")
    assert boleta["serie"] == "B001", boleta
    assert boleta["total"] == c["total"], (boleta, c["total"])
    assert boleta["es_gratuita"] is False
    _coherente(boleta)
    doc = _en_simulador(sim, "B001", boleta["numero"])
    assert doc["total_centimos"] == centimos(boleta["total"]), doc
    # El mismo comprobante por su propia ruta y su PDF.
    assert esperar_estado(u.get(f"/comprobantes/{boleta['id']}"), 200)["numero"] == boleta["numero"]
    pdf = u.get(f"/comprobantes/{boleta['id']}/pdf")
    assert pdf.status_code == 200 and pdf.headers.get("content-type", "").startswith("application/pdf"), describir(pdf)
    assert pdf.content.startswith(b"%PDF"), pdf.content[:20]


def test_CA_RF_CLI_10_2_compra_con_factura_tiene_factura_F001_con_ruc_y_razon_social(
    base: Apoyo, sim: Simulador
) -> None:
    ruc = ruc_valido()
    u, c, _ = nueva(base, ("B-1", "B-2"), comprobante={"tipo": "factura", "ruc": ruc, "razon_social": RAZON_SOCIAL})
    r, _ = pagar(u, c["id"], sim=sim)
    esperar_estado(r, 200)
    assert compra_de(r)["estado"] == "completada"
    (factura,) = _emitidos(u, c["id"], "factura")
    assert factura["serie"] == "F001", factura
    _coherente(factura)
    receptor = factura["receptor"]
    assert receptor["nombre"] == RAZON_SOCIAL, receptor
    assert receptor["doc_numero_enmascarado"] and receptor["doc_numero_enmascarado"][-3:] == ruc[-3:], receptor
    assert ruc not in str(receptor), "la API no debe mostrar el RUC completo (enmascarado, E07 §10)"
    doc = _en_simulador(sim, "F001", factura["numero"])
    assert doc["receptor"]["doc_numero"] == ruc and doc["receptor"]["nombre"] == RAZON_SOCIAL, doc["receptor"]


def test_CA_RF_CLI_10_3_reembolso_completado_tiene_nota_de_credito_sobre_la_boleta(
    base: Apoyo, sim: Simulador
) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["C-1", "C-2"])
    (boleta,) = _emitidos(u, c["id"], "boleta")
    esperar_estado(u.post(f"/compras/{c['id']}/cancelacion"), 200)
    final = completar_reembolsos(base, u, c["id"])
    (nota,) = _emitidos(u, c["id"], "nota_credito")
    assert nota["serie"] == "BC01", nota
    assert centimos(nota["total"]) == centimos(final["reembolsos"][0]["monto"]), (nota, final["reembolsos"])
    _coherente(nota)
    afectado = nota["comprobante_afectado"]
    assert afectado is not None, nota
    if isinstance(afectado, dict):
        assert afectado.get("id") == boleta["id"] or (
            afectado.get("serie") == "B001" and afectado.get("numero") == boleta["numero"]
        ), afectado
    else:
        assert afectado in (boleta["id"], f"B001-{boleta['numero']}"), afectado
    doc = _en_simulador(sim, "BC01", nota["numero"])
    assert doc["documento_afectado"], doc


# --- CA-RNF-LEG-02-1 ------------------------------------------------------------------
def test_CA_RNF_LEG_02_1_numeracion_sin_huecos_y_montos_coherentes(base: Apoyo, sim: Simulador) -> None:
    """Sobre todo lo emitido en este archivo (el escenario se reinicio al empezar)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["D-1"])
    _emitidos(u, c["id"], "boleta")

    por_serie: dict[str, list[int]] = {}
    for d in sim.documentos():
        if d.get("estado", "aceptado") == "rechazado":
            continue
        por_serie.setdefault(d["serie"], []).append(int(d["numero"]))
        assert d["total_centimos"] == d["base_imponible_centimos"] + d["igv_centimos"], d
        if d["tipo"] == "factura":
            assert d["receptor"]["doc_numero"] and d["receptor"]["nombre"], d
    assert por_serie, "el simulador no tiene documentos"
    for serie, numeros in por_serie.items():
        numeros.sort()
        assert len(numeros) == len(set(numeros)), f"{serie}: numeros repetidos {numeros}"
        assert numeros == list(range(numeros[0], numeros[0] + len(numeros))), f"{serie}: huecos en {numeros}"

    # No existe forma en la API de borrar un comprobante.
    (boleta,) = _emitidos(u, c["id"], "boleta")
    for usuario in (u, base.personal("admin@prueba.kuntur"), base.personal("finanzas@prueba.kuntur")):
        r = usuario.delete(f"/comprobantes/{boleta['id']}")
        assert r.status_code in (403, 404, 405), describir(r)
    assert esperar_estado(u.get(f"/comprobantes/{boleta['id']}"), 200)["estado"] == "emitido"
