"""Venta en taquilla en memoria (T-030): canal ``taquilla``, efectivo en una sola transaccion,
reembolso en efectivo, busqueda por codigo y regularizacion de tarifa (E07 §6, §11; E09 §5.3
"Efectivo", §17.3; RN-17, RN-22, RN-26, RN-27)."""

from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.compras import flujo, trabajos
from kuntur.plataforma.errores import ErrorDeNegocio
from pruebas.unitarias.compras.mundo import Mundo, Sesion

S: Any = Sesion()


@pytest.fixture
def m(monkeypatch: pytest.MonkeyPatch) -> Mundo:
    mundo = Mundo()
    mundo.instalar(monkeypatch)
    return mundo


async def _codigo(coro: Any) -> str:
    with pytest.raises(ErrorDeNegocio) as e:
        await coro
    return e.value.codigo


async def _crear(m: Mundo, cajero: Any, etiquetas: list[str], tipos: list[str] | None = None,
                 **otros: Any) -> dict[str, Any]:  # fmt: skip
    ap = m.apartar(etiquetas, turno=m.turno_de(cajero))
    tipos = tipos or ["adulto"] * len(etiquetas)
    p = flujo.PedidoCompra(
        ap.id, [(m.asientos[e].id, t) for e, t in zip(etiquetas, tipos, strict=True)], "boleta",
        **otros,
    )  # fmt: skip
    return await flujo.crear(S, m.entorno, cajero, p, m.reloj.ahora())


async def _efectivo(m: Mundo, cajero: Any, compra_id: str, recibido: str,
                    clave: UUID | None = None) -> flujo.Respuesta:  # fmt: skip
    return await flujo.pagar(
        m.entorno, cajero, UUID(compra_id), clave=clave or uuid4(), medio="efectivo", token=None,
        monto_recibido=recibido,
    )  # fmt: skip


async def _vender(
    m: Mundo, cajero: Any, etiquetas: list[str], tipos: list[str] | None = None
) -> Any:
    c = await _crear(m, cajero, etiquetas, tipos)
    return (await _efectivo(m, cajero, c["id"], c["total"])).compra


# --- crear y pagar en efectivo -------------------------------------------------------------


async def test_venta_anonima_en_efectivo_con_vuelto_y_movimiento(m: Mundo) -> None:
    cajero = m.cajero()
    c = await _crear(m, cajero, ["E-1", "E-2"], correo_entrega=" alguien@ejemplo.pe ")
    compra = m.compra(c["id"])
    assert c["canal"] == "taquilla" and c["total"] == "36.00"
    assert compra.cuenta_id is None and compra.turno_caja_id == m.turno_de(cajero).id
    assert compra.correo_entrega == "alguien@ejemplo.pe"

    r = await _efectivo(m, cajero, c["id"], "50.00")
    assert r.estado == 200 and r.compra["estado"] == "completada"
    assert r.compra["vuelto"] == "14.00" and len(r.compra["entradas"]) == 2
    assert r.compra["pago"]["medio"] == "efectivo" and r.compra["pago"]["estado"] == "aprobado"
    (intento,) = m.intentos.values()
    assert (intento.pasarela, intento.resuelto_por) == ("caja", "caja")
    (mov,) = m.movimientos
    assert (mov.tipo, mov.medio, mov.monto, mov.turno_id) == (
        "venta",
        "efectivo",
        3600,
        compra.turno_caja_id,
    )
    assert [e for e in m.eventos if e.startswith("compra.")] == [
        "compra.cobrada",
        "compra.completada",
    ]
    assert m.cupos_liberados == []  # el cajero no tiene pase de la fila


async def test_efectivo_idempotente_y_conflicto(m: Mundo) -> None:
    cajero = m.cajero()
    c = await _crear(m, cajero, ["E-1"])
    clave = uuid4()
    r1 = await _efectivo(m, cajero, c["id"], "20.00", clave)
    r2 = await _efectivo(m, cajero, c["id"], "20.00", clave)
    assert r1.compra == r2.compra and r2.compra["vuelto"] == "2.00"
    assert len(m.intentos) == 1 and len(m.movimientos) == 1
    assert await _codigo(_efectivo(m, cajero, c["id"], "30.00", clave)) == "IDEMPOTENCIA_CONFLICTO"
    assert (
        await _codigo(_efectivo(m, cajero, c["id"], "30.00")) == "ESTADO_INVALIDO"
    )  # ya completada


