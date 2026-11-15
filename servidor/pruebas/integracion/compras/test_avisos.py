"""Avisos de la pasarela y paso C de la conciliacion con PostgreSQL, Redis y el simulador reales
(T-024; E09 §5.5, §5.7 C y §5.7.1; E08 §5.3; RF-SIS-02, RNF-FIA-06).

El simulador de la sesion manda sus avisos a un puerto cerrado: aqui se firman como el (JSON
compacto, ``HMAC-SHA-256`` del cuerpo exacto) y se envian por ASGI.
"""

import hashlib
import hmac
import json
import time
import uuid
from typing import Any

import httpx
from sqlalchemy import text

from kuntur.plataforma.fallas import FallaInyectada
from pruebas.integracion.compras.test_compras import _compra, _pagar, _sin_violaciones, _uno
from pruebas.integracion.cuentas.conftest import Sistema
from pruebas.integracion.pagos.conftest import SECRETO_WEBHOOK, Simulador

RUTA = "/api/v1/webhooks/pasarela/simulada"


def _firmado(
    tipo: str, datos: dict[str, Any], *, secreto: str = SECRETO_WEBHOOK, edad_s: int = 0
) -> tuple[bytes, dict[str, str]]:
    cuerpo = json.dumps(
        {"id": f"evt_{uuid.uuid4().hex}", "tipo": tipo, "creado_en": None, "datos": datos},
        separators=(",", ":"),
    ).encode()
    t = int(time.time()) - edad_s
    v1 = hmac.new(secreto.encode(), f"{t}.".encode() + cuerpo, hashlib.sha256).hexdigest()
    return cuerpo, {"X-Sim-Firma": f"t={t},v1={v1}", "Content-Type": "application/json"}


async def _enviar(sistema: Sistema, cuerpo: bytes, cabeceras: dict[str, str]) -> httpx.Response:
    # Sin cookies ni CSRF, como la pasarela.
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=sistema.app), base_url="http://p"
    ) as c:
        return await c.post(RUTA, content=cuerpo, headers=cabeceras)


def _cargo_de(simulador: Simulador, codigo: str) -> dict[str, Any]:
    (cargo,) = [c for c in simulador.cargos() if c["referencia"] == codigo]
    return cargo


async def _muda(sistema: Sistema, simulador: Simulador, correo: str, etiquetas: list[str]) -> Any:
    """Compra con un cargo aprobado del que el servidor no supo nada: el proceso "cae" despues de
    cobrar (``abortar``) y el aviso del simulador va a un puerto cerrado."""
    n, c = await _compra(sistema, correo, etiquetas)
    r = await sistema.http.post(
        "/api/prueba/fallas", json={"puntos": {"despues_de_cobrar": "abortar:una_vez"}}
    )
    assert r.status_code == 200, r.text
    try:
        r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
        assert r.status_code == 500
    except FallaInyectada:
        pass  # ASGITransport relanza lo que en produccion es un 500
    actual = (await n.get(f"/compras/{c['id']}")).json()
    assert actual["estado"] == "iniciada" and actual["pago"]["estado"] == "en_proceso"
    return n, c, _cargo_de(simulador, c["codigo"])


