"""Reventa con PostgreSQL, Redis y el simulador reales (T-040; E09 §11; E05 §2.5; CB-51 a CB-54).

Lo que importa aqui es la concurrencia: dos compradores a la vez (gana uno), y el finalizador
contra retirar y contra expirar (nunca dos entradas vivas del mismo asiento, INV-13 siempre).
"""

import asyncio
from datetime import timedelta
from typing import Any
from uuid import UUID

from kuntur.reventa import servicio as reventa
from pruebas.integracion.compras.test_compras import _cliente, _compra, _pagar, _sin_violaciones
from pruebas.integracion.compras.test_compras import _uno as uno
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador


async def _vendedor_con_oferta(
    sistema: Sistema, simulador: Simulador, correo: str, etiqueta: str
) -> tuple[Navegador, Any, Any, Any]:
    """Compra pagada de una entrada adulto de ``fn_normal`` (18,00) y su oferta a 18,00."""
    n, c = await _compra(sistema, correo, [etiqueta])
    r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    (entrada,) = r.json()["entradas"]
    r = await n.post("/reventas", json={"entrada_id": entrada["id"], "precio": "18.00"})
    assert r.status_code == 201, r.text
    return n, r.json(), entrada, c


async def _comprar(n: Navegador, oferta_id: str) -> Any:
    return await n.post(
        f"/reventas/{oferta_id}/compras", json={"comprobante": {"tipo": "boleta", "dni": None}}
    )


async def _vivas_del_asiento(sistema: Sistema, entrada_id: str) -> int:
    return int(
        await uno(
            sistema,
            "SELECT count(*) FROM entrada e JOIN entrada o ON o.funcion_id = e.funcion_id "
            "AND o.asiento_id = e.asiento_id WHERE o.id = :e "
            "AND e.estado IN ('vigente','en_reventa','usada')",
            e=entrada_id,
        )
    )


async def test_publicar_comision_y_entrada_sin_qr(sistema: Sistema, simulador: Simulador) -> None:
    n, oferta, entrada, c = await _vendedor_con_oferta(
        sistema, simulador, "rv.publica@prueba.kuntur", "A-1"
    )
    assert (oferta["precio"], oferta["comision"], oferta["neto"]) == ("18.00", "1.80", "16.20")
    (e,) = (await n.get(f"/compras/{c['id']}")).json()["entradas"]
    assert e["estado"] == "en_reventa" and e["token_qr"] is None
    assert e["oferta_reventa_id"] == oferta["id"] and e["revendible"] is False
    # La misma entrada no se publica dos veces (ya no esta vigente).
    r = await n.post("/reventas", json={"entrada_id": entrada["id"], "precio": "10.00"})
    assert r.json()["codigo"] == "NO_REVENDIBLE" and r.json()["datos"]["motivo"] == "estado"
    # Precio que no es multiplo de 0,50: VALIDACION, no una regla de RN-31.
    r = await n.post("/reventas", json={"entrada_id": entrada["id"], "precio": "10.25"})
    assert r.json()["codigo"] == "VALIDACION"
    tipos = await uno(
        sistema,
        "SELECT array_agg(tipo) FROM outbox_evento WHERE agregado_id = :o",
        o=oferta["id"],
    )
    assert tipos == ["oferta.publicada"]
    await _sin_violaciones(sistema)


async def test_dos_compradores_a_la_vez_gana_uno(sistema: Sistema, simulador: Simulador) -> None:
    """CB-51: el UPDATE condicional. La compra del perdedor se revierte con su transaccion."""
    _, oferta, _, _ = await _vendedor_con_oferta(
        sistema, simulador, "rv.carrera@prueba.kuntur", "A-1"
    )
    compradores = [(await _cliente(sistema, f"rv.carrera{i}@prueba.kuntur"))[0] for i in range(5)]
    rs = await asyncio.gather(*(_comprar(n, oferta["id"]) for n in compradores))
    estados = sorted(r.status_code for r in rs)
    assert estados == [201, 409, 409, 409, 409], [r.text for r in rs]
    assert {r.json()["codigo"] for r in rs if r.status_code == 409} == {"OFERTA_NO_DISPONIBLE"}
    compras_reventa = await uno(
        sistema, "SELECT count(*) FROM compra WHERE oferta_reventa_id = :o", o=oferta["id"]
    )
    assert compras_reventa == 1
    ganadora = next(r for r in rs if r.status_code == 201).json()
    assert await uno(
        sistema, "SELECT reserva_compra_id FROM oferta_reventa WHERE id = :o", o=oferta["id"]
    ) == UUID(ganadora["id"])


