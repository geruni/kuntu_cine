"""Trabajos de E02 §9 que tocan compras: ``expirar_apartados`` (E09 §4.3) y ``conciliar_pagos``
(E09 §5.7, pasos A, B y C).

``expirar_apartados`` vivia en ``inventario`` (T-018), pero debe mirar la compra del apartado antes
de liberarlo (S-11, E05 §2.3 regla 1) y ``inventario`` esta por debajo de ``compras`` (E03 §4).

``conciliar_pagos``, paso C (T-024): los cargos aprobados de los ultimos 15 min sin intento van a
``pagos.registrar_pago_sin_compra``; los que tienen un intento ``en_proceso`` (aviso perdido), a
``procesar_resultado_pago``. La ventana se mide con el reloj de negocio, como todo plazo
(E03 §7.4); el simulador fecha sus cargos con la hora real, asi que con el reloj de prueba
adelantado el paso C no ve cargos recientes (duda 25 de la verificadora).

Una transaccion por apartado, intento o compra: la falla de uno no frena a los demas, y la
llamada a la pasarela se hace siempre sin transaccion abierta.
"""

from datetime import timedelta
from typing import Any

import structlog

from kuntur.compras import cancelacion, dominio, flujo, repositorio
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio, ErrorDeProveedor

LOTE = 200
INTENTO_SIN_RESPUESTA_SEG = 20  # E09 §5.7 A
INTENTO_SIN_CARGO_SEG = 180  # E09 §5.7 A
COBRADA_ATASCADA_SEG = 30  # E09 §5.7 B, E05 §2.3 regla 2
VENTANA_CARGOS_SEG = 15 * 60  # E09 §5.7 C
MOTIVO_SIN_CARGO = "sin_cargo"
ATASCADA_SEG = 5 * 60  # E11 §6.2: "con mas de 5 min"

_registro = structlog.get_logger("kuntur.compras")


async def medir_atascadas(sesion: Any, ahora: Any) -> dict[str, int]:
    """``kc_compras_atascadas{estado}`` (E11 §6.2; alerta ``ComprasAtascadas``, RNF-FIA-06).

    - ``iniciada``: el apartado vencio hace mas de 5 min y nadie la expiro (una compra en curso,
      con su apartado vigente, no esta atascada);
    - ``cobrada``: cobrada hace mas de 5 min sin emitirse;
    - ``reembolsando``: con un reembolso sin completar hace mas de 5 min (los que esperan a una
      persona en taquilla no cuentan).
    """
    limite = ahora - timedelta(seconds=ATASCADA_SEG)
    cuenta = await repositorio.atascadas(sesion, limite)
    return {
        "iniciada": cuenta.get("iniciada", 0),
        "cobrada": cuenta.get("cobrada", 0),
        "reembolsando": await pagos.compras_con_reembolso_atascado(sesion, limite),
    }


def entorno_de(ctx: Any) -> flujo.Entorno:
    """El ``Entorno`` del flujo a partir del contexto de trabajos (worker o API de pruebas)."""
    e = ctx.extras
    return flujo.Entorno(
        bd=ctx.bd,
        reloj=ctx.reloj,
        fallas=ctx.fallas,
        redis=ctx.redis,
        pagos=e.get("pagos"),
        cifrador_entradas=e["cifrador_entradas"],
        cifrador_datos=e["cifrador_datos"],
        vivo=e.get("vivo"),
    )


# --- expirar_apartados (E09 §4.3) ----------------------------------------------------------


async def expirar_uno(entorno: flujo.Entorno, apartado_id: Any) -> bool:
    """Devuelve si libero el apartado."""
    ahora = entorno.reloj.ahora()
    avisos = flujo.Avisos()
    async with entorno.bd.transaccion() as sesion:
        # Orden de bloqueo: compra → apartado.
        compra = await repositorio.de_apartado(sesion, apartado_id, bloquear=True)
        ap = await inventario.apartado_de(sesion, apartado_id, bloquear=True)
        if ap is None or ap.estado != "activo" or ap.vence_en > ahora:
            return False
        if compra is not None and compra.estado == "cobrada":
            return False  # la emision la retoma conciliar_pagos
        en_proceso = compra is not None and any(
            i.estado == "en_proceso" for i in await pagos.intentos_de_compra(sesion, compra.id)
        )
        if en_proceso:
            gracia = await parametros.valor(sesion, "pago_gracia_seg")
            if ahora < ap.vence_en + timedelta(seconds=gracia):
                return False  # S-11
        cambios = await inventario.liberar_apartado(sesion, ap.id, "vencido", ahora)
        avisos.asientos_de(ap.funcion_id, cambios or [])
        # Con un pago en proceso la compra sigue 'iniciada' (E05 §2.3 regla 1).
        if (
            compra is not None
            and not en_proceso
            and compra.estado == "iniciada"
            and await repositorio.pasar(
                sesion,
                compra.id,
                "iniciada",
                "expirada",
                ahora,
                motivo_fin=dominio.MOTIVO_APARTADO_VENCIDO,
            )
        ):
            await outbox.publicar(
                sesion,
                "compra.expirada",
                compra.id,
                {
                    "compra_id": str(compra.id),
                    "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
                    "motivo": dominio.MOTIVO_APARTADO_VENCIDO,
                },
                ahora=ahora,
            )
            avisos.compra.append(
                flujo.actualizada(compra.id, "expirada", None, dominio.MOTIVO_APARTADO_VENCIDO)
            )
    await flujo.publicar(entorno, avisos)
    return cambios is not None


