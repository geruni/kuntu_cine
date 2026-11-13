"""Fase 0, T-006: parametros y auditoria.

CA-RF-GER-16-1 necesita apartar asientos (T-018, fase 2): hasta entonces
falla por "no implementado", no por un error del codigo de T-006.
"""

from __future__ import annotations

import json
import time

import pytest

from kc.apoyo import Apoyo
from kc.flujos import fecha
from kc.http import Usuario, codigo, esperar_error, esperar_estado, items

pytestmark = pytest.mark.fase0

GERENTE = "gerente1@prueba.kuntur"
CAJERO = "cajero.lol@prueba.kuntur"


def _parametro(gerente: Usuario, clave: str) -> object:
    cuerpo = esperar_estado(gerente.get("/admin/parametros"), 200)
    lista = cuerpo if isinstance(cuerpo, list) else cuerpo.get("items", cuerpo)
    if isinstance(lista, dict):  # forma {clave: valor}
        return lista[clave]
    for p in lista:
        if p.get("clave") == clave:
            return p.get("valor")
    raise AssertionError(f"GET /admin/parametros no trae {clave}")


def _dos_asientos_libres(cliente: Usuario, funcion_id: str, fila: str) -> list[str]:
    mapa = esperar_estado(cliente.get(f"/funciones/{funcion_id}/mapa"), 200)
    libres = [
        a for a in mapa["asientos"]
        if a["fila"] == fila and a["estado"] == "libre" and a["tipo"] == "regular"
    ]
    libres.sort(key=lambda a: a["numero"])
    # Los dos primeros de la fila: no dejan un asiento aislado (RN-11).
    return [libres[0]["id"], libres[1]["id"]]


def test_CA_RF_GER_16_1_apartado_duracion_seg_aplica_sin_reiniciar_y_se_audita(base: Apoyo) -> None:
    gerente = base.personal(GERENTE)
    r = gerente.put("/admin/parametros/apartado_duracion_seg", json={"valor": 120})
    esperar_estado(r, 200)
    assert int(_parametro(gerente, "apartado_duracion_seg")) == 120  # type: ignore[call-overload]

    cliente = base.cliente_nuevo("ger16")
    base.pases("general", [cliente.datos["cuenta_id"]])
    fn = base.funcion_id("fn_normal")

    # "Lectura con cache corta" (T-006): se tolera que la primera lectura tarde
    # unos segundos en ver el valor nuevo; nunca se reinicia nada.
    limite = time.monotonic() + 10
    filas = iter("ABCDEFGH")
    while True:
        asientos = _dos_asientos_libres(cliente, fn, next(filas))
        apartado = esperar_estado(
            cliente.post("/apartados", json={"funcion_id": fn, "asiento_ids": asientos}), 201
        )
        duracion = (fecha(apartado["vence_en"]) - fecha(apartado["creado_en"])).total_seconds()
        if duracion == 120 or time.monotonic() > limite:
            break
        esperar_estado(cliente.delete(f"/apartados/{apartado['id']}"), 204)
    assert duracion == 120, f"vence_en - creado_en = {duracion} s, se esperaba 120"

    aud = esperar_estado(
        gerente.get("/admin/auditoria", params={"accion": "parametro.modificado"}), 200
    )
    registros = [
        a for a in items(aud)
        if a["accion"] == "parametro.modificado" and "apartado_duracion_seg" in json.dumps(a)
    ]
    assert registros, "el cambio de apartado_duracion_seg no quedo en auditoria"


def test_CA_RF_GER_16_2_valor_fuera_de_rango_da_validacion(base: Apoyo) -> None:
    gerente = base.personal(GERENTE)
    antes = _parametro(gerente, "max_asientos_por_compra")
    esperar_error(gerente.put("/admin/parametros/max_asientos_por_compra", json={"valor": 0}), "VALIDACION")
    assert _parametro(gerente, "max_asientos_por_compra") == antes


def test_CA_RF_GER_16_2_cajero_no_puede_cambiar_parametros(base: Apoyo) -> None:
    cajero = base.personal(CAJERO)
    r = cajero.put("/admin/parametros/max_asientos_por_compra", json={"valor": 8})
    esperar_error(r, "SIN_PERMISO")
    esperar_error(cajero.get("/admin/parametros"), "SIN_PERMISO")


def test_CA_RF_GER_16_2_cliente_no_puede_cambiar_parametros(base: Apoyo) -> None:
    cliente = base.cliente_nuevo("ger16c")
    r = cliente.put("/admin/parametros/max_asientos_por_compra", json={"valor": 8})
    assert codigo(r) == "SIN_PERMISO", r.text