async def test_efectivo_menor_al_total_no_crea_intento(m: Mundo) -> None:
    cajero = m.cajero()
    c = await _crear(m, cajero, ["E-1", "E-2"])
    assert await _codigo(_efectivo(m, cajero, c["id"], "35.99")) == "VALIDACION"
    assert await _codigo(_efectivo(m, cajero, c["id"], "36")) == "VALIDACION"  # formato de E07 §1
    assert m.intentos == {} and m.movimientos == []
    assert m.compra(c["id"]).estado == "iniciada"
    assert (await _efectivo(m, cajero, c["id"], "36.00")).compra["vuelto"] == "0.00"


async def test_efectivo_desde_la_web_es_validacion(m: Mundo) -> None:
    c = await m.comprar()
    coro = flujo.pagar(m.entorno, m.usuario(), UUID(c["id"]), clave=uuid4(), medio="efectivo",
                       token=None, monto_recibido="100.00")  # fmt: skip
    assert await _codigo(coro) == "VALIDACION"
    assert m.intentos == {}


async def test_yape_en_taquilla_va_al_arqueo_con_su_medio(m: Mundo) -> None:
    cajero = m.cajero()
    c = await _crear(m, cajero, ["E-1"])
    r = await flujo.pagar(m.entorno, cajero, UUID(c["id"]), clave=uuid4(), medio="yape", token="t")
    assert r.estado == 200 and r.compra["estado"] == "completada"
    (mov,) = m.movimientos
    assert (mov.tipo, mov.medio, mov.monto) == ("venta", "yape", 1800)


async def test_acceso_del_cajero_a_la_compra(m: Mundo) -> None:
    cajero = m.cajero()
    c = await _crear(m, cajero, ["E-1"])
    # Otro cajero de la sede, con su propio turno: la compra no es de su turno.
    otro = m.cajero()
    assert await _codigo(_efectivo(m, otro, c["id"], "18.00")) == "ESTADO_INVALIDO"
    # Sin turno.
    sin_turno = m.cajero(con_turno=False)
    assert await _codigo(_efectivo(m, sin_turno, c["id"], "18.00")) == "TURNO_CAJA_REQUERIDO"
    # Otra sede.
    ajeno = m.cajero()
    ajeno.sede_id = uuid4()
    assert await _codigo(_efectivo(m, ajeno, c["id"], "18.00")) == "SIN_PERMISO"
    # Una compra web no se cobra en taquilla.
    web = await m.comprar(["E-2"])
    assert await _codigo(_efectivo(m, cajero, web["id"], "18.00")) == "NO_ENCONTRADO"


async def test_crear_en_taquilla_rechazos(m: Mundo) -> None:
    cajero = m.cajero()
    web = m.apartar(["E-1"])
    p = flujo.PedidoCompra(web.id, [(m.asientos["E-1"].id, "adulto")], "boleta")
    crear = flujo.crear(S, m.entorno, cajero, p, m.reloj.ahora())
    assert await _codigo(crear) == "NO_ENCONTRADO"  # apartado web
    assert await _codigo(_crear(m, cajero, ["E-2"], correo_entrega="sin-arroba")) == "VALIDACION"


# --- busqueda y reembolso en efectivo ------------------------------------------------------


async def test_buscar_por_codigo(m: Mundo) -> None:
    cajero = m.cajero()
    v = await _vender(m, cajero, ["E-1"])
    hallada = await flujo.buscar_por_codigo(S, m.entorno, cajero, v["codigo"].lower())
    assert hallada["id"] == v["id"]
    assert (
        await _codigo(flujo.buscar_por_codigo(S, m.entorno, cajero, "KC-ZZZZZZZZ"))
        == "NO_ENCONTRADO"
    )
    ajeno = m.cajero()
    ajeno.sede_id = uuid4()
    assert await _codigo(flujo.buscar_por_codigo(S, m.entorno, ajeno, v["codigo"])) == "SIN_PERMISO"


