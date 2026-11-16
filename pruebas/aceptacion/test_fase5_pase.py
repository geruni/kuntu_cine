"""Fase 5, T-036: el pase se verifica en el servidor (E09 §6.6; E08 §3.1; E14 CB-35, CB-37).

No mueve el reloj. La prueba de Redis en pausa (`docker compose pause redis`, V03 §1)
va al final y reanuda Redis siempre en un `finally`.

Nota: el `simulador` guarda su estado en el mismo Redis (E11 §2.1, base 1). Con Redis
en pausa tambien se cae la pasarela simulada; por eso "las compras ya en curso siguen"
(CB-37) no se puede probar aqui (duda 64).
"""

from __future__ import annotations

import subprocess
import time
from types import SimpleNamespace

import httpx
import pytest

from kc import config, fila
from kc.apoyo import Apoyo
from kc.asientos import ambito, apartar, con_pase, ids, mapa
from kc.compras import completada, esperar_listo
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado
from kc.sse import Canal

pytestmark = pytest.mark.fase5


@pytest.fixture(scope="module")
def prev(base: Apoyo) -> SimpleNamespace:
    fid = base.funcion_id("fn_preventa")
    return SimpleNamespace(fid=fid, ambito=ambito(fid), sala=mapa(con_pase(base, fid)[0], fid))


# --- CA-RNF-ESP-05-1 (CB-35) ----------------------------------------------------------------------
def test_CA_RNF_ESP_05_1_sin_pase_mapa_apartar_sugerencias_y_sse_dan_PASE_REQUERIDO(
    base: Apoyo, prev: SimpleNamespace
) -> None:
    u = base.cliente_nuevo("pase-sin")
    esperar_error(u.get(f"/funciones/{prev.fid}/mapa"), "PASE_REQUERIDO")
    esperar_error(apartar(u, prev.fid, ids(prev.sala, ["H-1"])), "PASE_REQUERIDO")
    esperar_error(
        u.post(f"/funciones/{prev.fid}/sugerencias", json={"cantidad": 2, "preferencia": "centro"}), "PASE_REQUERIDO"
    )
    canal = Canal(u, f"funcion:{prev.fid}")
    try:
        assert (canal.estado_http, canal.codigo_error) == (403, "PASE_REQUERIDO"), (canal.estado_http, canal.codigo_error)
    finally:
        canal.cerrar()

    # Control: con pase, las mismas llamadas responden (la prueba no es vacia).
    base.pases(prev.ambito, [str(u.datos["cuenta_id"])])
    mapa(u, prev.fid)
    esperar_estado(u.post(f"/funciones/{prev.fid}/sugerencias", json={"cantidad": 2, "preferencia": "centro"}), 200)


def test_CA_RNF_ESP_05_1_comprar_una_reventa_sin_pase_da_PASE_REQUERIDO(base: Apoyo, prev: SimpleNamespace) -> None:
    """Espera T-040 (`POST /reventas`)."""
    (vendedor,) = con_pase(base, prev.fid, prefijo="pase-vende")
    c = completada(base, vendedor, prev.fid, ["H-12", "H-13", "H-14", "H-15"])
    e = c["entradas"][0]
    oferta = esperar_estado(vendedor.post("/reventas", json={"entrada_id": e["id"], "precio": e["precio"]}), 201)
    oferta = oferta.get("oferta", oferta)
    comprador = base.cliente_nuevo("pase-compra")
    r = comprador.post(f"/reventas/{oferta['id']}/compras", json={"comprobante": {"tipo": "boleta", "dni": None}})
    esperar_error(r, "PASE_REQUERIDO")


# --- CA-RNF-ESP-05-2 (CB-37). Redis en pausa: va al final ------------------------------------------
def _compose(*args: str) -> None:
    subprocess.run(["docker", "compose", *args], cwd=config.RAIZ_REPO, check=True, capture_output=True, timeout=60)


def _503_con_retry_after(r: httpx.Response | None, que: str) -> None:
    assert r is not None, f"{que}: sin respuesta (tiempo agotado)"
    assert r.status_code == 503, f"{que}: se esperaba 503{describir(r)}"
    assert r.headers.get("retry-after"), f"{que}: 503 sin Retry-After{describir(r)}"


def _pedir(accion: object) -> tuple[httpx.Response | None, float]:
    t0 = time.monotonic()
    try:
        return accion(), time.monotonic() - t0  # type: ignore[operator]
    except httpx.TimeoutException:
        return None, time.monotonic() - t0


def test_CA_RNF_ESP_05_2_con_redis_en_pausa_la_preventa_falla_cerrada_y_general_abierta(
    base: Apoyo, prev: SimpleNamespace
) -> None:
    (con_pase_prev,) = con_pase(base, prev.fid, prefijo="pase-redis")
    mapa(con_pase_prev, prev.fid)  # control: con Redis sano, 200
    nuevo = base.cliente_nuevo("pase-redis-nuevo")
    fn_general = base.funcion()
    sin_pase_general = base.cliente_nuevo("pase-redis-gen")

    _compose("pause", "redis")
    try:
        time.sleep(2)  # tiempo real: deja vencer la cache de 1 s del estado en el proxy
        tiempos: dict[str, float] = {}
        for que, accion in (
            ("POST turnos", lambda: fila.pedir_turno(nuevo, prev.ambito)),
            ("GET turnos/mio", lambda: fila.mio(con_pase_prev, prev.ambito)),
            ("GET estado", lambda: fila.estado(prev.ambito, Usuario(etiqueta="redis"))),
            ("GET mapa con pase", lambda: con_pase_prev.get(f"/funciones/{prev.fid}/mapa")),
        ):
            r, s = _pedir(accion)
            tiempos[que] = round(s, 2)
            _503_con_retry_after(r, que)
        # Ambito general: falla abierta (E09 §6.6): verificar_pase devuelve verdadero.
        r, s = _pedir(lambda: sin_pase_general.get(f"/funciones/{fn_general['funcion_id']}/mapa"))
        tiempos["GET mapa general sin pase"] = round(s, 2)
        assert r is not None and r.status_code == 200, f"general debe fallar abierta (mapa 200): {r and describir(r)}"
        print(f"segundos por peticion con Redis en pausa: {tiempos}")
    finally:
        _compose("unpause", "redis")
        esperar_listo(60)
    # Al volver Redis, el que tenia pase vuelve a ver el mapa.
    assert codigo(con_pase_prev.get(f"/funciones/{prev.fid}/mapa")) is None