async def test_aviso_valido_tres_veces_completa_una_sola_vez(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c, cargo = await _muda(sistema, simulador, "av.triple@prueba.kuntur", ["E-1", "E-2"])
    cuerpo, cabeceras = _firmado("cargo.aprobado", cargo)
    for _ in range(3):
        r = await _enviar(sistema, cuerpo, cabeceras)
        assert r.status_code == 200, r.text
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "completada" and len(final["entradas"]) == 2, final
    assert final["pago"]["estado"] == "aprobado"
    sql = "SELECT count(*) FROM webhook_pasarela WHERE procesado_en IS NOT NULL"
    assert await _uno(sistema, sql) == 1
    por = "SELECT resuelto_por FROM intento_pago WHERE compra_id = :c"
    assert await _uno(sistema, por, c=uuid.UUID(c["id"])) == "aviso"
    await _sin_violaciones(sistema)


async def test_avisos_con_firma_invalida_no_cambian_nada(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c, cargo = await _muda(sistema, simulador, "av.falso@prueba.kuntur", ["E-1", "E-2"])
    otro = _firmado("cargo.aprobado", cargo, secreto="otro-secreto")
    viejo = _firmado("cargo.aprobado", cargo, edad_s=600)  # fuera de la ventana de 300 s
    cuerpo, cabeceras = _firmado("cargo.aprobado", cargo)
    alterado = (cuerpo.replace(b'"aprobado"', b'"aprobado" ', 1), cabeceras)
    sin_firma = (cuerpo, {"Content-Type": "application/json"})
    for cuerpo_i, cabeceras_i in (otro, viejo, alterado, sin_firma):
        r = await _enviar(sistema, cuerpo_i, cabeceras_i)
        assert r.status_code == 401 and r.json()["codigo"] == "FIRMA_INVALIDA", r.text
    actual = (await n.get(f"/compras/{c['id']}")).json()
    assert actual["estado"] == "iniciada" and actual["pago"]["estado"] == "en_proceso"
    assert await _uno(sistema, "SELECT count(*) FROM webhook_pasarela") == 0
    r = await _enviar(sistema, *_firmado("cargo.aprobado", cargo))
    assert r.status_code == 200, r.text
    r = await sistema.http.post("/api/v1/webhooks/pasarela/mercadopago", content=b"{}")
    assert r.status_code == 404, r.text


async def test_aviso_de_rechazo_deja_la_compra_fallida(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c, cargo = await _muda(sistema, simulador, "av.rechazo@prueba.kuntur", ["E-1", "E-2"])
    # El simulador aprobo; se finge un aviso de rechazo definitivo (lo firma "la pasarela").
    rechazo = {**cargo, "estado": "rechazado", "motivo": "sospecha_fraude", "reintentable": False}
    r = await _enviar(sistema, *_firmado("cargo.rechazado", rechazo))
    assert r.status_code == 200, r.text
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "fallida" and final["pago"]["motivo_rechazo"] == "sospecha_fraude"


async def test_conciliar_paso_c_resuelve_el_aviso_perdido(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c, _ = await _muda(sistema, simulador, "av.perdido@prueba.kuntur", ["E-1", "E-2"])
    # Recien creado: el paso A aun no lo consulta (20 s); lo encuentra el paso C.
    assert (await sistema.http.post("/api/prueba/trabajos/conciliar_pagos")).status_code == 200
    final = (await n.get(f"/compras/{c['id']}")).json()
    assert final["estado"] == "completada", final
    por = "SELECT resuelto_por FROM intento_pago WHERE compra_id = :c"
    assert await _uno(sistema, por, c=uuid.UUID(c["id"])) == "conciliacion"
    await _sin_violaciones(sistema)


async def test_cargo_desconocido_crea_una_diferencia_y_un_reembolso(
    sistema: Sistema, simulador: Simulador
) -> None:
    async with httpx.AsyncClient(base_url=simulador.url, timeout=5) as c:
        r = await c.post(
            "/control/cargos", json={"monto_centimos": 3750, "referencia": "EXTERNO-1"}
        )
        r.raise_for_status()
        cargo = r.json().get("cargo", r.json())
    for _ in range(2):  # repetir la conciliacion no duplica nada
        assert (await sistema.http.post("/api/prueba/trabajos/conciliar_pagos")).status_code == 200
    # Y el aviso del mismo cargo (si la pasarela lo mandara) tampoco.
    assert (await _enviar(sistema, *_firmado("cargo.aprobado", cargo))).status_code == 200
    dif = "SELECT count(*) FROM diferencia_conciliacion WHERE referencia_pasarela = :r"
    assert await _uno(sistema, dif, r=cargo["id"]) == 1
    async with sistema.bd.transaccion() as s:
        filas = (
            await s.execute(
                text(
                    "SELECT r.motivo, r.monto_centimos, r.medio, r.estado, r.clave_idempotencia, "
                    "d.tipo, d.estado AS dif_estado FROM reembolso r "
                    "JOIN diferencia_conciliacion d ON d.id = r.diferencia_conciliacion_id"
                )
            )
        ).all()
    assert len(filas) == 1, filas
    (f,) = filas
    assert (f.motivo, f.monto_centimos, f.medio, f.estado) == (
        "pago_sin_compra",
        3750,
        "tarjeta",
        "pendiente",
    )
    assert f.clave_idempotencia == f"sin_compra:simulada:{cargo['id']}"
    assert (f.tipo, f.dif_estado) == ("pago_sin_compra", "abierta")
    eventos = "SELECT count(*) FROM outbox_evento WHERE tipo IN ('reembolso.solicitado', "
    eventos += "'conciliacion.diferencia_detectada')"
    assert await _uno(sistema, eventos) == 2
    accion = "SELECT count(*) FROM auditoria WHERE accion = 'reembolso.creado'"
    assert await _uno(sistema, accion) == 1
    # Mientras no se reembolse, el cuadre lo marca (lo envia procesar_reembolsos, T-025).
    cuadre = (await sistema.http.get("/api/prueba/cuadre-dinero")).json()
    assert [x["cargo_id"] for x in cuadre["cobros_sin_destino"]] == [cargo["id"]], cuadre