async def test_venta_completa_anula_emite_y_paga_al_vendedor_una_vez(
    sistema: Sistema, simulador: Simulador
) -> None:
    vendedor, oferta, original, c_vendedor = await _vendedor_con_oferta(
        sistema, simulador, "rv.vende@prueba.kuntur", "A-1"
    )
    comprador, _ = await _cliente(sistema, "rv.compra@prueba.kuntur")
    # El vendedor no compra su propia oferta (duda 77).
    r = await _comprar(vendedor, oferta["id"])
    assert r.json()["codigo"] == "OFERTA_NO_DISPONIBLE"
    r = await _comprar(comprador, oferta["id"])
    assert r.status_code == 201 and r.json()["origen"] == "reventa", r.text
    compra = r.json()
    r = await _pagar(comprador, compra["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    (nueva,) = r.json()["entradas"]
    assert nueva["estado"] == "vigente" and nueva["tipo_entrada"] == "adulto"
    assert nueva["asiento_etiqueta"] == original["asiento_etiqueta"]
    assert await _vivas_del_asiento(sistema, original["id"]) == 1
    origen = await uno(
        sistema, "SELECT entrada_origen_id FROM entrada WHERE id = :e", e=nueva["id"]
    )
    assert origen == UUID(original["id"])
    # T3 otra vez (conciliar_pagos paso B): no hace nada; el pago al vendedor no se duplica.
    from kuntur.compras import flujo

    await flujo.emitir(sistema.app.state.compras, UUID(compra["id"]))
    pagos = await uno(
        sistema,
        "SELECT array_agg(monto_centimos) FROM reembolso WHERE clave_idempotencia = :k "
        "AND motivo = 'pago_a_vendedor_reventa' AND compra_id = :c AND oferta_reventa_id = :o",
        k=f"reventa:{oferta['id']}",
        c=c_vendedor["id"],
        o=oferta["id"],
    )
    assert pagos == [1620]
    estado = (await vendedor.get(f"/compras/{c_vendedor['id']}")).json()["estado"]
    assert estado == "completada"
    await _sin_violaciones_sin_cuadre(sistema)


async def _sin_violaciones_sin_cuadre(sistema: Sistema) -> None:
    """Los invariantes; el cuadre espera a que el pago al vendedor se complete (no se fuerza)."""
    r = await sistema.http.get("/api/prueba/invariantes")
    assert r.json() == {"ok": True}, r.json()


async def _soltar_reserva(sistema: Sistema, oferta_id: str) -> None:
    """La reserva vencio pero la compra aun puede pagarse (su ``vence_en`` no cambia): es el
    caso en que retirar o expirar pueden cruzarse con el finalizador."""
    async with sistema.bd.transaccion() as s:
        from sqlalchemy import text

        await s.execute(
            text("UPDATE oferta_reventa SET reserva_vence_en = :t WHERE id = :o"),
            {"o": oferta_id, "t": sistema.app.state.reloj.ahora() - timedelta(seconds=1)},
        )


async def test_finalizador_contra_retirar(sistema: Sistema, simulador: Simulador) -> None:
    """Pagar y retirar a la vez: gana uno de los dos, nunca los dos ni ninguno. INV-01, INV-02 e
    INV-13 se cumplen en todos los casos."""
    for i, etiqueta in enumerate(["B-1", "C-1", "D-1", "E-1"]):
        vendedor, oferta, original, _ = await _vendedor_con_oferta(
            sistema, simulador, f"rv.ret{i}@prueba.kuntur", etiqueta
        )
        comprador, _ = await _cliente(sistema, f"rv.retc{i}@prueba.kuntur")
        r = await _comprar(comprador, oferta["id"])
        assert r.status_code == 201, r.text
        compra = r.json()
        await _soltar_reserva(sistema, oferta["id"])
        pago, retiro = await asyncio.gather(
            _pagar(comprador, compra["id"], simulador.token_tarjeta("aprobado")),
            vendedor.delete(f"/reventas/{oferta['id']}"),
        )
        final = pago.json()["estado"]
        if retiro.status_code == 200:
            assert final == "reembolsando", pago.text  # la oferta ya no era de esta compra
            assert retiro.json()["estado"] == "retirada"
        else:
            assert retiro.json()["codigo"] == "ESTADO_INVALIDO", retiro.text
            assert final == "completada", pago.text
        assert await _vivas_del_asiento(sistema, original["id"]) == 1
    await _sin_violaciones_sin_cuadre(sistema)


async def test_finalizador_contra_expirar(sistema: Sistema, simulador: Simulador) -> None:
    """Pagar y expirar la oferta a la vez (con un ``ahora`` posterior al inicio de la funcion):
    gana uno; el otro no hace nada."""
    for i, etiqueta in enumerate(["F-1", "G-1", "H-1", "A-15"]):
        _, oferta, original, _ = await _vendedor_con_oferta(
            sistema, simulador, f"rv.exp{i}@prueba.kuntur", etiqueta
        )
        comprador, _ = await _cliente(sistema, f"rv.expc{i}@prueba.kuntur")
        r = await _comprar(comprador, oferta["id"])
        assert r.status_code == 201, r.text
        compra = r.json()
        await _soltar_reserva(sistema, oferta["id"])
        despues_del_inicio = sistema.app.state.reloj.ahora() + timedelta(days=30)
        pago, expiro = await asyncio.gather(
            _pagar(comprador, compra["id"], simulador.token_tarjeta("aprobado")),
            reventa.expirar_una(sistema.bd, UUID(oferta["id"]), despues_del_inicio),
        )
        estado_oferta = await uno(
            sistema, "SELECT estado FROM oferta_reventa WHERE id = :o", o=oferta["id"]
        )
        if expiro:
            assert estado_oferta == "expirada" and pago.json()["estado"] == "reembolsando"
        else:
            assert estado_oferta == "vendida" and pago.json()["estado"] == "completada"
        assert await _vivas_del_asiento(sistema, original["id"]) == 1
    await _sin_violaciones_sin_cuadre(sistema)


async def test_retirar_con_reserva_vigente_y_lista_de_la_funcion(
    sistema: Sistema, simulador: Simulador
) -> None:
    """CB-52 y E07 §9: con reserva vigente no se retira ni se lista; ajena es NO_ENCONTRADO."""
    vendedor, oferta, _, _ = await _vendedor_con_oferta(
        sistema, simulador, "rv.cb52@prueba.kuntur", "D-1"
    )
    comprador, _ = await _cliente(sistema, "rv.cb52c@prueba.kuntur")
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    lista = (await comprador.get(f"/funciones/{fn}/reventas")).json()["items"]
    assert oferta["id"] in {o["id"] for o in lista}
    assert (await comprador.delete(f"/reventas/{oferta['id']}")).json()["codigo"] == "NO_ENCONTRADO"
    assert (await _comprar(comprador, oferta["id"])).status_code == 201
    lista = (await comprador.get(f"/funciones/{fn}/reventas")).json()["items"]
    assert oferta["id"] not in {o["id"] for o in lista}
    r = await vendedor.delete(f"/reventas/{oferta['id']}")
    assert r.json()["codigo"] == "OFERTA_NO_DISPONIBLE"
    await _sin_violaciones_sin_cuadre(sistema)
