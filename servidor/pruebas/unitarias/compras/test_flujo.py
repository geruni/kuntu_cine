"""La compra de punta a punta en memoria: crear, pagar (T1 → cobro → T2 → T3), los tres caminos del
resultado, idempotencia, rechazos (S-10), fallas de emision y los trabajos (E09 §4.3, §5.1–5.3,
§5.7 A y B; E05 §2.3)."""

from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.compras import fachada, flujo, servicio, trabajos
from kuntur.pagos import fachada as pagos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.fallas import FallaInyectada
from pruebas.unitarias.compras.mundo import Mundo, Sesion


@pytest.fixture
def m(monkeypatch: pytest.MonkeyPatch) -> Mundo:
    mundo = Mundo()
    mundo.instalar(monkeypatch)
    return mundo


async def _codigo(coro: Any) -> tuple[str, dict[str, Any]]:
    with pytest.raises(ErrorDeNegocio) as e:
        await coro
    return e.value.codigo, e.value.datos


# --- crear --------------------------------------------------------------------------------


async def test_crear_compra_con_los_precios_del_apartado(m: Mundo) -> None:
    c = await m.comprar(["E-1", "E-2"], ["adulto", "nino"])
    assert c["estado"] == "iniciada" and c["total"] == "30.50" and c["pago"] is None
    assert c["intentos_restantes"] == 3 and c["entradas"] == []
    assert sorted(i["precio"] for i in c["items"]) == ["12.50", "18.00"]
    assert c["codigo"].startswith("KC-") and c["comprobante_solicitado"] == {"tipo": "boleta"}


async def test_crear_compra_rechazos(m: Mundo) -> None:
    ap = m.apartar(["E-1"])
    u = m.usuario()

    def pedido(**k: Any) -> flujo.PedidoCompra:
        datos: dict[str, Any] = {
            "apartado_id": ap.id,
            "items": [(m.asientos["E-1"].id, "adulto")],
            "comprobante_tipo": "boleta",
        }
        return flujo.PedidoCompra(**{**datos, **k})

    async def crear(p: flujo.PedidoCompra, usuario: Any = u) -> dict[str, Any]:
        return await flujo.crear(Sesion(), m.entorno, usuario, p, m.reloj.ahora())  # type: ignore[arg-type]

    assert (await _codigo(crear(pedido(), m.usuario(uuid4()))))[0] == "NO_ENCONTRADO"
    assert (await _codigo(crear(pedido(apartado_id=uuid4()))))[0] == "NO_ENCONTRADO"
    assert (await _codigo(crear(pedido(correo_entrega="x@y.pe"))))[0] == "VALIDACION"
    assert (await _codigo(crear(pedido(items=[]))))[0] == "VALIDACION"
    assert (await _codigo(crear(pedido(comprobante_tipo="factura", ruc="1"))))[0] == "VALIDACION"
    # Una boleta de S/ 18 no pide DNI; con DNI, se guarda cifrado.
    c = await crear(pedido(dni="12345678"))
    cifrado = m.compra(c["id"]).receptor_doc_cifrado
    assert b"12345678" not in cifrado
    assert m.entorno.cifrador_datos.descifrar(cifrado, "compra.receptor_doc_cifrado") == "12345678"
    assert (await _codigo(crear(pedido())))[0] == "ESTADO_INVALIDO"  # el apartado ya tiene compra

    vencido = m.apartar(["E-2"])
    m.reloj.avanzar(480)
    p = pedido(apartado_id=vencido.id, items=[(m.asientos["E-2"].id, "adulto")])
    assert (await _codigo(crear(p)))[0] == "APARTADO_VENCIDO"


async def test_silla_de_ruedas_solo_discapacidad(m: Mundo) -> None:
    assert (await _codigo(m.comprar(["J-15"], ["adulto"])))[0] == "ASIENTO_RESTRINGIDO"


