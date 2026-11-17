"""Fase 7, T-046: finanzas. Conciliacion y diferencias (CB-22, CB-24), reembolsos manuales
(RF-FIN-02, INV-07), reportes CSV (RF-FIN-03) y permisos de E10 §4.

Reloj (V03 §2: el simulador usa el reloj real):
- Sin mover el reloj: permisos, reembolsos manuales, reportes y la resolucion manual de una
  diferencia.
- Al final, con el escenario reiniciado en cada una (`base_fresco`): CA-RF-FIN-01-2 y CB-24 con
  `conciliacion_diaria` adelantan el reloj de negocio hasta el dia siguiente a las 03:05 (hora de
  Lima). "El dia anterior" del trabajo (E09 §5.7) es entonces el dia real en que el simulador
  fecho los cargos, asi que los dos relojes coinciden (duda 25).
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from kc import auditoria as au
from kc import finanzas as fz
from kc.apoyo import Apoyo
from kc.asientos import con_pase, ids, mapa, por_etiqueta
from kc.compras import (
    centimos, completada, completar_reembolsos, cuadre_correcto, forzar, invariantes_de_pago, nueva,
    obtener, pagar, ruc_valido,
)
from kc.cortesias import emitir_ok
from kc.flujos import LIMA, ahora_prueba, dia_lima_a_las
from kc.http import Usuario, describir, esperar_error, esperar_estado, hasta, items
from kc.simulador import Simulador

pytestmark = pytest.mark.fase7

MOTIVO = "Reclamo LR por proyeccion interrumpida en la sala"  # ≥ 10 caracteres (E07 §14)
PERSONAL_SIN_FINANZAS = (
    "cajero.lol@prueba.kuntur", "supervisor.lol@prueba.kuntur", "operaciones.lol@prueba.kuntur",
    "gerente1@prueba.kuntur", "admin@prueba.kuntur",
)


@pytest.fixture(scope="module")
def fin(base: Apoyo) -> Usuario:
    return fz.finanzas(base)


def _compra(apoyo: Apoyo, fid: str, etiquetas: list[str], tipos: list[str] | None = None,
            medio: str | None = None) -> tuple[Usuario, dict[str, Any]]:
    (u,) = con_pase(apoyo, fid, prefijo="fin")
    return u, completada(apoyo, u, fid, etiquetas, tipos, medio)


def _hoy(apoyo: Apoyo) -> str:
    return ahora_prueba(apoyo).astimezone(LIMA).date().isoformat()


# --- E10 §4: permisos de las rutas de finanzas --------------------------------------------------
def test_E10_4_rutas_de_finanzas_solo_con_su_permiso(base: Apoyo, fin: Usuario) -> None:
    fid = str(base.funcion()["funcion_id"])
    _u, c = _compra(base, fid, ["A-1"])
    hoy = _hoy(base)
    rutas = [
        ("GET", "/admin/conciliacion/diferencias", None),
        ("POST", "/admin/conciliacion/ejecuciones", {"fecha": hoy}),
        ("GET", "/admin/reembolsos", None),
        ("POST", "/admin/reembolsos-manuales", {"compra_id": c["id"], "motivo_texto": MOTIVO, "monto": "0.50"}),
        ("GET", "/admin/reportes/ventas.csv", None),
        ("GET", "/admin/reportes/reembolsos.csv", None),
        ("GET", "/admin/reportes/cortesias.csv", None),
    ]
    otros = [base.personal(c_) for c_ in PERSONAL_SIN_FINANZAS] + [base.cliente_nuevo("fin-cli")]
    for metodo, ruta, cuerpo in rutas:
        cab = {"Idempotency-Key": str(uuid.uuid4())} if "manuales" in ruta else {}
        for u in otros:
            r = u.pedir(metodo, ruta, json=cuerpo, headers=cab, params={"desde": hoy, "hasta": hoy} if "csv" in ruta else None)
            esperar_error(r, "SIN_PERMISO")
    # Ninguna de esas peticiones creo un reembolso.
    assert not [x for x in obtener(_u, c["id"])["reembolsos"] if x["motivo"] == "manual_reclamo"]
    # Control: finanzas si puede leer.
    for ruta in ("/admin/conciliacion/diferencias", "/admin/reembolsos"):
        esperar_estado(fin.get(ruta), 200)
    fz.reporte_ok(fin, "ventas", desde=hoy, hasta=hoy)


def test_E07_1_finanzas_sin_segundo_factor_da_MFA_REQUERIDO(base: Apoyo) -> None:
    from kc.flujos import ingresar_personal_sin_mfa

    u, _ = ingresar_personal_sin_mfa(fz.FINANZAS)
    esperar_error(u.get("/admin/conciliacion/diferencias"), "MFA_REQUERIDO")


# --- CA-RF-FIN-02-1 ---------------------------------------------------------------------------
def test_CA_RF_FIN_02_1_reembolso_manual_anula_la_entrada_y_queda_en_auditoria(
    base: Apoyo, fin: Usuario, sim: Simulador
) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    u, c = _compra(base, fid, ["B-1", "B-2"])
    e1, e2 = sorted(c["entradas"], key=lambda e: e["asiento_etiqueta"])
    r, _ = fz.reembolso_manual(fin, c["id"], MOTIVO, entrada_ids=[e1["id"]])
    re_ = fz.reembolso_de(esperar_estado(r, 201))
    assert re_.get("motivo", "manual_reclamo") == "manual_reclamo", re_
    # Sin `monto`, se devuelve el precio de las entradas indicadas (duda: E07 §14 no lo dice).
    assert re_["monto"] == e1["precio"], re_

    despues = obtener(u, c["id"])
    estados = {e["id"]: e["estado"] for e in despues["entradas"]}
    assert estados[e1["id"]] == "anulada" and estados[e2["id"]] == "vigente", estados
    assert despues["estado"] == "completada", "queda una entrada vigente: la compra sigue completada (E09 §5.8)"
    # `GET /compras/{id}` tambien es de `reembolso.manual` (E07 §6).
    vista_fin = esperar_estado(fin.get(f"/compras/{c['id']}"), 200)
    assert any(x["id"] == re_["id"] for x in vista_fin.get("compra", vista_fin)["reembolsos"]), vista_fin

    # RN-30: el reembolso libera el asiento.
    (otro,) = con_pase(base, fid, prefijo="fin-ve")
    assert por_etiqueta(mapa(otro, fid))[e1["asiento_etiqueta"]]["estado"] == "libre"

    # Auditoria con el actor (E09 §5.8 `reembolso.creado`).
    reg = au.esperar_registro(fin, "reembolso.creado", re_["id"])
    assert str(reg.get("actor_id")) == str(fin.datos["cuenta_id"]), reg
    assert reg.get("actor_rol") == "finanzas", reg
    assert reg.get("ocurrido_en"), reg

    # En la lista de reembolsos de finanzas y, procesado, en el simulador por ese monto.
    assert re_["id"] in {x["id"] for x in fz.reembolsos(fin)}
    completar = hasta(lambda: (forzar(base, "procesar_reembolsos") or True) and next(
        (x for x in fz.reembolsos(fin) if x["id"] == re_["id"] and x["estado"] == "completado"), None), 60, cada_s=2,
        mensaje="reembolso manual completado")
    assert completar["monto"] == e1["precio"]
    cargos = sim.cargos_de(c["codigo"])
    assert [x["monto_centimos"] for x in sim.reembolsos_de_cargos(cargos)] == [centimos(e1["precio"])]
    invariantes_de_pago(base, ("INV-07",))
    cuadre_correcto(base)


def test_CA_RF_FIN_02_1_sin_motivo_o_motivo_corto_da_VALIDACION(base: Apoyo, fin: Usuario) -> None:
    fid = str(base.funcion()["funcion_id"])
    u, c = _compra(base, fid, ["C-1"])
    e = c["entradas"][0]["id"]
    esperar_error(fz.reembolso_manual(fin, c["id"], None, entrada_ids=[e])[0], "VALIDACION")
    esperar_error(fz.reembolso_manual(fin, c["id"], "Reclamo 1", entrada_ids=[e])[0], "VALIDACION")  # 9 caracteres
    esperar_error(fz.reembolso_manual(fin, c["id"], "          ", entrada_ids=[e])[0], "VALIDACION")
    despues = obtener(u, c["id"])
    assert despues["reembolsos"] == [] and despues["entradas"][0]["estado"] == "vigente", despues
    # Control en el borde: 10 caracteres.
    esperar_estado(fz.reembolso_manual(fin, c["id"], "Reclamo 12", entrada_ids=[e])[0], 201)


def test_CA_RF_FIN_02_1_monto_mayor_al_saldo_da_VALIDACION(base: Apoyo, fin: Usuario) -> None:
    fid = str(base.funcion()["funcion_id"])
    u, c = _compra(base, fid, ["D-1", "D-2"])
    total = centimos(c["total"])
    mas = Decimal(total + 50) / 100
    esperar_error(fz.reembolso_manual(fin, c["id"], MOTIVO, monto=f"{mas:.2f}")[0], "VALIDACION")
    esperar_estado(fz.reembolso_manual(fin, c["id"], MOTIVO, monto="5.00")[0], 201)
    # El saldo es ahora total − 5,00: pedir 0,50 mas que el saldo tambien se rechaza (INV-07).
    saldo_mas = Decimal(total - 500 + 50) / 100
    esperar_error(fz.reembolso_manual(fin, c["id"], MOTIVO, monto=f"{saldo_mas:.2f}")[0], "VALIDACION")
    montos = [centimos(x["monto"]) for x in obtener(u, c["id"])["reembolsos"]]
    assert montos == [500], montos
    invariantes_de_pago(base, ("INV-07",))


def test_CA_RF_FIN_02_1_el_mismo_reintento_no_duplica(base: Apoyo, fin: Usuario, sim: Simulador) -> None:
    """E03 §7.5: un reintento usa la misma `Idempotency-Key` y obtiene el mismo reembolso."""
    fid = str(base.funcion()["funcion_id"])
    u, c = _compra(base, fid, ["E-1", "E-2"])
    e = c["entradas"][0]
    r1, clave = fz.reembolso_manual(fin, c["id"], MOTIVO, entrada_ids=[e["id"]])
    primero = fz.reembolso_de(esperar_estado(r1, 201))
    r2, _ = fz.reembolso_manual(fin, c["id"], MOTIVO, entrada_ids=[e["id"]], clave=clave)
    assert r2.status_code in (200, 201), describir(r2)
    assert fz.reembolso_de(r2)["id"] == primero["id"], describir(r2)
    # Misma clave con otro contenido (E02 §11).
    otra = c["entradas"][1]["id"]
    esperar_error(fz.reembolso_manual(fin, c["id"], MOTIVO, entrada_ids=[otra], clave=clave)[0], "IDEMPOTENCIA_CONFLICTO")

    manuales = [x for x in obtener(u, c["id"])["reembolsos"] if x["motivo"] == "manual_reclamo"]
    assert [x["id"] for x in manuales] == [primero["id"]], manuales
    completar = hasta(lambda: (forzar(base, "procesar_reembolsos") or True) and all(
        x["estado"] == "completado" for x in obtener(u, c["id"])["reembolsos"]), 60, cada_s=2,
        mensaje="reembolso completado")
    assert completar
    assert len(sim.reembolsos_de_cargos(sim.cargos_de(c["codigo"]))) == 1
    invariantes_de_pago(base, ("INV-07",))
    cuadre_correcto(base)


# --- CA-RF-FIN-03-1: reportes CSV ---------------------------------------------------------------
_contador_sur = 0


def _funcion_sur(apoyo: Apoyo) -> dict[str, Any]:
    """Funcion propia en Surco: la prueba de reportes filtra por esa sede y asi conoce todas
    sus ventas (ninguna otra prueba de este archivo vende en SUR)."""
    global _contador_sur
    k = _contador_sur
    _contador_sur += 1
    return apoyo.funcion(sede="SUR", sala=1 + k, inicia_en_seg=25 * 86400 + 3600)


def test_CA_RF_FIN_03_1_reportes_csv_cuadran_con_lo_vendido(base: Apoyo, fin: Usuario) -> None:
    fn1, fn2 = _funcion_sur(base), _funcion_sur(base)
    f1, f2 = str(fn1["funcion_id"]), str(fn2["funcion_id"])
    sur = base.sede_id("SUR")
    _u1, c1 = _compra(base, f1, ["A-1"], medio="yape")
    _u2, c2 = _compra(base, f1, ["B-1", "B-2"], ["adulto", "nino"], medio="tarjeta")
    # Una factura con una razon social que empieza con "=" (inyeccion de formulas, RF-FIN-03).
    formula = '=HIPERVINCULO("http://x.invalid";"ver")'
    u3, c3, _ = nueva(base, ("C-1",), comprobante={"tipo": "factura", "ruc": ruc_valido(), "razon_social": formula},
                      fn=fn2, prefijo="fin-fac")
    r, _ = pagar(u3, c3["id"])
    c3 = esperar_estado(r, 200)
    c3 = c3.get("compra", c3)
    assert c3["estado"] == "completada", c3
    # Una compra iniciada y sin pagar no es una venta.
    _u4, c4, _ = nueva(base, ("D-1",), fn=fn2, prefijo="fin-ini")
    # Un reembolso manual con un motivo que empieza con "=" y una cortesia, para los otros dos reportes.
    e_nino = next(e for e in c2["entradas"] if e["tipo_entrada"] == "nino")
    rm = fz.reembolso_de(esperar_estado(
        fz.reembolso_manual(fin, c2["id"], "=SUMA(1;2) reclamo por el sonido", entrada_ids=[e_nino["id"]])[0], 201))
    ger = base.personal("gerente1@prueba.kuntur")  # cortesia.emitir en todas las sedes (E10 §4)
    co = emitir_ok(ger, "=1+1 invitados de prensa", [(f2, ids(fn2, ["J-5"]))])

    hoy = ahora_prueba(base).astimezone(LIMA).date()
    rango = {"desde": hoy.isoformat(), "hasta": (hoy + timedelta(days=40)).isoformat(), "sede_id": sur}
    ventas = fz.reporte_ok(fin, "ventas", **rango)
    assert ventas.tiene_bom(), "ventas.csv sin BOM (E07 §14)"
    assert len(ventas.encabezado) > 1, f"separador distinto de ';': {ventas.encabezado}"

    vendidas = [c1, c2, c3]  # completadas en SUR durante la prueba
    for c in vendidas:
        assert len(ventas.filas_con(c["codigo"]) or ventas.filas_con(c["id"])) == 1, (c["codigo"], ventas.texto[:800])
    assert not (ventas.filas_con(c4["codigo"]) or ventas.filas_con(c4["id"])), "una compra iniciada no es una venta"
    assert len(ventas.filas) == len(vendidas), f"una fila por compra completada: {ventas.texto[:1200]}"
    col_total = ventas.columna("total", "monto", "importe")
    assert sum((fz.soles(f[col_total]) for f in ventas.filas), Decimal(0)) == sum(
        (Decimal(c["total"]) for c in vendidas), Decimal(0)), ventas.texto[:1200]

    reembolsos = fz.reporte_ok(fin, "reembolsos", **rango)
    assert reembolsos.tiene_bom()
    filas_rm = reembolsos.filas_con(rm["id"]) or reembolsos.filas_con(c2["codigo"])
    assert filas_rm, f"el reembolso manual no esta en reembolsos.csv: {reembolsos.texto[:800]}"
    col_monto = reembolsos.columna("monto", "importe", "total")
    assert fz.soles(filas_rm[0][col_monto]) == Decimal(e_nino["precio"]), filas_rm

    cortesias = fz.reporte_ok(fin, "cortesias", **rango)
    assert cortesias.tiene_bom()
    assert cortesias.filas_con(co["id"]) or any("1+1 invitados" in c for c in cortesias.celdas), cortesias.texto[:800]

    # Ninguna celda empieza con "=": las que lo harian salen con "'" delante (RF-FIN-03).
    marcas = ("HIPERVINCULO", "SUMA(1;2)", "1+1 invitados")
    vistas = []
    for rep in (ventas, reembolsos, cortesias):
        assert not [c for c in rep.celdas if c.startswith("=")], [c for c in rep.celdas if c.startswith("=")]
        for celda in rep.celdas:
            if any(m in celda for m in marcas):
                vistas.append(celda)
                assert celda.startswith("'="), f"celda sin neutralizar: {celda!r}"
    assert vistas, "ningun reporte trae la razon social, el motivo ni la cortesia con '=' (duda: columnas no fijadas)"


# --- resolucion manual de una diferencia (E07 §14) -------------------------------------------------
def test_E07_14_finanzas_resuelve_una_diferencia_abierta_y_queda_en_auditoria(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    """Un cargo desconocido con la pasarela caida para reembolsos: la diferencia sigue abierta
    mientras su reembolso automatico no se completa (E09 §5.7.1), y finanzas la resuelve."""
    fin = fz.finanzas(base_fresco)
    cargo = fz.cargo_desconocido(sim)
    forzar(base_fresco, "conciliar_pagos")
    sim.falla("caida")  # el reembolso automatico queda pendiente
    (dif,) = hasta(lambda: fz.diferencias_de(fin, cargo["id"]), 30, mensaje="diferencia del cargo desconocido")
    assert dif["tipo"] == "pago_sin_compra" and dif["estado"] == "abierta", dif

    r = fz.resolver(fin, dif["id"], "Verificado con el banco: se devolvera por la pasarela")
    resuelta = esperar_estado(r, 200)
    resuelta = resuelta.get("diferencia", resuelta)
    assert resuelta["estado"] == "resuelta" and resuelta.get("resolucion"), resuelta
    if "resuelta_por" in resuelta:
        assert str(resuelta["resuelta_por"]) == str(fin.datos["cuenta_id"]), resuelta
    reg = au.esperar_registro(fin, "conciliacion.diferencia_resuelta", dif["id"])
    assert str(reg.get("actor_id")) == str(fin.datos["cuenta_id"]), reg
    # Resolverla otra vez no es una transicion valida.
    esperar_error(fz.resolver(fin, dif["id"], "Otra resolucion para la misma diferencia"), "ESTADO_INVALIDO")

    # Al volver la pasarela, el reembolso automatico sigue y no se duplica nada.
    sim.sin_fallas()
    base_fresco.avanzar(3600)  # E09 §5.8: proximo_intento_en con espera creciente
    fz.esperar_reembolso_del_cargo(base_fresco, sim, cargo["id"], cargo["monto_centimos"], 90)
    forzar(base_fresco, "conciliar_pagos")
    assert len(fz.diferencias_de(fin, cargo["id"])) == 1
    assert len(sim.reembolsos_de_cargos([cargo])) == 1
    cuadre_correcto(base_fresco)


# --- Al final: conciliacion diaria (mueve el reloj; reinicia el escenario) ----------------------------
def _dia_siguiente_0305(apoyo: Apoyo) -> None:
    ahora = ahora_prueba(apoyo)
    objetivo = dia_lima_a_las(ahora, 1, 3, 5)
    apoyo.avanzar(int((objetivo - ahora).total_seconds()) + 1)


def test_CA_RF_FIN_01_2_un_dia_de_compras_sin_fallas_no_crea_diferencias(base_fresco: Apoyo, sim: Simulador) -> None:
    fid = str(base_fresco.funcion()["funcion_id"])
    _u1, c1 = _compra(base_fresco, fid, ["A-1"], medio="yape")
    _u2, c2 = _compra(base_fresco, fid, ["B-1", "B-2"], medio="tarjeta")
    # Un reembolso por cancelacion del cliente, completado (RN-27).
    u3, c3 = _compra(base_fresco, fid, ["C-1"], medio="yape")
    esperar_estado(u3.post(f"/compras/{c3['id']}/cancelacion"), 200)
    completar_reembolsos(base_fresco, u3, c3["id"])
    # CB-22: un aviso repetido no cambia nada.
    (cargo,) = sim.cargos_de(c1["codigo"])
    sim.reenviar_aviso(cargo["id"])
    forzar(base_fresco, "conciliar_pagos")

    _dia_siguiente_0305(base_fresco)
    fz.conciliacion_diaria(base_fresco)
    fin = fz.finanzas(base_fresco)  # la sesion de personal vence a las 12 h (V03 §2)
    assert fz.diferencias(fin) == [], fz.diferencias(fin)
    # Lo mismo por la ruta de finanzas, para el dia de las compras.
    ayer = (ahora_prueba(base_fresco).astimezone(LIMA).date() - timedelta(days=1)).isoformat()
    esperar_estado(fz.ejecutar(fin, ayer), 202)
    forzar(base_fresco, "despachar_outbox")
    assert fz.diferencias(fin) == [], fz.diferencias(fin)
    assert c2["estado"] == "completada"
    cuadre_correcto(base_fresco)


def test_CB_24_la_conciliacion_diaria_devuelve_un_cargo_desconocido_una_sola_vez(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    cargo = fz.cargo_desconocido(sim, 4200)
    _dia_siguiente_0305(base_fresco)
    fz.conciliacion_diaria(base_fresco)
    fin = fz.finanzas(base_fresco)
    (dif,) = hasta(lambda: fz.diferencias_de(fin, cargo["id"]), 30, mensaje="diferencia pago_sin_compra")
    assert dif["tipo"] == "pago_sin_compra", dif
    fz.esperar_reembolso_del_cargo(base_fresco, sim, cargo["id"], 4200)
    hasta(lambda: fz.diferencias_de(fin, cargo["id"])[0]["estado"] == "resuelta", 30, cada_s=1,
          mensaje="la diferencia queda resuelta sin intervencion humana (E09 §5.7.1)")
    # Repetir la conciliacion diaria (y la de cada minuto) no crea otra diferencia ni otro reembolso.
    fz.conciliacion_diaria(base_fresco)
    forzar(base_fresco, "conciliar_pagos")
    forzar(base_fresco, "procesar_reembolsos")
    assert len(fz.diferencias_de(fin, cargo["id"])) == 1
    assert len(sim.reembolsos_de_cargos([cargo])) == 1
    # Finanzas lo ve en su bandeja (E08 §1.2 `conciliacion.diferencia_detectada`).
    notifs = items(esperar_estado(fin.get("/yo/notificaciones", params={"limite": 200}), 200))
    assert any("concilia" in str(n.get("tipo", "")) or "diferencia" in str(n.get("tipo", "")) for n in notifs), notifs
    cuadre_correcto(base_fresco)