async def test_reembolso_en_efectivo_una_sola_vez_con_salida_de_caja(m: Mundo) -> None:
    cajero = m.cajero()
    v = await _vender(m, cajero, ["E-1"])
    await flujo.cancelar(S, m.entorno, cajero, UUID(v["id"]), m.reloj.ahora())
    (r,) = m.reembolsos
    assert r.medio == "efectivo" and r.monto_centimos == 1800
    pagar = flujo.pagar_reembolso_en_efectivo
    assert await _codigo(pagar(S, cajero, r.id, m.reloj.ahora())) == "ESTADO_INVALIDO"
    r.estado = "pendiente_en_taquilla"  # lo hace procesar_reembolsos
    sin_turno = m.cajero(con_turno=False)
    assert await _codigo(pagar(S, sin_turno, r.id, m.reloj.ahora())) == "TURNO_CAJA_REQUERIDO"
    vista = await pagar(S, cajero, r.id, m.reloj.ahora())
    assert vista["estado"] == "completado"
    salida = m.movimientos[-1]
    assert (salida.tipo, salida.medio, salida.monto, salida.reembolso_id) == (
        "reembolso",
        "efectivo",
        1800,
        r.id,
    )
    assert await _codigo(pagar(S, cajero, r.id, m.reloj.ahora())) == "ESTADO_INVALIDO"
    assert sum(1 for x in m.movimientos if x.tipo == "reembolso") == 1
    assert await _codigo(pagar(S, cajero, uuid4(), m.reloj.ahora())) == "NO_ENCONTRADO"


# --- regularizacion (RN-17, E09 §17.3) ------------------------------------------------------


async def _regularizar(m: Mundo, cajero: Any, entrada_id: str) -> flujo.Regularizacion:
    return await flujo.regularizar(S, m.entorno, cajero, UUID(entrada_id), m.reloj.ahora())


async def test_regularizar_nino_cobra_la_diferencia_y_pasa_a_adulto(m: Mundo) -> None:
    cajero = m.cajero()
    v = await _vender(m, cajero, ["E-1"], ["nino"])
    ent_id = v["entradas"][0]["id"]
    reg = await _regularizar(m, cajero, ent_id)
    assert reg.estado == 201
    assert (reg.cuerpo["origen"], reg.cuerpo["canal"], reg.cuerpo["total"]) == (
        "regularizacion",
        "taquilla",
        "5.50",
    )
    compra = m.compra(reg.cuerpo["id"])
    assert compra.entrada_regularizada_id == UUID(ent_id) and compra.apartado_id is None
    (item,) = m.items[compra.id]
    assert (item.tipo_entrada, item.precio_centimos, item.precio_adulto_centimos) == (
        "adulto",
        550,
        1800,
    )
    # Otra regularizacion de la misma entrada mientras esta sigue abierta.
    assert await _codigo(_regularizar(m, cajero, ent_id)) == "ESTADO_INVALIDO"

    r = await _efectivo(m, cajero, reg.cuerpo["id"], "10.00")
    assert r.compra["estado"] == "completada" and r.compra["vuelto"] == "4.50"
    entrada = next(e for e in m.entradas if str(e.id) == ent_id)
    assert (entrada.tipo_entrada, entrada.requiere_documento, entrada.precio_centimos) == (
        "adulto",
        False,
        1250,
    )
    mov = m.movimientos[-1]
    assert (mov.tipo, mov.medio, mov.monto, mov.entrada_id) == (
        "diferencia_tarifa",
        "efectivo",
        550,
        entrada.id,
    )
    assert len(m.entradas) == 1  # no se emite ninguna entrada nueva
    assert await _codigo(_regularizar(m, cajero, ent_id)) == "ESTADO_INVALIDO"  # ya es adulto


