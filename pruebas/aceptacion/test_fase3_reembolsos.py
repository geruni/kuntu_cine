"""Fase 3, T-025: cancelacion por el cliente y reembolsos.

Criterios: CA-RF-CLI-16-1, 16-2 (+ CB-29). Las filas F03 y F16 a F18 estan en
`test_fase3_fallas.py` y CA-RF-CLI-08-2 tambien.

La prueba del limite exacto adelanta el reloj unos 20 dias: va al final del
archivo y reinicia el escenario antes.
"""

from __future__ import annotations

import math
from datetime import timedelta

import pytest

from kc.apoyo import Apoyo
from kc.asientos import con_pase, estados
from kc.compras import centimos, completada, completar_reembolsos, nueva, obtener
from kc.flujos import ahora_prueba, fecha
from kc.http import Usuario, describir, esperar_error, esperar_estado
from kc.simulador import Simulador

pytestmark = pytest.mark.fase3

PLAZO = timedelta(minutes=120)  # E02 §10, reembolso_plazo_min


def test_CA_RF_CLI_16_1_cancelar_anula_libera_y_reembolsa_el_100_por_ciento(base: Apoyo, sim: Simulador) -> None:
    fid = base.funcion_id("fn_normal")
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["C-1", "C-2"], medio="tarjeta")

    r = u.post(f"/compras/{c['id']}/cancelacion")
    cancelada = esperar_estado(r, 200)
    cancelada = cancelada.get("compra", cancelada)
    assert {e["estado"] for e in cancelada["entradas"]} == {"anulada"}, cancelada["entradas"]
    assert all(e["token_qr"] is None for e in cancelada["entradas"]), "una entrada anulada no muestra QR (E07 §7)"
    (mirador,) = con_pase(base, fid)
    assert estados(mirador, fid, ["C-1", "C-2"]) == {"C-1": "libre", "C-2": "libre"}  # RN-30

    assert len(cancelada["reembolsos"]) == 1, cancelada["reembolsos"]
    re = cancelada["reembolsos"][0]
    assert re["motivo"] == "cancelacion_cliente", re
    assert centimos(re["monto"]) == centimos(c["total"]), (re, c["total"])
    assert re["medio"] == "tarjeta", re  # al mismo medio de pago (RN-27)

    final = completar_reembolsos(base, u, c["id"])
    assert final["estado"] == "reembolsada"
    assert final["reembolsos"][0]["estado"] == "completado", final["reembolsos"]
    cargo = sim.cargos_de(c["codigo"])
    assert len(cargo) == 1 and len(sim.reembolsos_de_cargos(cargo)) == 1
    assert sim.reembolsos_de_cargos(cargo)[0]["monto_centimos"] == centimos(c["total"])


def test_CA_RF_CLI_16_1_cancelar_dos_veces_es_estado_invalido(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["D-1"])
    esperar_estado(u.post(f"/compras/{c['id']}/cancelacion"), 200)
    esperar_error(u.post(f"/compras/{c['id']}/cancelacion"), "ESTADO_INVALIDO")  # ninguna entrada vigente


def test_CA_RF_CLI_16_1_una_compra_iniciada_no_se_cancela(base: Apoyo) -> None:
    u, c, _ = nueva(base, ("E-1",))
    esperar_error(u.post(f"/compras/{c['id']}/cancelacion"), "ESTADO_INVALIDO")


def test_CA_RF_CLI_16_1_otra_persona_no_puede_cancelar(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["F-1"])
    esperar_error(base.cliente_nuevo("ajeno").post(f"/compras/{c['id']}/cancelacion"), "NO_ENCONTRADO")
    assert obtener(u, c["id"])["estado"] == "completada"


def test_CA_RF_CLI_16_2_fn_pronto_a_90_min_es_fuera_de_plazo(base: Apoyo) -> None:
    fid = base.funcion_id("fn_pronto")
    (u,) = con_pase(base, fid)
    c = completada(base, u, fid, ["G-1"])
    esperar_error(u.post(f"/compras/{c['id']}/cancelacion"), "FUERA_DE_PLAZO")
    assert {e["estado"] for e in obtener(u, c["id"])["entradas"]} == {"vigente"}


def _avanzar_hasta(apoyo: Apoyo, instante_objetivo: float) -> None:
    """Adelanta el reloj de prueba a `instante_objetivo` (segundos Unix) con
    precision de 1 s: el desfase es entero y el reloj sigue corriendo (duda 28)."""
    falta = instante_objetivo - ahora_prueba(apoyo).timestamp()
    if falta > 0:
        apoyo.avanzar(math.ceil(falta))


def test_CA_RF_CLI_16_2_CB_29_a_120_min_se_acepta_y_a_119_min_59_s_no(base_fresco: Apoyo) -> None:
    fn = base_fresco.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base_fresco, fid, 2)
    ca = completada(base_fresco, a, fid, ["H-1"])
    cb = completada(base_fresco, b, fid, ["I-1"])
    inicia = fecha(esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)["inicia_en"])
    limite = (inicia - PLAZO).timestamp()

    # Un segundo antes del limite (lo mas cerca que permite un desfase entero).
    _avanzar_hasta(base_fresco, limite - 1.5)
    ahora = ahora_prueba(base_fresco).timestamp()
    assert ahora <= limite, f"el reloj quedo {ahora - limite:.1f} s pasado el limite"
    r = a.post(f"/compras/{ca['id']}/cancelacion")
    assert r.status_code == 200, describir(r)

    # 119 min 59 s antes del inicio: 1 s pasado el limite.
    _avanzar_hasta(base_fresco, limite + 1)
    esperar_error(b.post(f"/compras/{cb['id']}/cancelacion"), "FUERA_DE_PLAZO")
