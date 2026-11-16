"""Fase 3, T-023: limites por monto (RN-22, RN-25).

Criterios: CA-RF-CLI-07-2 (Yape sobre el maximo) y CA-RF-CLI-26-2 (boleta
sobre S/ 700 sin DNI).

Con la semilla no se puede armar una compra de mas de S/ 700 ni de S/ 2 000:
10 asientos (RN-10) al techo mas alto (52,50, prime) suman 525,00 (duda 20).
Por eso cada prueba baja el parametro (`PUT /admin/parametros/{clave}`,
RF-GER-16) por debajo de una compra de 1 o 2 entradas, y al terminar lo
devuelve a su valor de E02 §10. Va en un archivo aparte porque cambia
parametros globales.

La cache de parametros (T-006) puede tardar hasta 10 s en reflejar el cambio
(duda 4): se espera ese maximo una sola vez tras cada cambio.
"""

from __future__ import annotations

from decimal import Decimal

import time
from collections.abc import Iterator

import pytest

from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids
from kc.compras import compra_de, crear, crear_ok, pagar
from kc.http import esperar_error, esperar_estado
from kc.simulador import TARJETA_APROBADA, YAPE_APROBADO, Simulador

pytestmark = pytest.mark.fase3

GERENTE = "gerente1@prueba.kuntur"
CACHE_PARAMETROS_SEG = 11  # duda 4: maximo tolerado para la cache de parametros


def _fijar(apoyo: Apoyo, clave: str, valor: int) -> None:
    esperar_estado(apoyo.personal(GERENTE).put(f"/admin/parametros/{clave}", json={"valor": valor}), 200)
    time.sleep(CACHE_PARAMETROS_SEG)  # tiempo real: cache en memoria de `api` (duda 4)


@pytest.fixture
def yape_max_10_soles(base: Apoyo) -> Iterator[None]:
    _fijar(base, "yape_max_cargo_centimos", 1000)
    yield
    _fijar(base, "yape_max_cargo_centimos", 200000)


@pytest.fixture
def dni_desde_10_soles(base: Apoyo) -> Iterator[None]:
    _fijar(base, "boleta_monto_dni_centimos", 1000)
    yield
    _fijar(base, "boleta_monto_dni_centimos", 70000)


def test_CA_RF_CLI_07_2_yape_sobre_el_maximo_es_monto_excede_limite_y_con_tarjeta_se_completa(
    base: Apoyo, sim: Simulador, yape_max_10_soles: None
) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["E-1"]))
    c = crear_ok(u, ap)
    # El criterio solo pide superar el maximo (S/ 10,00). El monto exacto depende del dia y
    # la hora de la funcion (V03 §3.4: lunes a miercoles, sabado noche; duda 170 de la
    # implementadora), asi que no se fija.
    assert Decimal(c["total"]) > Decimal("10.00"), c

    r, _ = pagar(u, c["id"], "yape", YAPE_APROBADO, sim=sim)
    esperar_error(r, "MONTO_EXCEDE_LIMITE")
    assert sim.cargos_de(c["codigo"]) == [], "no debe llegar a la pasarela"

    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_APROBADA, sim=sim)
    esperar_estado(r, 200)
    assert compra_de(r)["estado"] == "completada", r.text


def test_CA_RF_CLI_26_2_boleta_sobre_el_limite_sin_dni_es_documento_requerido(
    base: Apoyo, dni_desde_10_soles: None
) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["F-1", "F-2"]))  # 36,00 > 10,00
    esperar_error(crear(u, ap, comprobante={"tipo": "boleta", "dni": None}), "DOCUMENTO_REQUERIDO")
    # Con DNI la misma compra se crea (control).
    crear_ok(u, ap, comprobante={"tipo": "boleta", "dni": "12345678"})


def test_CA_RF_CLI_26_2_boleta_bajo_el_limite_no_pide_dni(base: Apoyo) -> None:
    """Con el valor por defecto (S/ 700), una compra de S/ 18 no pide DNI."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["G-1"]))
    crear_ok(u, ap, comprobante={"tipo": "boleta", "dni": None})