async def test_taquilla_espera_su_turno_de_caja(m: Mundo, monkeypatch: pytest.MonkeyPatch) -> None:
    ap = m.apartar(["E-1"])
    cajero = SimpleNamespace(cuenta_id=uuid4(), es_cliente=False)
    monkeypatch.setattr(flujo, "exigir_permiso", lambda *_: None)
    p = flujo.PedidoCompra(ap.id, [(m.asientos["E-1"].id, "adulto")], "boleta")
    coro = flujo.crear(Sesion(), m.entorno, cajero, p, m.reloj.ahora())  # type: ignore[arg-type]
    assert (await _codigo(coro))[0] == "TURNO_CAJA_REQUERIDO"


# --- pagar: camino feliz e idempotencia -------------------------------------------------------


async def test_pagar_completa_la_compra_y_vende_los_asientos(m: Mundo) -> None:
    c = await m.comprar()
    r = await m.pagar(c["id"])
    assert r.estado == 200 and r.compra["estado"] == "completada"
    assert r.compra["pago"]["estado"] == "aprobado" and len(r.compra["entradas"]) == 2
    assert {m.estados[m.asientos[e].id].estado for e in ("E-1", "E-2")} == {"vendido"}
    assert m.eventos.count("entrada.emitida") == 2
    de_compra = [e for e in m.eventos if e.startswith("compra.")]
    assert de_compra == ["compra.cobrada", "compra.completada"]
    estados = [d["estado"] for canal, t, d in m.vivo.mensajes if t == "compra.actualizada"]
    assert estados == ["iniciada", "cobrada", "completada"]
    assert any(t == "asientos.cambiados" for _, t, _ in m.vivo.mensajes)
    assert m.cupos_liberados == [("general", m.cuenta)]  # S-40: el pase se consume


async def test_misma_clave_misma_respuesta_sin_cobrar_otra_vez(m: Mundo) -> None:
    c = await m.comprar()
    clave = uuid4()
    r1 = await m.pagar(c["id"], clave)
    r2 = await m.pagar(c["id"], clave)
    assert (r1.estado, r2.estado) == (200, 200)
    assert r1.compra["pago"]["intento_pago_id"] == r2.compra["pago"]["intento_pago_id"]
    assert len(m.pasarela.cobros) == 1
    # La misma clave con otro token es un conflicto; otra clave, la compra ya no esta iniciada.
    assert (await _codigo(m.pagar(c["id"], clave, token="otro")))[0] == "IDEMPOTENCIA_CONFLICTO"
    assert (await _codigo(m.pagar(c["id"])))[0] == "ESTADO_INVALIDO"


async def test_compra_ajena_no_existe(m: Mundo) -> None:
    c = await m.comprar()
    assert (await _codigo(m.pagar(c["id"], cuenta=uuid4())))[0] == "NO_ENCONTRADO"
    assert (await _codigo(m.pagar(str(uuid4()))))[0] == "NO_ENCONTRADO"


async def test_pagar_verificaciones_previas(m: Mundo) -> None:
    c = await m.comprar()
    assert (await _codigo(m.pagar(c["id"], medio="efectivo")))[0] == "VALIDACION"
    assert (await _codigo(m.pagar(c["id"], token="")))[0] == "VALIDACION"
    m.pasarela.abierta = True
    codigo, _ = await _codigo(m.pagar(c["id"]))
    assert codigo == "PASARELA_NO_DISPONIBLE" and m.intentos == {}  # no se crea intento
    m.pasarela.abierta = False
    m.reloj.avanzar(480)
    assert (await _codigo(m.pagar(c["id"])))[0] == "APARTADO_VENCIDO"


async def test_sin_pasarela_configurada(m: Mundo) -> None:
    c = await m.comprar()
    entorno = m.entorno
    entorno.pagos = None
    u = m.usuario()
    coro = flujo.pagar(entorno, u, UUID(c["id"]), clave=uuid4(), medio="yape", token="t")
    assert (await _codigo(coro))[0] == "PASARELA_NO_DISPONIBLE"