async def test_regularizar_rechazos(m: Mundo) -> None:
    cajero = m.cajero()
    adulto = await _vender(m, cajero, ["E-1"])
    assert await _codigo(_regularizar(m, cajero, adulto["entradas"][0]["id"])) == "ESTADO_INVALIDO"
    nino = await _vender(m, cajero, ["E-2"], ["nino"])
    ent_id = nino["entradas"][0]["id"]
    sin_turno = m.cajero(con_turno=False)
    assert await _codigo(_regularizar(m, sin_turno, ent_id)) == "TURNO_CAJA_REQUERIDO"
    ajeno = m.cajero()
    ajeno.sede_id = uuid4()
    assert await _codigo(_regularizar(m, ajeno, ent_id)) == "SIN_PERMISO"
    assert await _codigo(_regularizar(m, cajero, str(uuid4()))) == "NO_ENCONTRADO"
    usada = next(e for e in m.entradas if str(e.id) == ent_id)
    usada.estado = "usada"
    assert await _codigo(_regularizar(m, cajero, ent_id)) == "ESTADO_INVALIDO"
    usada.estado = "vigente"
    usada.es_cortesia = True
    assert await _codigo(_regularizar(m, cajero, ent_id)) == "ESTADO_INVALIDO"
    usada.es_cortesia = False
    # Hasta inicia_en + ingreso_cierra_min_despues (30), inclusive.
    m.reloj.avanzar(int((m.funcion.inicia_en - m.reloj.ahora()).total_seconds()) + 30 * 60)
    assert (await _regularizar(m, cajero, ent_id)).estado == 201
    m.reloj.avanzar(1)
    otra = await _vender_sin_ventana(m)
    assert await _codigo(_regularizar(m, cajero, otra)) == "VENTA_CERRADA"


async def _vender_sin_ventana(m: Mundo) -> str:
    """Una entrada nino ya emitida (la ventana de venta de taquilla ya cerro: se emite a mano)."""
    item_id = uuid4()
    compra_id = uuid4()
    m.items[compra_id] = [type("I", (), {"id": item_id, "precio_adulto_centimos": 1800})()]
    e = type("E", (), {})()
    e.__dict__.update(
        id=uuid4(), compra_id=compra_id, compra_item_id=item_id, funcion_id=m.funcion.id,
        asiento_id=m.asientos["E-3"].id, asiento_etiqueta="E-3", tipo_entrada="nino",
        precio_centimos=1250, estado="vigente", es_cortesia=False, requiere_documento=True,
    )  # fmt: skip
    m.entradas.append(e)
    return str(e.id)


async def test_regularizar_con_diferencia_cero_no_crea_compra(m: Mundo) -> None:
    cajero = m.cajero()
    v = await _vender(m, cajero, ["E-1"], ["nino"])
    entrada = m.entradas[0]
    entrada.precio_centimos = 1800  # un tipo con 0 % de descuento (duda 52)
    antes = len(m.compras)
    reg = await _regularizar(m, cajero, v["entradas"][0]["id"])
    assert reg.estado == 200 and reg.cuerpo["tipo_entrada"] == "adulto"
    assert reg.cuerpo["requiere_documento"] is False and "origen" not in reg.cuerpo
    assert len(m.compras) == antes and len(m.movimientos) == 1  # solo la venta


async def test_regularizacion_falla_si_la_entrada_dejo_de_ser_vigente(m: Mundo) -> None:
    cajero = m.cajero()
    v = await _vender(m, cajero, ["E-1"], ["nino"])
    reg = await _regularizar(m, cajero, v["entradas"][0]["id"])
    m.entradas[0].estado = "usada"
    r = await _efectivo(m, cajero, reg.cuerpo["id"], "5.50")
    assert r.compra["estado"] == "reembolsando"
    assert m.reembolsos[-1].clave_idempotencia == f"falla:{reg.cuerpo['id']}"
    assert m.entradas[0].tipo_entrada == "nino"
    assert [x.tipo for x in m.movimientos] == ["venta"]


async def test_expirar_regularizacion_sin_pagar(m: Mundo) -> None:
    cajero = m.cajero()
    v = await _vender(m, cajero, ["E-1"], ["nino"])
    reg = await _regularizar(m, cajero, v["entradas"][0]["id"])
    ctx = type("Ctx", (), {})()
    ctx.bd, ctx.reloj, ctx.fallas, ctx.redis = m.bd, m.reloj, m.fallas, None
    ctx.extras = {
        "pagos": m.pasarela,
        "cifrador_entradas": None,
        "cifrador_datos": None,
        "vivo": m.vivo,
    }
    await trabajos.expirar_apartados(ctx)
    assert m.compra(reg.cuerpo["id"]).estado == "iniciada"
    m.reloj.avanzar(480)
    await trabajos.expirar_apartados(ctx)
    assert m.compra(reg.cuerpo["id"]).estado == "expirada"
    assert m.compra(reg.cuerpo["id"]).motivo_fin == "vencida"
    # Ya puede pedirse otra.
    assert (await _regularizar(m, cajero, v["entradas"][0]["id"])).estado == 201
