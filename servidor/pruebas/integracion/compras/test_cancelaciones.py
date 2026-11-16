"""Cancelacion de una funcion con PostgreSQL, Redis y el simulador reales (T-041; E09 §8; RN-29;
CB-06, CB-60, CB-61).

Lo que importa aqui: que la cancelacion sea idempotente compra por compra (el evento entregado dos
veces y un corte a la mitad dejan exactamente una opcion y un aviso por compra) y que dos
decisiones sobre la misma opcion a la vez (dos elecciones, o una eleccion y el trabajo de las
48 h) terminen en un solo reembolso.
"""

import asyncio
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text

from kuntur.compras import cancelacion
from kuntur.plataforma import outbox
from pruebas.integracion.compras.test_compras import _sin_violaciones
from pruebas.integracion.compras.test_compras import _uno as uno
from pruebas.integracion.compras.test_comprobantes import _completada, _trabajo
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

OPERACIONES = "operaciones.lol@prueba.kuntur"


async def _fn_normal(sistema: Sistema) -> str:
    return str((await sistema.semilla())["funciones"]["fn_normal"])


async def _cancelar(sistema: Sistema, fid: str) -> dict[str, Any]:
    ope = await sistema.personal(OPERACIONES)
    r = await ope.post(f"/admin/funciones/{fid}/cancelacion", json={"motivo": "Sin luz"})
    assert r.status_code == 202, r.text
    return dict(r.json())


async def _evento(sistema: Sistema, fid: str) -> outbox.Evento:
    async with sistema.bd.transaccion() as s:
        f = (
            await s.execute(
                text(
                    "SELECT id, tipo, agregado_id, datos, traza_id, creado_en, intentos "
                    "FROM outbox_evento WHERE tipo = 'funcion.cancelada' AND agregado_id = :f"
                ),
                {"f": fid},
            )
        ).one()
    return outbox.Evento(f.id, f.tipo, f.agregado_id, f.datos, f.traza_id, f.creado_en, f.intentos)


async def _entregar(sistema: Sistema, evento: outbox.Evento) -> None:
    """Una entrega del evento a los suscriptores de compras, como lo haria el despachador."""
    async with sistema.bd.transaccion() as s:
        await cancelacion.al_cancelar_funcion(s, evento)


async def _conteos(sistema: Sistema, compra_id: str, cuenta_id: str) -> tuple[int, int, int]:
    opciones = await uno(
        sistema, "SELECT count(*) FROM opcion_cancelacion WHERE compra_id = :c", c=compra_id
    )
    avisos = await uno(
        sistema,
        "SELECT count(*) FROM notificacion WHERE cuenta_id = :c AND tipo = 'funcion.cancelada'",
        c=cuenta_id,
    )
    correos = await uno(
        sistema,
        "SELECT count(*) FROM correo_saliente WHERE cuenta_id = :c "
        "AND plantilla = 'funcion_cancelada'",
        c=cuenta_id,
    )
    return int(opciones), int(avisos), int(correos)


async def _cuenta(sistema: Sistema, compra_id: str) -> str:
    return str(await uno(sistema, "SELECT cuenta_id FROM compra WHERE id = :c", c=compra_id))


