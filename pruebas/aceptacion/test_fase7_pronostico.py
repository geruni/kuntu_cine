"""Fase 7, T-049: pronostico (CA-RNF-DAT-01-1, CA-RF-OPE-04-1) y la regla "Baja demanda
esperada" en el precio (la parte de CA-RF-GER-02-2 que trae T-049).

- La semilla trae una corrida ya calculada (V03 §3.6) para la semana de cine siguiente
  (jueves a miercoles, E09 §15.3). Las funciones con alias no tienen pronostico.
- Reloj: ninguna prueba lo mueve. `pronostico_semanal` y `POST /admin/pronosticos/corridas`
  corren sin esperar al lunes 03:00; van al final y estan marcadas `lento` (entrenan el modelo).
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from kc import pronostico as pn
from kc.apoyo import Apoyo
from kc.flujos import ahora_prueba, en_lima
from kc.http import Usuario, esperar_error, esperar_estado, hasta, items
from kc.precios import redondear_050

pytestmark = pytest.mark.fase7

ESTADOS_PRONOSTICABLES = ("programada", "en_venta", "en_preventa")  # E09 §15.3 paso 2
SIN_PRONOSTICO = ("cajero.lol@prueba.kuntur", "supervisor.lol@prueba.kuntur", "finanzas@prueba.kuntur",
                  "admin@prueba.kuntur", "ingreso.lol@prueba.kuntur")


@pytest.fixture(scope="module")
def semana(base: Apoyo) -> date:
    return pn.jueves_de_la_semana_siguiente(ahora_prueba(base))


@pytest.fixture(scope="module")
def ger(base: Apoyo) -> Usuario:
    return base.personal(pn.GERENTE)


def _alias(apoyo: Apoyo) -> set[str]:
    funciones = apoyo.semilla().get("funciones")
    if isinstance(funciones, dict):
        return {str(v if isinstance(v, str) else v.get("id") or v.get("funcion_id")) for v in funciones.values()}
    return {str(f.get("id") or f.get("funcion_id")) for f in funciones}


def _funciones_de_la_semana(apoyo: Apoyo, sede: str, semana: date) -> dict[str, dict[str, Any]]:
    """Todas las funciones de la sede en la semana, con `programada` incluida: `GET
    /admin/funciones?sede_id&fecha` de operaciones (E07 §12; la forma de la respuesta no esta
    fijada, duda 2)."""
    ope = apoyo.personal(pn.OPERACIONES[sede])
    sede_id = apoyo.sede_id(sede)
    resultado: dict[str, dict[str, Any]] = {}
    for i in range(7):
        dia = (semana + timedelta(days=i)).isoformat()
        for f in items(esperar_estado(ope.get("/admin/funciones", params={"sede_id": sede_id, "fecha": dia}), 200)):
            if f.get("estado") in ESTADOS_PRONOSTICABLES and en_lima(f["inicia_en"]).date().isoformat() == dia:
                resultado[str(f["id"])] = f
    assert resultado, f"sin funciones de {sede} en la semana {semana}"
    return resultado


def _corrida_id(cuerpo: dict[str, Any]) -> str:
    c = cuerpo.get("corrida")
    return str(c if isinstance(c, str) else (c or {}).get("id"))


def _filas_coherentes(filas: list[dict[str, Any]]) -> None:
    for f in filas:
        oc = pn.numero(f["ocupacion_esperada"])
        assert Decimal(0) <= oc <= Decimal(1), f
        if f.get("capacidad") is not None and f.get("entradas_esperadas") is not None:
            cap, ent = pn.numero(f["capacidad"]), pn.numero(f["entradas_esperadas"])
            # numeric(7,1) y numeric(4,3) (E06 §12): coinciden salvo redondeo
            assert abs(ent - oc * cap) <= Decimal("0.05") + cap * Decimal("0.0005"), f


# --- CA-RNF-DAT-01-1 ------------------------------------------------------------------------------
def test_CA_RNF_DAT_01_1_la_corrida_semilla_supera_la_linea_base_con_6_pliegues(ger: Usuario) -> None:
    todas = pn.corridas(ger)
    assert todas, "la semilla trae una corrida ya calculada (V03 §3.6)"
    c = max(todas, key=lambda x: x.get("ejecutada_en", ""))
    assert c.get("supera_linea_base") is True, c
    pares = pn.metricas_mape(c)
    assert len(pares) == pn.PLIEGUES, f"validacion temporal de {pn.PLIEGUES} pliegues (E09 §15.2): {c.get('metricas')}"
    modelo, base = [m for m, _ in pares], [b for _, b in pares]
    assert all(x >= 0 for x in modelo + base), pares
    assert pn.promedio(modelo) < pn.promedio(base), f"MAPE del modelo {pn.promedio(modelo)} ≥ linea base {pn.promedio(base)}"


# --- CA-RF-OPE-04-1 (corrida de la semilla) --------------------------------------------------------
def test_CA_RF_OPE_04_1_una_fila_por_funcion_de_la_semana_siguiente(base: Apoyo, ger: Usuario, semana: date) -> None:
    cuerpo = pn.funciones(ger, semana, base.sede_id("LOL"))
    assert cuerpo.get("corrida"), cuerpo
    filas = items(cuerpo)
    ids = [str(f["funcion_id"]) for f in filas]
    assert len(ids) == len(set(ids)), "una sola fila por funcion"
    semana_lol = _funciones_de_la_semana(base, "LOL", semana)
    alias = _alias(base)
    ajenas = set(ids) - set(semana_lol)
    assert not ajenas, f"filas de funciones fuera de LOL o de la semana {semana}: {ajenas}"
    faltan = set(semana_lol) - alias - set(ids)
    assert not faltan, f"funciones de la semana sin pronostico: {len(faltan)} de {len(semana_lol)}"
    assert not set(ids) & alias, "V03 §3.6: las funciones con alias no tienen pronostico"
    _filas_coherentes(filas)


def test_CA_RF_OPE_04_1_dulceria_por_sede_producto_y_dia(base: Apoyo, ger: Usuario, semana: date) -> None:
    cuerpo = pn.dulceria(ger, semana, base.sede_id("LOL"))
    filas = items(cuerpo)
    assert cuerpo.get("corrida") and filas, cuerpo
    dias = {(semana + timedelta(days=i)).isoformat() for i in range(7)}
    assert {str(f["fecha"])[:10] for f in filas} == dias, "un dia por cada dia de la semana de cine (jueves a miercoles)"
    claves = [(str(f["fecha"])[:10], f["producto"] if isinstance(f["producto"], str) else str(f["producto"])) for f in filas]
    assert len(claves) == len(set(claves)), "una fila por producto y dia"
    productos_por_dia = {d: {p for dd, p in claves if dd == d} for d in dias}
    assert len({frozenset(v) for v in productos_por_dia.values()}) == 1, productos_por_dia
    assert all(pn.numero(f["unidades_esperadas"]) >= 0 for f in filas)


# --- CA-RF-GER-02-2 con la regla "Baja demanda esperada" (V03 §3.4) ----------------------------------
def _adulto_esperado(inicio_lima: Any, baja_demanda: bool) -> str:
    """Version 1 de la semilla, Lima 2D regular: base 18,00, piso 9,00, techo 27,00, tope 50 %;
    reglas por dia, sabado noche y baja demanda (la de alta ocupacion no aplica: funcion vacia)."""
    factor = Decimal(1)
    if inicio_lima.isoweekday() in (1, 2, 3):
        factor *= Decimal("0.70")
    if inicio_lima.isoweekday() == 6 and inicio_lima.hour >= 18:
        factor *= Decimal("1.15")
    if baja_demanda:
        factor *= Decimal("0.85")
    factor = max(factor, Decimal("0.50"))
    return redondear_050(min(max(Decimal(18) * factor, Decimal(9)), Decimal(27)))


def test_CA_RF_GER_02_2_baja_demanda_esperada_descuenta_15_por_ciento(base: Apoyo, ger: Usuario, semana: date) -> None:
    filas = items(pn.funciones(ger, semana, base.sede_id("LOL")))
    publico = Usuario()
    vistos = {True: None, False: None}
    for f in sorted(filas, key=lambda x: pn.numero(x["ocupacion_esperada"])):
        baja = pn.numero(f["ocupacion_esperada"]) <= pn.UMBRAL_BAJA_DEMANDA
        if vistos[baja] is not None:
            continue
        det = esperar_estado(publico.get(f"/funciones/{f['funcion_id']}"), 200)
        if det["sala"]["tipo"] != "regular" or det["formato"] != "2D" or not det.get("precios", {}).get("regular"):
            continue
        ocupados = det["disponibilidad"]["capacidad"] - det["disponibilidad"]["libres"]
        if ocupados * 10 >= det["disponibilidad"]["capacidad"] * 8:  # "Alta ocupacion" la cambiaria
            continue
        vistos[baja] = (f, det)
        if all(vistos.values()):
            break
    assert vistos[True], f"ninguna funcion 2D regular de LOL con ocupacion_esperada ≤ 0,30 en la semana {semana}"
    assert vistos[False], "ninguna funcion 2D regular de LOL con ocupacion_esperada > 0,30 (control)"
    for baja, (f, det) in vistos.items():
        esperado = _adulto_esperado(en_lima(det["inicia_en"]), baja)
        assert det["precios"]["regular"]["adulto"] == esperado, (
            f"ocupacion_esperada {f['ocupacion_esperada']}, inicio {det['inicia_en']}: adulto "
            f"{det['precios']['regular']['adulto']}, se esperaba {esperado}")


# --- E10 §4 y CB-72 -------------------------------------------------------------------------------
def test_E10_4_operaciones_ve_el_pronostico_solo_de_su_sede(base: Apoyo, semana: date) -> None:
    ope = base.personal(pn.OPERACIONES["LOL"])
    esperar_estado(ope.get("/admin/pronosticos/funciones", params={"semana_inicio": semana.isoformat(), "sede_id": base.sede_id("LOL")}), 200)
    for ruta in ("/admin/pronosticos/funciones", "/admin/pronosticos/dulceria"):
        r = ope.get(ruta, params={"semana_inicio": semana.isoformat(), "sede_id": base.sede_id("CUS")})
        esperar_error(r, "SIN_PERMISO")


@pytest.mark.parametrize("correo", SIN_PRONOSTICO)
def test_E10_4_sin_pronostico_ver_da_SIN_PERMISO(base: Apoyo, semana: date, correo: str) -> None:
    u = base.personal(correo)
    params = {"semana_inicio": semana.isoformat(), "sede_id": base.sede_id("LOL")}
    esperar_error(u.get("/admin/pronosticos/funciones", params=params), "SIN_PERMISO")
    esperar_error(u.get("/admin/pronosticos/dulceria", params=params), "SIN_PERMISO")
    esperar_error(u.get("/admin/pronosticos/corridas"), "SIN_PERMISO")
    esperar_error(pn.lanzar(u, semana), "SIN_PERMISO")


def test_E10_4_un_cliente_no_ve_el_pronostico(base: Apoyo, semana: date) -> None:
    esperar_error(base.cliente_nuevo("pron").get("/admin/pronosticos/corridas"), "SIN_PERMISO")


# --- Al final: corridas nuevas (lento) ---------------------------------------------------------------
@pytest.mark.lento
def test_CA_RNF_DAT_01_1_una_corrida_nueva_por_la_ruta_supera_la_linea_base(base: Apoyo, ger: Usuario, semana: date) -> None:
    antes = {str(c["id"]) for c in pn.corridas(ger)}
    r = pn.lanzar(ger, semana)
    esperar_estado(r, 202)
    nueva = hasta(lambda: next((c for c in pn.corridas(ger) if str(c["id"]) not in antes), None), 600, cada_s=5,
                  mensaje="corrida nueva en la lista")
    terminada = hasta(lambda: next((c for c in pn.corridas(ger) if str(c["id"]) == str(nueva["id"]) and c.get("metricas")), None),
                      600, cada_s=5, mensaje="corrida nueva con metricas")
    assert terminada.get("estado", "completada") == "completada", terminada
    assert terminada.get("supera_linea_base") is True, terminada
    pares = pn.metricas_mape(terminada)
    assert len(pares) == pn.PLIEGUES and pn.promedio([m for m, _ in pares]) < pn.promedio([b for _, b in pares]), pares


@pytest.mark.lento
def test_CA_RF_OPE_04_1_tras_pronostico_semanal_todas_las_funciones_de_la_semana(base: Apoyo, ger: Usuario, semana: date) -> None:
    """E09 §15.3 paso 2: cada funcion `programada` o en venta de la semana siguiente (ahora
    tambien las de alias, que no tenian pronostico en la semilla)."""
    previa = _corrida_id(pn.funciones(ger, semana, base.sede_id("LOL")))
    base.trabajo("pronostico_semanal")
    for sede in ("LOL", "CUS"):
        cuerpo = pn.funciones(ger, semana, base.sede_id(sede))
        assert _corrida_id(cuerpo) != previa, "las filas son de la corrida nueva"
        ids = [str(f["funcion_id"]) for f in items(cuerpo)]
        assert len(ids) == len(set(ids))
        assert set(ids) == set(_funciones_de_la_semana(base, sede, semana)), f"{sede}: una fila por funcion de la semana"
        _filas_coherentes(items(cuerpo))
        assert items(pn.dulceria(ger, semana, base.sede_id(sede)))