async def expirar_apartados(ctx: Any) -> bool:
    """Devuelve ``True`` si el lote vino lleno: el worker sigue sin esperar.

    Los apartados que se saltan (compra ``cobrada`` o pago en proceso dentro de la gracia) siguen
    siendo candidatos en la siguiente vuelta, pero no hacen repetir el lote.
    """
    entorno = entorno_de(ctx)
    async with entorno.bd.transaccion() as sesion:
        candidatos = await inventario.vencidos(sesion, entorno.reloj.ahora())
    liberados = 0
    for apartado_id in candidatos:
        try:
            liberados += int(await expirar_uno(entorno, apartado_id))
        except Exception:
            _registro.exception("expirar_apartado_fallo", apartado_id=str(apartado_id))
    if liberados:
        _registro.info("apartados_vencidos", cantidad=liberados)
    # E09 §4.3: el mismo trabajo expira las regularizaciones y las compras de reventa 'iniciada'
    # vencidas: no tienen apartado. La reserva de la oferta vence con la compra (E09 §11.2).
    async with entorno.bd.transaccion() as sesion:
        sin_apartado = await repositorio.sin_apartado_vencidas(sesion, entorno.reloj.ahora(), LOTE)
    for compra_id in sin_apartado:
        try:
            await flujo.expirar_sin_apartado(entorno, compra_id)
        except Exception:
            _registro.exception("expirar_compra_fallo", compra_id=str(compra_id))
    return len(candidatos) >= inventario.LOTE_EXPIRAR and liberados > 0


# --- conciliar_pagos (E09 §5.7) ------------------------------------------------------------


def _sin_cargo(intento: pagos.IntentoPago) -> pagos.ResultadoCargo:
    return pagos.ResultadoCargo(
        estado="rechazado",
        referencia_pasarela=None,
        clave_idempotencia=str(intento.id),
        monto_centimos=intento.monto_centimos,
        motivo=MOTIVO_SIN_CARGO,
        reintentable=False,
    )


async def _paso_a(entorno: flujo.Entorno) -> int:
    """Intentos ``en_proceso`` de mas de 20 s: se consulta el cargo con la misma clave."""
    servicio = entorno.pagos
    if servicio is None:
        return 0
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        intentos = await pagos.intentos_en_proceso_antes_de(
            sesion, ahora - timedelta(seconds=INTENTO_SIN_RESPUESTA_SEG), LOTE
        )
    resueltos = 0
    for intento in intentos:
        try:
            cargo = await servicio.consultar_cargo(intento.id)  # sin transaccion abierta
        except (ErrorDeNegocio, pagos.SinRespuesta, ErrorDeProveedor):
            # Pasarela caida o circuito abierto: se reintenta en el siguiente ciclo.
            _registro.warning("conciliacion_sin_pasarela")
            break
        if cargo is None:
            if intento.creado_en >= ahora - timedelta(seconds=INTENTO_SIN_CARGO_SEG):
                continue
            cargo = _sin_cargo(intento)
        if cargo.estado == "pendiente":
            continue
        try:
            await flujo.procesar_resultado_pago(entorno, intento.id, cargo, "conciliacion")
        except Exception:
            # Un error al emitir deja la compra 'cobrada': la retoma el paso B.
            _registro.exception("conciliacion_intento_fallo", intento_id=str(intento.id))
            continue
        resueltos += 1
    return resueltos


async def _paso_b(entorno: flujo.Entorno) -> int:
    """Compras ``cobrada`` de mas de 30 s: se vuelve a emitir (T3 es idempotente)."""
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        atascadas = await repositorio.cobradas_antes_de(
            sesion, ahora - timedelta(seconds=COBRADA_ATASCADA_SEG), LOTE
        )
    for compra_id in atascadas:
        try:
            await flujo.emitir(entorno, compra_id)
        except Exception:
            _registro.exception("conciliacion_emision_fallo", compra_id=str(compra_id))
    return len(atascadas)


async def _paso_c(entorno: flujo.Entorno) -> int:
    """Cargos aprobados de los ultimos 15 min que el sistema no registro (CB-24) o cuyo aviso se
    perdio."""
    servicio = entorno.pagos
    if servicio is None:
        return 0
    ahora = entorno.reloj.ahora()
    try:
        cargos = await servicio.listar_cargos(ahora - timedelta(seconds=VENTANA_CARGOS_SEG), ahora)
    except (ErrorDeNegocio, pagos.SinRespuesta, ErrorDeProveedor):
        _registro.warning("conciliacion_sin_pasarela")
        return 0
    hechos = 0
    for cargo in cargos:
        if cargo.estado != "aprobado":
            continue
        try:
            efecto = await pagos.aplicar_cargo(
                entorno.bd,
                entorno.reloj,
                servicio.nombre_pasarela,
                cargo,
                "conciliacion",
                flujo.receptor_de_pagos(entorno),
            )
        except Exception:
            _registro.exception("conciliacion_cargo_fallo")
            continue
        hechos += int(efecto in ("sin_compra", "procesado"))
    return hechos


async def conciliar_pagos(ctx: Any) -> bool:
    entorno = entorno_de(ctx)
    a = await _paso_a(entorno)
    b = await _paso_b(entorno)
    c = await _paso_c(entorno)
    if a or b or c:
        _registro.info(
            "conciliacion", intentos_resueltos=a, compras_retomadas=b, cargos_atendidos=c
        )
    return False


# --- resolver_opciones_cancelacion (E02 §9, RN-29) ------------------------------------------------


async def resolver_opciones_cancelacion(ctx: Any) -> bool:
    """Opciones ``pendiente`` vencidas → reembolso automatico (E09 §8)."""
    return await cancelacion.resolver_opciones_cancelacion(entorno_de(ctx))