async def test_efectivo_de_personal_espera_la_taquilla(m: Mundo) -> None:
    cajero = SimpleNamespace(cuenta_id=uuid4(), es_cliente=False)
    coro = flujo.pagar(m.entorno, cajero, uuid4(), clave=uuid4(), medio="efectivo", token=None)  # type: ignore[arg-type]
    assert (await _codigo(coro))[0] == "TURNO_CAJA_REQUERIDO"


# --- rechazos (S-10) ------------------------------------------------------------------------


async def test_rechazo_reintentable_y_tercer_rechazo_fallida(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado, m.pasarela.motivo = "rechazado", "codigo_invalido"
    for restantes in (2, 1):
        codigo, datos = await _codigo(m.pagar(c["id"]))
        assert codigo == "PAGO_RECHAZADO"
        assert datos == {
            "motivo": "codigo_invalido", "reintentable": True,
            "intentos_restantes": restantes, "compra_estado": "iniciada",
        }  # fmt: skip
    clave = uuid4()
    codigo, datos = await _codigo(m.pagar(c["id"], clave))
    assert codigo == "PAGO_RECHAZADO"
    assert (datos["compra_estado"], datos["intentos_restantes"]) == ("fallida", 0)
    assert m.compra(c["id"]).motivo_fin == "codigo_invalido"
    assert m.estados[m.asientos["E-1"].id].estado == "libre"
    assert "compra.fallida" in m.eventos
    # Repetir con la clave del rechazo: la misma respuesta, sin cobrar.
    cobros = len(m.pasarela.cobros)
    assert (await _codigo(m.pagar(c["id"], clave)))[0] == "PAGO_RECHAZADO"
    assert len(m.pasarela.cobros) == cobros


async def test_rechazo_no_reintentable_es_fallida_de_una(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado, m.pasarela.motivo, m.pasarela.reintentable = "rechazado", "fraude", False
    _, datos = await _codigo(m.pagar(c["id"]))
    assert datos["compra_estado"] == "fallida" and datos["reintentable"] is False


async def test_rechazo_con_el_apartado_ya_vencido_es_expirada(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado = None
    r = await m.pagar(c["id"])
    (intento,) = m.intentos.values()
    m.apartados[m.compra(c["id"]).apartado_id].estado = "vencido"
    rechazo = pagos.ResultadoCargo("rechazado", None, str(intento.id), 1800, "fondos", True)
    await flujo.procesar_resultado_pago(m.entorno, intento.id, rechazo, "aviso")
    assert r.estado == 202 and m.compra(c["id"]).estado == "expirada"
    assert m.compra(c["id"]).motivo_fin == "apartado_vencido"


# --- sin respuesta y los otros caminos --------------------------------------------------------


async def test_el_aviso_llega_mientras_se_espera_y_igual_responde_202(
    m: Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tarjeta lenta: el aviso completa la compra antes de que se agote el tiempo del cobro. El
    resultado del cobro sigue siendo desconocido: 202 con la compra ya completada (E09 §5.1)."""
    c = await m.comprar()
    cobrar = m.pasarela.cobrar

    async def lenta(**datos: Any) -> Any:
        await cobrar(**datos)
        aprobado = m.pasarela._cargo(datos["intento_id"], datos["monto_centimos"], "aprobado")
        await flujo.procesar_resultado_pago(m.entorno, datos["intento_id"], aprobado, "aviso")
        return None  # sin respuesta: se agoto el tiempo

    monkeypatch.setattr(m.pasarela, "cobrar", lenta)
    r = await m.pagar(c["id"])
    assert r.estado == 202 and r.compra["estado"] == "completada", r.compra
    assert r.compra["pago"]["estado"] == "aprobado"


async def test_sin_respuesta_queda_en_proceso_y_202(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado = None
    clave = uuid4()
    r = await m.pagar(c["id"], clave)
    assert r.estado == 202 and r.compra["pago"]["estado"] == "en_proceso"
    (intento,) = m.intentos.values()
    assert intento.estado == "en_proceso"  # nunca rechazado por tiempo
    # La misma clave mientras sigue en proceso: 202; otra clave: ESTADO_INVALIDO.
    assert (await m.pagar(c["id"], clave)).estado == 202
    assert (await _codigo(m.pagar(c["id"])))[0] == "ESTADO_INVALIDO"
    # Llega el aviso, y despues una respuesta tardia: solo el primero cuenta.
    aprobado = m.pasarela.cargos[intento.id]
    await flujo.procesar_resultado_pago(m.entorno, intento.id, aprobado, "aviso")
    await flujo.procesar_resultado_pago(m.entorno, intento.id, aprobado, "respuesta")
    assert m.compra(c["id"]).estado == "completada" and intento.resuelto_por == "aviso"
    assert m.eventos.count("compra.completada") == 1 and len(m.entradas) == 2


async def test_pendiente_no_resuelve(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado = "pendiente"
    r = await m.pagar(c["id"])
    assert r.estado == 202 and m.compra(c["id"]).estado == "iniciada"
    await flujo.procesar_resultado_pago(
        m.entorno, uuid4(), m.pasarela.cargos[next(iter(m.intentos))], "aviso"
    )  # intento desconocido: nada


async def test_cobro_con_el_apartado_liberado_va_a_reembolsando(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado = None
    await m.pagar(c["id"])
    (intento,) = m.intentos.values()
    await m._liberar(None, m.compra(c["id"]).apartado_id, "vencido", None)
    cargo = m.pasarela.cargos[intento.id]
    await flujo.procesar_resultado_pago(m.entorno, intento.id, cargo, "conciliacion")
    compra = m.compra(c["id"])
    assert (compra.estado, compra.motivo_fin) == ("reembolsando", "falla_post_cobro")
    assert "compra.reembolsando" in m.eventos and m.entradas == []


async def test_funcion_cancelada_antes_de_emitir_va_a_reembolsando(m: Mundo) -> None:
    c = await m.comprar()
    m.funcion.estado = "cancelada"
    r = await m.pagar(c["id"])
    assert r.estado == 200 and r.compra["estado"] == "reembolsando"
    assert m.estados[m.asientos["E-1"].id].estado == "libre"


async def test_error_durante_la_emision_se_reintenta_sin_duplicar(m: Mundo) -> None:
    c = await m.comprar()
    m.fallas.activos.add("durante_emision")
    with pytest.raises(FallaInyectada):
        await m.pagar(c["id"])
    # En memoria no hay ROLLBACK: se simula deshaciendo lo que T3 hizo antes del punto.
    compra = m.compra(c["id"])
    compra.estado = "cobrada"
    m.entradas.clear()
    for f in m.estados.values():
        if f.estado == "vendido":
            f.estado, f.apartado_id, f.entrada_id = "apartado", compra.apartado_id, None
    m.apartados[compra.apartado_id].estado = "activo"
    # Repetir el pago con la misma clave retoma la emision (T3 es idempotente).
    clave = next(iter(m.intentos.values())).clave_idempotencia
    r = await m.pagar(c["id"], clave)
    assert r.compra["estado"] == "completada" and len(m.entradas) == 2
    await flujo.emitir(m.entorno, compra.id)  # otra vez: nada
    assert len(m.entradas) == 2


# --- trabajos ------------------------------------------------------------------------------


def _ctx(m: Mundo) -> Any:
    return SimpleNamespace(
        bd=m.bd, reloj=m.reloj, fallas=m.fallas, redis=None,
        extras={
            "pagos": m.pasarela, "cifrador_entradas": None, "cifrador_datos": None,
            "vivo": m.vivo,
        },
    )  # fmt: skip


async def test_expirar_compra_iniciada_sin_pago(m: Mundo) -> None:
    c = await m.comprar()
    solo = m.apartar(["E-3"])
    m.reloj.avanzar(481)
    assert await trabajos.expirar_apartados(_ctx(m)) is False
    assert m.compra(c["id"]).estado == "expirada" and solo.estado == "vencido"
    assert m.compra(c["id"]).motivo_fin == "apartado_vencido"


async def test_expirar_respeta_la_gracia_y_lo_cobrado(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado = None
    await m.pagar(c["id"])
    ap = m.apartados[m.compra(c["id"]).apartado_id]
    m.reloj.avanzar(481)
    await trabajos.expirar_apartados(_ctx(m))
    assert ap.estado == "activo"  # S-11: dentro de la gracia
    m.reloj.avanzar(120)
    await trabajos.expirar_apartados(_ctx(m))
    assert ap.estado == "vencido" and m.compra(c["id"]).estado == "iniciada"  # E05 §2.3 regla 1

    otra = await m.comprar(["E-3"])
    m.compra(otra["id"]).estado = "cobrada"
    m.reloj.avanzar(481)
    assert await trabajos.expirar_uno(m.entorno, m.compra(otra["id"]).apartado_id) is False
    assert await trabajos.expirar_uno(m.entorno, uuid4()) is False


async def test_conciliar_paso_a(m: Mundo) -> None:
    con_cargo, sin_cargo, joven = await m.comprar(["E-1"]), await m.comprar(["E-2"]), None
    m.pasarela.resultado = None
    await m.pagar(con_cargo["id"])
    await m.pagar(sin_cargo["id"])
    sin = next(i for i in m.intentos.values() if i.compra_id == UUID(sin_cargo["id"]))
    del m.pasarela.cargos[sin.id]  # la pasarela nunca lo recibio
    m.reloj.avanzar(21)
    joven = await m.comprar(["E-3"])
    await m.pagar(joven["id"])
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(con_cargo["id"]).estado == "completada"
    assert m.compra(sin_cargo["id"]).estado == "iniciada"  # sin cargo, pero aun no 180 s
    m.reloj.avanzar(180)
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(sin_cargo["id"]).estado == "fallida" and sin.motivo_rechazo == "sin_cargo"
    assert m.compra(joven["id"]).estado == "completada"


async def test_conciliar_sin_pasarela_reintenta_despues(m: Mundo) -> None:
    c = await m.comprar()
    m.pasarela.resultado = None
    await m.pagar(c["id"])
    m.reloj.avanzar(21)
    m.pasarela.consulta_falla = True
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(c["id"]).estado == "iniciada"
    m.pasarela.consulta_falla = False
    intento_id = next(iter(m.intentos))
    m.pasarela.cargos[intento_id] = m.pasarela._cargo(intento_id, 3600, "pendiente")
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(c["id"]).estado == "iniciada"
    ctx = _ctx(m)
    ctx.extras["pagos"] = None
    await trabajos.conciliar_pagos(ctx)


async def test_conciliar_paso_b_retoma_las_cobradas(m: Mundo) -> None:
    c = await m.comprar()
    m.fallas.activos.add("despues_de_registrar_cobro")
    with pytest.raises(FallaInyectada):
        await m.pagar(c["id"])
    assert m.compra(c["id"]).estado == "cobrada"
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(c["id"]).estado == "cobrada"  # menos de 30 s
    m.reloj.avanzar(31)
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(c["id"]).estado == "completada" and len(m.entradas) == 2


async def test_conciliar_paso_c(m: Mundo) -> None:
    """Cargos aprobados de los ultimos 15 min: sin intento → pago sin compra (una vez); con intento
    en proceso → se resuelve sin esperar los 20 s del paso A (aviso perdido)."""
    c = await m.comprar()
    m.pasarela.resultado = None
    await m.pagar(c["id"])
    externo = m.pasarela._cargo(uuid4(), 2500, "aprobado")
    m.pasarela.externos = [
        externo,
        pagos.ResultadoCargo(
            estado="aprobado", referencia_pasarela="car_ext", clave_idempotencia="ext_1",
            monto_centimos=2500, motivo=None, reintentable=False, medio="tarjeta",
        ),
        m.pasarela._cargo(uuid4(), 100, "rechazado"),
    ]  # fmt: skip
    await trabajos.conciliar_pagos(_ctx(m))
    assert m.compra(c["id"]).estado == "completada"
    intento = next(i for i in m.intentos.values() if i.compra_id == UUID(c["id"]))
    assert intento.resuelto_por == "conciliacion"
    assert m.sin_compra == [
        f"sin_compra:simulada:{externo.referencia_pasarela}",
        "sin_compra:simulada:car_ext",
    ]
    desde, hasta = m.pasarela.ventanas[-1]
    assert hasta == m.reloj.ahora() and (hasta - desde).total_seconds() == 900
    await trabajos.conciliar_pagos(_ctx(m))
    assert len(m.sin_compra) == 2
    m.pasarela.consulta_falla = True
    assert await trabajos._paso_c(m.entorno) == 0


# --- DELETE /apartados, vistas y acceso -------------------------------------------------------


async def test_cancelar_apartado_con_compra(m: Mundo, monkeypatch: pytest.MonkeyPatch) -> None:
    c = await m.comprar()
    ap_id = m.compra(c["id"]).apartado_id

    async def propio(*_: Any) -> Any:
        return m.apartados[ap_id]

    monkeypatch.setattr(servicio, "_propio", propio)
    posterior = await servicio.cancelar(Sesion(), m.usuario(), ap_id, m.reloj.ahora())  # type: ignore[arg-type]
    assert m.compra(c["id"]).estado == "expirada" and posterior.compra is not None
    assert m.compra(c["id"]).motivo_fin == "apartado_cancelado"
    otra_vez = servicio.cancelar(Sesion(), m.usuario(), ap_id, m.reloj.ahora())  # type: ignore[arg-type]
    assert (await _codigo(otra_vez))[0] == "ESTADO_INVALIDO"

    otra = await m.comprar(["E-3"])
    m.pasarela.resultado = None
    await m.pagar(otra["id"])
    ap2 = m.compra(otra["id"]).apartado_id

    async def propio2(*_: Any) -> Any:
        return m.apartados[ap2]

    monkeypatch.setattr(servicio, "_propio", propio2)
    coro = servicio.cancelar(Sesion(), m.usuario(), ap2, m.reloj.ahora())  # type: ignore[arg-type]
    assert (await _codigo(coro))[0] == "ESTADO_INVALIDO"  # hay un pago en proceso


async def test_ver_e_historial(m: Mundo, monkeypatch: pytest.MonkeyPatch) -> None:
    a = await m.comprar(["E-1"])
    m.reloj.avanzar(1)
    b = await m.comprar(["E-2"])
    s: Any = Sesion()
    vista = await flujo.ver(s, m.entorno, m.usuario(), UUID(a["id"]))
    assert vista["id"] == a["id"]
    ajena = flujo.ver(s, m.entorno, m.usuario(uuid4()), UUID(a["id"]))
    assert (await _codigo(ajena))[0] == "NO_ENCONTRADO"
    items, cursor = await flujo.de_cuenta(s, m.entorno, m.cuenta, 1, None)
    assert [i["id"] for i in items] == [b["id"]] and cursor is not None
    items, cursor = await flujo.de_cuenta(s, m.entorno, m.cuenta, 1, cursor)
    assert [i["id"] for i in items] == [a["id"]] and cursor is None
    assert await flujo.codigos_de(s, [UUID(a["id"])]) == {UUID(a["id"]): a["codigo"]}

    # Personal: reembolso.manual ve todo; si no, taquilla.vender de la sede de la funcion.
    vistos: list[Any] = []

    def permiso(usuario: Any, nombre: str, sede: Any = None) -> None:
        vistos.append((nombre, sede))
        if nombre == "reembolso.manual":
            raise ErrorDeNegocio("SIN_PERMISO")

    monkeypatch.setattr(flujo, "exigir_permiso", permiso)
    cajero = SimpleNamespace(es_cliente=False, cuenta_id=uuid4())
    assert (await flujo.compra_visible(s, cajero, UUID(a["id"]))).id == UUID(a["id"])  # type: ignore[arg-type]
    assert vistos[-1] == ("taquilla.vender", m.funcion.sede_id)
    assert (await _codigo(flujo.compra_visible(s, cajero, uuid4())))[0] == "NO_ENCONTRADO"  # type: ignore[arg-type]
    assert vistos[-1] == ("taquilla.vender", None)


async def test_autorizador_del_canal_de_la_compra(m: Mundo) -> None:
    c = await m.comprar()
    autorizar = fachada.autorizador_compra(m.bd)  # type: ignore[arg-type]
    from kuntur.cuentas.fachada import Usuario

    duena = Usuario(m.cuenta, uuid4(), "cliente", "cliente", None, None, False)
    await autorizar(SimpleNamespace(datos=duena), c["id"])
    otra = Usuario(uuid4(), uuid4(), "cliente", "cliente", None, None, False)
    assert (await _codigo(autorizar(SimpleNamespace(datos=otra), c["id"])))[0] == "NO_ENCONTRADO"
    assert (await _codigo(autorizar(SimpleNamespace(datos=None), c["id"])))[0] == "NO_ENCONTRADO"


async def test_atajo_de_pruebas_y_cuadre(m: Mundo, monkeypatch: pytest.MonkeyPatch) -> None:
    async def apartar(_s: Any, _r: Any, _u: Any, _f: Any, ids: list[UUID], _a: Any) -> Any:
        etiquetas = [e for e, a in m.asientos.items() if a.id in ids]
        ap = m.apartar(etiquetas)
        return {
            "id": str(ap.id),
            "asientos": [{"asiento_id": str(m.asientos[e].id)} for e in etiquetas],
        }, servicio.Posterior()

    monkeypatch.setattr(servicio, "apartar", apartar)
    ids = [m.asientos["E-1"].id, m.asientos["E-2"].id]
    c = await fachada.completar_compra(
        m.entorno, m.usuario(), m.funcion.id, ids, ["adulto", "nino"], "yape", "tok", uuid4()
    )
    assert c["estado"] == "completada" and c["total"] == "30.50"
    cuadre = await fachada.compras_para_cuadre(Sesion(), list(m.intentos))  # type: ignore[arg-type]
    assert [x.estado for x in cuadre.values()] == ["completada"]


async def test_datos_para_el_comprobante_de_la_compra(m: Mundo) -> None:
    """T-026: lo que ``comprobantes`` recibe (el RUC, descifrado solo en memoria)."""
    c = await m.comprar(
        ["E-1", "E-2"], comprobante_tipo="factura", ruc="20100070970", razon_social="X S.A.C."
    )
    s: Any = Sesion()
    fuente = flujo.datos_para_comprobante(m.entorno.cifrador_datos)
    venta = await fuente(s, UUID(c["id"]))
    assert venta is not None
    assert (venta.tipo, venta.total_centimos) == ("factura", 3600)
    assert (venta.receptor_doc_tipo, venta.receptor_doc_numero, venta.receptor_nombre) == (
        "ruc", "20100070970", "X S.A.C.",
    )  # fmt: skip
    assert [li["precio_centimos"] for li in venta.lineas] == [1800, 1800]
    assert venta.lineas[0]["descripcion"].startswith("Entrada adulto - ")
    assert venta.lineas[0]["descripcion"].endswith(" - E-1")
    assert "20100070970" not in repr(venta)
    assert await fuente(s, uuid4()) is None
    assert await flujo.cuenta_de_compra(s, UUID(c["id"])) == (True, m.cuenta)
    assert await flujo.cuenta_de_compra(s, uuid4()) == (False, None)


async def test_contexto_del_correo_de_la_compra(m: Mundo) -> None:
    """T-027: lo que la plantilla muestra; sin documento ni tokens."""
    c = await m.comprar(["E-2", "E-1"], dni="12345678")
    s: Any = Sesion()
    valores, adjuntos = await flujo.contexto_correo(s, UUID(c["id"])) or ({}, [None])
    assert adjuntos == []
    assert valores["codigo"] == c["codigo"] and valores["asientos"] == "E-1, E-2"
    assert (valores["pelicula"], valores["sala"], valores["total"]) == (
        "Los Andes en llamas", "3", "36.00",
    )  # fmt: skip
    assert "12345678" not in str(valores)
    assert await flujo.contexto_correo(s, uuid4()) is None