async def test_dos_entregas_y_un_corte_dejan_una_opcion_y_un_aviso_por_compra(
    sistema: Sistema, simulador: Simulador, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CB-61 y CB-06. La primera entrega se corta en la segunda compra (falla a mitad); la
    segunda termina; la tercera (y el despachador real) no cambian nada."""
    fid = await _fn_normal(sistema)
    compradores = []
    for i, etiqueta in enumerate(["A-1", "B-1", "C-1"]):
        n, c = await _completada(sistema, simulador, f"cx.idem{i}@prueba.kuntur", [etiqueta])
        compradores.append((n, c, await _cuenta(sistema, c["id"])))
    # La primera tiene una entrada en reventa: debe recorrer en_reventa → vigente → anulada.
    n0, c0, _ = compradores[0]
    (e0,) = c0["entradas"]
    r = await n0.post("/reventas", json={"entrada_id": e0["id"], "precio": "18.00"})
    assert r.status_code == 201, r.text
    oferta_id = r.json()["id"]

    respuesta = await _cancelar(sistema, fid)
    assert respuesta == {"funcion_id": fid, "estado": "cancelada", "compras_afectadas": 3}
    evento = await _evento(sistema, fid)

    real = cancelacion._opcion_para
    vistas: list[UUID] = []

    async def cortada(entorno: Any, compra_id: UUID, *args: Any) -> None:
        vistas.append(compra_id)
        if len(vistas) == 2:
            raise RuntimeError("corte simulado")
        await real(entorno, compra_id, *args)

    monkeypatch.setattr(cancelacion, "_opcion_para", cortada)
    with pytest.raises(cancelacion.CancelacionIncompleta):
        await _entregar(sistema, evento)
    hechas = await uno(
        sistema, "SELECT count(*) FROM opcion_cancelacion WHERE funcion_id = :f", f=fid
    )
    assert hechas == 2  # la que fallo no quedo a medias: su transaccion se revirtio entera
    monkeypatch.setattr(cancelacion, "_opcion_para", real)

    await _entregar(sistema, evento)
    await _entregar(sistema, evento)
    await _trabajo(sistema, "despachar_outbox")
    for _, c, cuenta in compradores:
        assert await _conteos(sistema, c["id"], cuenta) == (1, 1, 1), c["id"]
    invariantes = (await sistema.http.get("/api/prueba/invariantes")).json()
    assert invariantes == {"ok": True}, invariantes
    estados = await uno(
        sistema,
        "SELECT array_agg(DISTINCT estado || ':' || motivo_anulacion) FROM entrada "
        "WHERE funcion_id = :f",
        f=fid,
    )
    assert estados == ["anulada:funcion_cancelada"]
    assert await uno(sistema, "SELECT estado FROM oferta_reventa WHERE id = :o", o=oferta_id) == (
        "retirada"
    )
    # El asiento queda libre (INV-02): una funcion cancelada no tiene asientos vendidos.
    vendidos = await uno(
        sistema,
        "SELECT count(*) FROM asiento_funcion WHERE funcion_id = :f AND estado = 'vendido'",
        f=fid,
    )
    assert vendidos == 0
    # Cancelarla otra vez no se puede (E07 §12).
    ope = await sistema.personal(OPERACIONES)
    r = await ope.post(f"/admin/funciones/{fid}/cancelacion", json={"motivo": "otra vez"})
    assert r.json()["codigo"] == "ESTADO_INVALIDO"


async def _opcion_de(sistema: Sistema, simulador: Simulador, correo: str) -> tuple[Navegador, Any]:
    fid = await _fn_normal(sistema)
    n, c = await _completada(sistema, simulador, correo, ["D-1", "D-2"])
    await _cancelar(sistema, fid)
    await _trabajo(sistema, "despachar_outbox")
    (o,) = (await n.get("/yo/opciones-cancelacion")).json()["items"]
    assert o["compra_id"] == c["id"] and o["estado"] == "pendiente", o
    assert o["monto"] == c["total"]
    return n, o


async def _reembolsos(sistema: Sistema, opcion_id: str) -> list[int]:
    montos = await uno(
        sistema,
        "SELECT coalesce(array_agg(monto_centimos), '{}') FROM reembolso "
        "WHERE clave_idempotencia = :k",
        k=f"funcion:{opcion_id}",
    )
    return list(montos)


async def test_elegir_reembolso_dos_veces_a_la_vez_da_un_solo_reembolso(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, o = await _opcion_de(sistema, simulador, "cx.doble@prueba.kuntur")
    rs = await asyncio.gather(
        *(
            n.post(f"/opciones-cancelacion/{o['id']}/eleccion", json={"eleccion": "reembolso"})
            for _ in range(2)
        )
    )
    assert sorted(r.status_code for r in rs) == [200, 409], [r.text for r in rs]
    perdedora = next(r for r in rs if r.status_code == 409).json()
    assert perdedora["codigo"] == "ESTADO_INVALIDO"
    assert len(await _reembolsos(sistema, o["id"])) == 1
    await _sin_violaciones(sistema)


async def test_el_trabajo_de_las_48_h_contra_una_eleccion(
    sistema: Sistema, simulador: Simulador
) -> None:
    """Antes del plazo, la eleccion gana y el trabajo no hace nada; despues, el trabajo gana y la
    eleccion es FUERA_DE_PLAZO. En los dos casos, a la vez, un solo reembolso."""
    n, o = await _opcion_de(sistema, simulador, "cx.trabajo@prueba.kuntur")
    entorno = sistema.app.state.compras
    pedido = {"eleccion": "reembolso"}
    r, _ = await asyncio.gather(
        n.post(f"/opciones-cancelacion/{o['id']}/eleccion", json=pedido),
        cancelacion.resolver_opciones_cancelacion(entorno),
    )
    assert r.status_code == 200 and r.json()["estado"] == "reembolso_elegido", r.text
    assert len(await _reembolsos(sistema, o["id"])) == 1

    # Otra funcion, otra opcion: ahora se deja vencer.
    n2, o2 = await _opcion_de_fn_segunda(sistema, simulador)
    await sistema.avanzar(48 * 3600 + 60)
    r, _ = await asyncio.gather(
        n2.post(f"/opciones-cancelacion/{o2['id']}/eleccion", json=pedido),
        cancelacion.resolver_opciones_cancelacion(entorno),
    )
    assert r.json()["codigo"] in ("FUERA_DE_PLAZO", "ESTADO_INVALIDO"), r.text
    await cancelacion.resolver_opciones_cancelacion(entorno)  # otra vez: no duplica
    estado = await uno(sistema, "SELECT estado FROM opcion_cancelacion WHERE id = :o", o=o2["id"])
    assert estado == "reembolso_automatico"
    assert len(await _reembolsos(sistema, o2["id"])) == 1


async def _opcion_de_fn_segunda(sistema: Sistema, simulador: Simulador) -> tuple[Navegador, Any]:
    """Como ``_opcion_de`` pero en ``fn_segunda`` (fn_normal ya esta cancelada)."""
    fid = str((await sistema.semilla())["funciones"]["fn_segunda"])
    n, _ = await _completada_en(sistema, simulador, "cx.vence@prueba.kuntur", fid, ["A-5"])
    await _cancelar(sistema, fid)
    await _trabajo(sistema, "despachar_outbox")
    (o,) = (await n.get("/yo/opciones-cancelacion")).json()["items"]
    return n, o


async def _completada_en(
    sistema: Sistema, simulador: Simulador, correo: str, fid: str, etiquetas: list[str]
) -> tuple[Navegador, Any]:
    import uuid

    from pruebas.integracion.compras.test_compras import _cliente

    n, _ = await _cliente(sistema, correo)
    mapa = (await n.get(f"/funciones/{fid}/mapa")).json()
    ids = [a["id"] for a in mapa["asientos"] if a["etiqueta"] in etiquetas]
    r = await n.post("/apartados", json={"funcion_id": fid, "asiento_ids": ids})
    assert r.status_code == 201, r.text
    ap = r.json()
    r = await n.post(
        "/compras",
        json={
            "apartado_id": ap["id"],
            "items": [
                {"asiento_id": a["asiento_id"], "tipo_entrada": "adulto"} for a in ap["asientos"]
            ],
            "comprobante": {"tipo": "boleta", "dni": None},
        },
    )
    assert r.status_code == 201, r.text
    r = await n.post(
        f"/compras/{r.json()['id']}/pagos",
        json={"medio": "tarjeta", "token": simulador.token_tarjeta("aprobado")},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    return n, r.json()


async def test_cambio_de_funcion_sin_cobro_y_asiento_ocupado(
    sistema: Sistema, simulador: Simulador
) -> None:
    """S-21 y CB-60: un asiento ocupado deja la opcion pendiente; el cambio emite entradas nuevas
    en la destino con ``entrada_origen_id``, del mismo tipo y precio, y no cobra."""
    n, o = await _opcion_de(sistema, simulador, "cx.cambio@prueba.kuntur")
    segunda = str((await sistema.semilla())["funciones"]["fn_segunda"])
    await _completada_en(sistema, simulador, "cx.ocupa@prueba.kuntur", segunda, ["E-1"])
    mapa = (await n.get(f"/funciones/{segunda}/mapa")).json()
    por_etiqueta = {a["etiqueta"]: a["id"] for a in mapa["asientos"]}
    ruta = f"/opciones-cancelacion/{o['id']}/eleccion"
    cambio = {"eleccion": "cambio", "funcion_destino_id": segunda}
    r = await n.post(
        ruta, json={**cambio, "asiento_ids": [por_etiqueta["E-1"], por_etiqueta["E-2"]]}
    )
    assert r.json()["codigo"] == "ASIENTO_NO_DISPONIBLE", r.text
    r = await n.post(ruta, json={**cambio, "asiento_ids": [por_etiqueta["F-1"]]})
    assert r.json()["codigo"] == "VALIDACION", r.text
    cobros = await uno(sistema, "SELECT count(*) FROM intento_pago")
    r = await n.post(
        ruta, json={**cambio, "asiento_ids": [por_etiqueta["F-1"], por_etiqueta["F-2"]]}
    )
    assert r.status_code == 200 and r.json()["estado"] == "cambio_elegido", r.text
    assert r.json()["funcion_destino_id"] == segunda
    assert await uno(sistema, "SELECT count(*) FROM intento_pago") == cobros
    compra = (await n.get(f"/compras/{o['compra_id']}")).json()
    nuevas = [e for e in compra["entradas"] if e["estado"] == "vigente"]
    assert sorted(e["asiento_etiqueta"] for e in nuevas) == ["F-1", "F-2"]
    origenes = await uno(
        sistema,
        "SELECT array_agg(entrada_origen_id::text ORDER BY entrada_origen_id) FROM entrada "
        "WHERE compra_id = :c AND estado = 'vigente'",
        c=o["compra_id"],
    )
    assert origenes == sorted(o["entradas"])
    # Otra eleccion sobre la misma opcion ya no se puede.
    r = await n.post(ruta, json={"eleccion": "reembolso"})
    assert r.json()["codigo"] == "ESTADO_INVALIDO"
    await _sin_violaciones(sistema)
