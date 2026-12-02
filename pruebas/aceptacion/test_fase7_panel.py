"""Fase 7, T-050: panel de gerencia (CA-RF-GER-12-1) cruzado con ventas que la prueba conoce.

El escenario se reinicia al empezar el archivo y ninguna otra prueba vende en el: las ventas
de hoy en LOL son exactamente las de la fixture `ventas`. Reloj: no se mueve.

El contenido de cada parte no esta fijado en E07 §14 (duda): las filas se buscan por su valor
(la fecha, el codigo de la sede, el medio, el tipo, el id de la funcion) y sus campos por nombre.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from kc import panel as pl
from kc import pronostico as pn
from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import completada, nueva
from kc.flujos import LIMA, ahora_prueba
from kc.http import Usuario, esperar_error, esperar_estado, items

pytestmark = pytest.mark.fase7

SIN_PANEL = ("finanzas@prueba.kuntur", "operaciones.lol@prueba.kuntur", "supervisor.lol@prueba.kuntur",
             "cajero.lol@prueba.kuntur", "admin@prueba.kuntur")


@pytest.fixture(scope="module")
def ger(base: Apoyo) -> Usuario:
    return base.personal(pl.GERENTE)


@pytest.fixture(scope="module")
def ventas(base: Apoyo, ger: Usuario) -> SimpleNamespace:
    hoy = ahora_prueba(base).astimezone(LIMA).date()
    fn = base.funcion()
    fid = str(fn["funcion_id"])

    def compra(etiquetas: list[str], tipos: list[str] | None, medio: str) -> dict[str, Any]:
        (u,) = con_pase(base, fid, prefijo="panel")
        return completada(base, u, fid, etiquetas, tipos, medio)

    c1 = compra(["A-1", "A-2"], None, "yape")
    c2 = compra(["B-1", "B-2"], ["adulto", "nino"], "tarjeta")
    # Una funcion de la semilla con pronostico, en la semana de cine siguiente (pronostico vs real).
    semana = pn.jueves_de_la_semana_siguiente(ahora_prueba(base))
    filas = items(pn.funciones(ger, semana, base.sede_id("LOL")))
    assert filas, "la semilla trae pronostico para LOL (V03 §3.6)"
    pronosticada = filas[0]
    pid = str(pronosticada["funcion_id"])
    (u3,) = con_pase(base, pid, prefijo="panel-pron")
    # El segmento E-1..E-4 completo: con 3 quedaria E-4 aislado (RN-11, duda 345 de la implementadora).
    c3 = completada(base, u3, pid, ["E-1", "E-2", "E-3", "E-4"], None, "yape")
    # Una compra iniciada y sin pagar no es una venta.
    _u4, c4, _ = nueva(base, ("C-1",), fn=fn, prefijo="panel-ini")
    inicio_fn = esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)["inicia_en"]
    return SimpleNamespace(hoy=hoy, semana=semana, c=[c1, c2, c3], iniciada=c4, pronosticada=pronosticada,
                           dia_fn=datetime.fromisoformat(inicio_fn).astimezone(LIMA).date())


def _lol(base: Apoyo) -> str:
    return base.sede_id("LOL")


def test_CA_RF_GER_12_1_ventas_por_dia_cuadran_con_las_compras(base: Apoyo, ger: Usuario, ventas: SimpleNamespace) -> None:
    p = pl.panel_ok(ger, desde=ventas.hoy.isoformat(), hasta=(ventas.hoy + timedelta(days=40)).isoformat(), sede_id=_lol(base))
    fila = pl.fila_con(p["ventas_por_dia"], ventas.hoy.isoformat())
    assert fila, f"ventas_por_dia no trae {ventas.hoy}: {p['ventas_por_dia']}"
    total = sum((Decimal(c["total"]) for c in ventas.c), Decimal(0))
    assert pl.dinero(pl.valor(fila, "total", "monto", "ventas", "importe")) == total, (fila, total)
    entradas = sum(len(c["entradas"]) for c in ventas.c)
    cuenta = pl.valor(fila, "compras", "entradas", "cantidad")
    assert int(cuenta) in (len(ventas.c), entradas), f"{fila}: {len(ventas.c)} compras, {entradas} entradas"


def test_CA_RF_GER_12_1_medios_de_pago_y_tipos_de_entrada(base: Apoyo, ger: Usuario, ventas: SimpleNamespace) -> None:
    p = pl.panel_ok(ger, desde=ventas.hoy.isoformat(), hasta=(ventas.hoy + timedelta(days=40)).isoformat(), sede_id=_lol(base))
    c1, c2, c3 = ventas.c
    esperados = {"yape": Decimal(c1["total"]) + Decimal(c3["total"]), "tarjeta": Decimal(c2["total"])}
    for medio, monto in esperados.items():
        fila = pl.fila_con(p["por_medio_de_pago"], medio)
        assert fila, f"por_medio_de_pago no trae {medio}: {p['por_medio_de_pago']}"
        assert pl.dinero(pl.valor(fila, "total", "monto", "importe", "valor")) == monto, (fila, monto)
    # A-1, A-2 + B-1 (adulto) + E-1..E-4: 7 adultos; B-2: 1 nino.
    for tipo, cantidad in {"adulto": 7, "nino": 1}.items():
        fila = pl.fila_con(p["por_tipo_entrada"], tipo)
        assert fila, f"por_tipo_entrada no trae {tipo}: {p['por_tipo_entrada']}"
        assert int(pl.valor(fila, "entradas", "cantidad", "vendidas", "unidades", "valor")) == cantidad, (fila, cantidad)


def test_CA_RF_GER_12_1_ocupacion_por_sede(base: Apoyo, ger: Usuario, ventas: SimpleNamespace) -> None:
    """El dia de la funcion propia (dia 20 o mas) LOL no tiene otra funcion: 4 vendidas de 150.
    Se acepta la ocupacion como fraccion o como porcentaje, y con o sin el asiento apartado de la
    compra iniciada (E07 §14 no define la ocupacion del panel; duda)."""
    dia = ventas.dia_fn.isoformat()
    p = pl.panel_ok(ger, desde=dia, hasta=dia)
    fila = pl.fila_con(p["ocupacion_por_sede"], _lol(base)) or pl.fila_con(p["ocupacion_por_sede"], "LOL")
    assert fila, f"ocupacion_por_sede no trae LOL: {p['ocupacion_por_sede']}"
    oc = pl.dinero(pl.valor(fila, "ocupacion", "porcentaje", "valor"))
    aceptadas = [Decimal(4) / 150, Decimal(5) / 150]
    assert any(abs(oc - a) < Decimal("0.001") or abs(oc - a * 100) < Decimal("0.1") for a in aceptadas), (
        f"{fila}: se esperaba 4/150 (vendidas) o 5/150 (con el apartado)")


def test_CA_RF_GER_12_1_pronostico_frente_a_lo_real(base: Apoyo, ger: Usuario, ventas: SimpleNamespace) -> None:
    p = pl.panel_ok(ger, desde=ventas.semana.isoformat(), hasta=(ventas.semana + timedelta(days=6)).isoformat(),
                    sede_id=_lol(base))
    f = ventas.pronosticada
    fila = pl.fila_con(p["pronostico_vs_real"], str(f["funcion_id"]))
    assert fila, f"pronostico_vs_real no trae la funcion {f['funcion_id']}: {str(p['pronostico_vs_real'])[:600]}"
    esperado = {pn.numero(f["ocupacion_esperada"]), pn.numero(f["entradas_esperadas"])}
    valor_esp = pn.numero(pl.valor(fila, "esperad", "pronostic"))
    assert valor_esp in esperado, f"{fila}: se esperaba uno de {esperado}"
    capacidad = pn.numero(f.get("capacidad") or 150)
    real = pn.numero(pl.valor(fila, "real", "vendid"))
    assert real == 4 or abs(real - Decimal(4) / capacidad) < Decimal("0.001"), f"{fila}: 4 entradas vendidas"


@pytest.mark.parametrize("correo", SIN_PANEL)
def test_E10_4_solo_gerencia_ve_el_panel(base: Apoyo, correo: str) -> None:
    esperar_error(pl.panel(base.personal(correo)), "SIN_PERMISO")


def test_E10_4_un_cliente_no_ve_el_panel(base: Apoyo) -> None:
    esperar_error(pl.panel(base.cliente_nuevo("panel-cli")), "SIN_PERMISO")
    esperar_error(pl.panel(Usuario()), "NO_AUTENTICADO")


def test_CA_RF_GER_12_1_el_panel_responde_sin_filtros(ger: Usuario, ventas: SimpleNamespace) -> None:
    esperar_estado(pl.panel(ger), 200)
