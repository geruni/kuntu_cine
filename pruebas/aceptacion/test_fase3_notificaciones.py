"""Fase 3, T-027: notificaciones y correos.

Criterios: CA-RF-CLI-13-1; CA-RF-CLI-14-1 (parcial: compra completada; la
funcion cancelada llega con T-041 y la reventa vendida con T-040). F19 esta en
`test_fase3_fallas.py`.

E08 no fija el valor de `tipo` de cada notificacion de bandeja (duda 30): se
busca el nombre de la plantilla de E08 §2 (`compra_completada`) o el del evento
(`compra.completada`).
"""

from __future__ import annotations

from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import completada
from kc.correo import con_pdf, esperar_mensajes
from kc.http import Usuario, esperar_estado, hasta, items
from kc.sse import Canal

pytestmark = pytest.mark.fase3

TIPOS_COMPRA_COMPLETADA = {"compra_completada", "compra.completada"}


def _notificaciones(u: Usuario) -> dict[str, Any]:
    return esperar_estado(u.get("/yo/notificaciones"), 200)


def test_CA_RF_CLI_13_1_correo_con_entradas_y_otro_con_el_pdf_en_30_s(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="correo")
    completada(base, u, fid, ["A-1", "A-2"])
    correo = str(u.datos["correo"])
    mensajes = esperar_mensajes(correo, 2, 30)
    con = [m for m in mensajes if con_pdf(m)]
    sin = [m for m in mensajes if not con_pdf(m)]
    assert con, f"ningun correo con el comprobante en PDF: {[m['Subject'] for m in mensajes]}"
    assert sin, f"ningun correo con las entradas: {[m['Subject'] for m in mensajes]}"
    for m in mensajes:
        assert any(t["Address"].lower() == correo.lower() for t in m["To"]), m["To"]


def test_CA_RF_CLI_14_1_compra_completada_llega_a_la_bandeja_y_por_sse(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="notif")
    cuenta_id = str(u.datos["cuenta_id"])
    canal = Canal(u, f"cuenta:{cuenta_id}")
    try:
        assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
        canal.esperar(lambda n, _d: n == "resincronizar", 10)
        completada(base, u, fid, ["B-1"])
        _, _, datos = canal.esperar(lambda n, _d: n == "notificacion.nueva", 30)
    finally:
        canal.cerrar()
    assert datos.get("canal") == f"cuenta:{cuenta_id}" and datos.get("id"), datos

    cuerpo = _notificaciones(u)
    por_id = {n["id"]: n for n in items(cuerpo)}
    assert datos["id"] in por_id, f"la notificacion {datos['id']} no esta en la bandeja"
    tipos = {n["tipo"] for n in por_id.values()}
    assert tipos & TIPOS_COMPRA_COMPLETADA, f"tipos en la bandeja: {tipos}"
    assert cuerpo["no_leidas"] >= 1, cuerpo


def test_CA_RF_CLI_14_1_marcar_como_leida_baja_no_leidas(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    completada(base, u, fid, ["C-1"])
    cuerpo = hasta(lambda: (c if items(c := _notificaciones(u)) else None), 30, mensaje="alguna notificacion")
    n = items(cuerpo)[0]
    r = u.post(f"/yo/notificaciones/{n['id']}/lectura")
    assert r.status_code == 204, r.text
    despues = _notificaciones(u)
    assert despues["no_leidas"] == cuerpo["no_leidas"] - 1, (cuerpo["no_leidas"], despues["no_leidas"])
    assert next(x for x in items(despues) if x["id"] == n["id"])["leida_en"], despues


def test_CA_RF_CLI_14_1_la_bandeja_es_de_cada_cuenta(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base, fid, 2)
    completada(base, a, fid, ["D-1"])
    hasta(lambda: items(_notificaciones(a)), 30, mensaje="notificacion de A")
    ajenas = {n["id"] for n in items(_notificaciones(a))}
    assert not ajenas & {n["id"] for n in items(_notificaciones(b))}
    # El canal de otra cuenta esta prohibido (E08 §3.1).
    canal = Canal(b, f"cuenta:{a.datos['cuenta_id']}")
    try:
        assert canal.estado_http == 403 and canal.codigo_error == "SIN_PERMISO", (canal.estado_http, canal.codigo_error)
    finally:
        canal.cerrar()
