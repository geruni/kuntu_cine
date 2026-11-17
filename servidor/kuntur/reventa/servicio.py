"""Reventa (E09 §11; E05 §2.5; E07 §9; RN-31 a RN-35).

Reglas que este archivo no rompe (G01 §4, fila de riesgo de T-040):

- **El finalizador anula la entrada original antes de emitir la nueva**, en la misma
  transaccion: ``entrada_viva_uq`` (INV-01) no admite dos entradas vivas del mismo asiento, ni
  siquiera por un instante dentro de la transaccion.
- La reserva es **un** ``UPDATE`` condicional (§11.2): de dos compradores a la vez gana uno.
- Orden de bloqueo: ``compra`` → ``oferta_reventa`` (hace de apartado) → ``asiento_funcion`` →
  ``entrada`` → ``intento_pago``. Retirar y expirar toman ``oferta_reventa`` → ``entrada``.
- INV-13: la oferta y su entrada cambian siempre juntas, en la misma transaccion.
- Comision con ``Decimal`` y ``redondear_centimo``; todo en centimos.
- Eventos ``oferta.*`` por la bandeja de salida, dentro de la transaccion.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import fachada as compras
from kuntur.cuentas.fachada import Usuario
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.dinero import a_texto, desde_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import ZONA_LIMA, en_lima
from kuntur.reventa import dominio, repositorio

MOTIVO_PAGO_VENDEDOR = "pago_a_vendedor_reventa"
LOTE_EXPIRAR = 200
_registro = structlog.get_logger("kuntur.reventa")

# --- complementos de modulos hermanos (E03 §7.3) -----------------------------------------
# La oferta de E07 §9 lleva el ``funcion_resumen`` de ``cartelera``, que esta en el mismo nivel
# (N7) y es independiente: lo registra ``principal``, como en compras y entradas.
ResumenFunciones = Callable[[AsyncSession, Sequence[UUID], datetime], Awaitable[dict[UUID, Any]]]
_resumen_funciones: list[ResumenFunciones] = []


def registrar_resumen_funciones(fuente: ResumenFunciones) -> None:
    _resumen_funciones[:] = [fuente]


def _no_existe() -> ErrorDeNegocio:
    return ErrorDeNegocio("NO_ENCONTRADO", "No existe esa oferta.")


def _no_disponible(detalle: str = "La oferta ya no esta disponible.") -> ErrorDeNegocio:
    return ErrorDeNegocio("OFERTA_NO_DISPONIBLE", detalle)


# --- vistas (E07 §9) ---------------------------------------------------------------------


async def _vistas(
    sesion: AsyncSession, ofertas: Sequence[Any], ahora: datetime
) -> list[dict[str, Any]]:
    if not ofertas:
        return []
    funcion_ids = sorted({o.funcion_id for o in ofertas})
    resumenes = (
        await _resumen_funciones[0](sesion, funcion_ids, ahora) if _resumen_funciones else {}
    )
    etiquetas: dict[UUID, str] = {}
    for o in ofertas:
        if o.entrada_id not in etiquetas:
            e = await entradas.obtener(sesion, o.entrada_id)
            etiquetas[o.entrada_id] = "" if e is None else e.asiento_etiqueta
    return [
        {
            "id": str(o.id),
            "entrada_id": str(o.entrada_id),
            "funcion": resumenes.get(o.funcion_id) or {"id": str(o.funcion_id)},
            "asiento_etiqueta": etiquetas[o.entrada_id],
            "precio": a_texto(o.precio_centimos),
            "comision": a_texto(o.comision_centimos),
            "neto": a_texto(o.neto_centimos),
            "estado": o.estado,
            "publicada_en": en_lima(o.publicada_en),
            "cerrada_en": None if o.cerrada_en is None else en_lima(o.cerrada_en),
        }
        for o in ofertas
    ]


async def _vista(sesion: AsyncSession, oferta_id: UUID, ahora: datetime) -> dict[str, Any]:
    oferta = await repositorio.obtener(sesion, oferta_id)
    assert oferta is not None  # noqa: S101
    (vista,) = await _vistas(sesion, [oferta], ahora)
    return vista


async def mias(sesion: AsyncSession, usuario: Usuario, ahora: datetime) -> dict[str, Any]:
    """``GET /yo/reventas``: todas las del vendedor, las mas recientes primero."""
    ofertas = await repositorio.de_vendedor(sesion, usuario.cuenta_id)
    return {"items": await _vistas(sesion, ofertas, ahora)}


async def de_funcion(sesion: AsyncSession, funcion_id: UUID, ahora: datetime) -> dict[str, Any]:
    """``GET /funciones/{id}/reventas``: ``publicada`` y sin reserva vigente (E07 §9)."""
    if await catalogo.obtener_funcion(sesion, funcion_id) is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    ofertas = await repositorio.disponibles_de_funcion(sesion, funcion_id, ahora)
    return {"items": await _vistas(sesion, ofertas, ahora)}


async def ofertas_publicadas_desde(sesion: AsyncSession, cuenta_id: UUID, desde: datetime) -> int:
    """Fuente de R6 para antifraude (E03 §7.3; T-043)."""
    return await repositorio.publicadas_desde(sesion, cuenta_id, desde)


async def ofertas_de_entradas(
    sesion: AsyncSession, entrada_ids: Sequence[UUID]
) -> dict[UUID, UUID]:
    """Para ``oferta_reventa_id`` de la vista de una entrada (E07 §7)."""
    return await repositorio.publicadas_de_entradas(sesion, entrada_ids)


# --- publicar (E09 §11.1) ----------------------------------------------------------------


async def publicar(
    sesion: AsyncSession, usuario: Usuario, entrada_id: UUID, precio: str, ahora: datetime
) -> dict[str, Any]:
    precio_centimos = desde_texto(precio, "precio")
    dominio.exigir_precio_valido(precio_centimos)
    entrada = await entradas.obtener(sesion, entrada_id, bloquear=True)
    # E10 §3 regla 3: una entrada ajena (o una cortesia sin cuenta) no existe para el cliente.
    if entrada is None or entrada.cuenta_id is None or entrada.cuenta_id != usuario.cuenta_id:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa entrada.")
    funcion = await catalogo.obtener_funcion(sesion, entrada.funcion_id)
    assert funcion is not None  # noqa: S101
    await repositorio.candado_vendedor_funcion(sesion, usuario.cuenta_id, entrada.funcion_id)
    dominio.exigir_revendible(
        estado=entrada.estado,
        es_cortesia=bool(entrada.es_cortesia),
        tipo_revendible=entradas.tipo_revendible(
            entrada.tipo_entrada, await entradas.datos_tipo(sesion, entrada.tipo_entrada)
        ),
        venta_web_abierta=catalogo.dominio.venta_web_abierta(
            funcion.estado, funcion.inicia_en, ahora
        ),
        precio_centimos=precio_centimos,
        precio_pagado_centimos=int(entrada.precio_centimos),
        ofertas_publicadas=await repositorio.publicadas_de_vendedor_en_funcion(
            sesion, usuario.cuenta_id, entrada.funcion_id
        ),
        max_ofertas=int(await parametros.valor(sesion, "reventa_max_ofertas_por_funcion")),
    )
    m = dominio.montos(precio_centimos, await parametros.valor(sesion, "reventa_comision_pct"))
    if m.neto <= 0:
        # Solo con una comision de 100 %: no hay nada que pagarle al vendedor.
        raise dominio.no_revendible(dominio.MOTIVO_PRECIO, "El precio no deja neto al vendedor.")
    if not await entradas.marcar_en_reventa(sesion, entrada.id):
        raise dominio.no_revendible(dominio.MOTIVO_ESTADO, "Solo se revende una entrada vigente.")
    oferta_id = uuid6.uuid7()
    try:
        await repositorio.insertar(
            sesion,
            {
                "id": oferta_id,
                "entrada_id": entrada.id,
                "funcion_id": entrada.funcion_id,
                "vendedor_cuenta_id": usuario.cuenta_id,
                "precio_centimos": m.precio,
                "comision_centimos": m.comision,
                "neto_centimos": m.neto,
                "publicada_en": ahora,
            },
        )
    except repositorio.YaPublicada:
        # No deberia pasar: la entrada ya estaba bloqueada y 'vigente'.
        raise dominio.no_revendible(
            dominio.MOTIVO_ESTADO, "La entrada ya esta en reventa."
        ) from None
    await outbox.publicar(
        sesion,
        "oferta.publicada",
        oferta_id,
        {
            "oferta_id": str(oferta_id),
            "entrada_id": str(entrada.id),
            "vendedor_cuenta_id": str(usuario.cuenta_id),
        },
        ahora=ahora,
    )
    return await _vista(sesion, oferta_id, ahora)


# --- retirar (E09 §11.4) -----------------------------------------------------------------


async def _cerrar(
    sesion: AsyncSession,
    oferta: Any,
    destino: str,
    motivo: str,
    ahora: datetime,
    *,
    sin_reserva_vigente: bool,
) -> bool:
    """``publicada → retirada | expirada`` y su entrada ``en_reventa → vigente`` (INV-13), con
    el evento. La oferta ya esta bloqueada."""
    if not await repositorio.cerrar(
        sesion, oferta.id, destino, motivo, ahora, sin_reserva_vigente=sin_reserva_vigente
    ):
        return False
    if not await entradas.retirar_de_reventa(sesion, oferta.entrada_id):
        # INV-13 ya estaba roto: no se tapa, se revierte todo.
        raise RuntimeError("la entrada de una oferta publicada no estaba en_reventa")
    datos: dict[str, Any] = {
        "oferta_id": str(oferta.id),
        "vendedor_cuenta_id": str(oferta.vendedor_cuenta_id),
    }
    if destino == "retirada":
        datos["motivo"] = motivo
    await outbox.publicar(sesion, f"oferta.{destino}", oferta.id, datos, ahora=ahora)
    return True


async def retirar(
    sesion: AsyncSession, usuario: Usuario, oferta_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """``DELETE /reventas/{id}``: solo el vendedor y solo sin reserva vigente (CB-52)."""
    oferta = await repositorio.obtener(sesion, oferta_id, bloquear=True)
    if oferta is None or oferta.vendedor_cuenta_id != usuario.cuenta_id:
        raise _no_existe()
    if oferta.estado != "publicada":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La oferta ya no esta publicada.")
    if dominio.reserva_vigente(oferta.reserva_vence_en, ahora):
        raise _no_disponible("Alguien esta pagando esta oferta; no se puede retirar ahora.")
    if not await _cerrar(
        sesion, oferta, "retirada", dominio.CIERRE_VENDEDOR, ahora, sin_reserva_vigente=True
    ):
        raise RuntimeError("la oferta cambio con el bloqueo tomado")
    return await _vista(sesion, oferta.id, ahora)


async def retirar_de_funcion(
    sesion: AsyncSession,
    funcion_id: UUID,
    ahora: datetime,
    entrada_ids: Sequence[UUID] | None = None,
) -> list[UUID]:
    """Para la cancelacion de una funcion (E08 §1.2 ``funcion.cancelada``; T-041): retira sus
    ofertas publicadas, aunque esten reservadas (el finalizador de esa compra vera la oferta
    cerrada y la funcion cancelada, y devolvera el dinero). Devuelve las entradas que volvieron a
    ``vigente``, para que quien cancela las anule en la misma transaccion (E05 §2.2, CB-06).

    Con ``entrada_ids`` solo toca las ofertas de esas entradas: la cancelacion va compra por
    compra (una transaccion cada una) y cada entrada debe hacer ``en_reventa → vigente →
    anulada`` en la transaccion de su compra, no en la de otra."""
    vueltas: list[UUID] = []
    for oferta_id in await repositorio.publicadas_de_funcion(sesion, funcion_id, entrada_ids):
        oferta = await repositorio.obtener(sesion, oferta_id, bloquear=True)
        if oferta is None:
            continue
        if await _cerrar(
            sesion,
            oferta,
            "retirada",
            dominio.CIERRE_FUNCION_CANCELADA,
            ahora,
            sin_reserva_vigente=False,
        ):
            vueltas.append(oferta.entrada_id)
    return vueltas


# --- comprar (E09 §11.2) -----------------------------------------------------------------


@dataclass(frozen=True)
class PedidoComprobante:
    tipo: str
    dni: str | None = None
    ruc: str | None = None
    razon_social: str | None = None


@dataclass(frozen=True)
class Reserva:
    """La compra creada y el pase que hay que extender despues del ``COMMIT``."""

    compra: dict[str, Any]
    ambito: str
    cuenta_id: UUID
    pase_hasta: datetime


async def comprar(
    sesion: AsyncSession,
    redis: Any,
    entorno: compras.Entorno,
    usuario: Usuario,
    oferta_id: UUID,
    comprobante: PedidoComprobante,
    ahora: datetime,
) -> Reserva:
    oferta = await repositorio.obtener(sesion, oferta_id)
    if oferta is None:
        raise _no_existe()
    if oferta.vendedor_cuenta_id == usuario.cuenta_id:
        # E07 §9 "cliente (no el vendedor)" no fija el codigo (duda 77 de la verificadora): para
        # el vendedor su propia oferta no esta disponible para comprar.
        raise _no_disponible("No puedes comprar tu propia oferta.")
    funcion = await catalogo.obtener_funcion(sesion, oferta.funcion_id)
    assert funcion is not None  # noqa: S101
    ambito = await fila.ambito_de(sesion, funcion.preventa_id)
    await fila.exigir_pase(redis, ambito, usuario.cuenta_id, ahora)  # CB-35
    if oferta.estado != "publicada" or dominio.reserva_vigente(oferta.reserva_vence_en, ahora):
        raise _no_disponible()
    if not catalogo.dominio.venta_web_abierta(funcion.estado, funcion.inicia_en, ahora):
        raise ErrorDeNegocio("VENTA_CERRADA", "La venta de esta funcion ya cerro.")
    original = await entradas.obtener(sesion, oferta.entrada_id)
    assert original is not None  # noqa: S101
    duracion = int(await parametros.valor(sesion, "apartado_duracion_seg"))
    vence_en = ahora + timedelta(seconds=duracion)
    compra_id = await compras.crear_de_reventa(
        sesion,
        entorno,
        usuario,
        compras.PedidoReventa(
            oferta_id=oferta.id,
            funcion_id=oferta.funcion_id,
            asiento_id=original.asiento_id,
            entrada_original_id=original.id,
            precio_centimos=int(oferta.precio_centimos),
            comprobante_tipo=comprobante.tipo,
            dni=comprobante.dni,
            ruc=comprobante.ruc,
            razon_social=comprobante.razon_social,
        ),
        vence_en,
        ahora,
    )
    if not await repositorio.reservar(sesion, oferta.id, compra_id, vence_en, ahora):
        # CB-51: otro comprador la reservo primero (o se retiro o vendio a la vez). La excepcion
        # revierte tambien la compra recien insertada.
        raise _no_disponible()
    gracia = int(await parametros.valor(sesion, "pago_gracia_seg"))
    return Reserva(
        compra=await compras.vista_de(sesion, entorno, compra_id, ahora),
        ambito=ambito,
        cuenta_id=usuario.cuenta_id,
        # Como al apartar: el pase dura lo que la reserva mas la gracia del pago.
        pase_hasta=vence_en + timedelta(seconds=gracia),
    )


# --- finalizador (E09 §11.3, cuerpo de T3 de origen reventa) -------------------------------


async def finalizar(
    sesion: AsyncSession, cifrador: Cifrador, compra: compras.CompraPorFinalizar, ahora: datetime
) -> list[UUID] | None:
    """Corre dentro de T3, con la compra del comprador ya bloqueada. ``None``: la oferta ya no es
    de esta compra (retirada, expirada, vendida a otro, reserva tomada por otro) o la funcion se
    cancelo; compras pasa la compra a ``reembolsando`` y devuelve el total."""
    if compra.oferta_reventa_id is None:
        return None
    oferta = await repositorio.obtener(sesion, compra.oferta_reventa_id, bloquear=True)
    if oferta is None:
        return None
    funcion = await catalogo.obtener_funcion(sesion, oferta.funcion_id)
    # asiento_funcion antes que entrada (orden de bloqueo de compras).
    await inventario.bloquear_vendidos(sesion, oferta.funcion_id, [oferta.entrada_id])
    original = await entradas.obtener(sesion, oferta.entrada_id, bloquear=True)
    ok = (
        oferta.estado == "publicada"
        and oferta.reserva_compra_id == compra.id
        and original is not None
        and original.estado == "en_reventa"
        and funcion is not None
        and funcion.estado != "cancelada"
    )
    if not ok:
        return None
    assert original is not None  # noqa: S101
    (item,) = compra.items

    # 1. Primero se anula la original: entrada_viva_uq no admite dos vivas del mismo asiento.
    if await entradas.anular(sesion, [original.id], "revendida", ahora) != [original.id]:
        raise RuntimeError("la entrada original dejo de estar en_reventa con el bloqueo tomado")
    # 2. Despues, la nueva del comprador.
    (nueva,) = await entradas.emitir(
        sesion,
        cifrador,
        [
            entradas.EntradaPorEmitir(
                funcion_id=oferta.funcion_id,
                asiento_id=original.asiento_id,
                asiento_etiqueta=original.asiento_etiqueta,
                tipo_entrada="adulto",
                precio_centimos=int(oferta.precio_centimos),
                compra_item_id=item.id,
            )
        ],
        cuenta_id=compra.cuenta_id,
        compra_id=compra.id,
        entrada_origen_id=original.id,
        ahora=ahora,
    )
    # 3. El asiento sigue vendido, ahora a la entrada nueva (INV-02).
    if not await inventario.reasignar_entrada(
        sesion, oferta.funcion_id, original.asiento_id, original.id, nueva, ahora
    ):
        raise RuntimeError("el asiento de la entrada revendida no apuntaba a ella")
    if not await repositorio.vender(sesion, oferta.id, compra.id, nueva, ahora):
        raise RuntimeError("la oferta cambio con el bloqueo tomado")
    # 4. Pago al vendedor: un reembolso del neto sobre su propio cobro (S-24). La clave es la de
    #    la oferta: si T3 se repite, no se duplica.
    if original.compra_id is None:
        raise RuntimeError("una entrada revendida sin compra (las cortesias no se revenden)")
    aprobado = next(
        (
            i
            for i in await pagos.intentos_de_compra(sesion, original.compra_id)
            if i.estado == "aprobado"
        ),
        None,
    )
    if aprobado is None:
        raise RuntimeError("la compra del vendedor no tiene un cobro aprobado")
    await pagos.solicitar_reembolso(
        sesion,
        aprobado.id,
        int(oferta.neto_centimos),
        MOTIVO_PAGO_VENDEDOR,
        [],
        f"reventa:{oferta.id}",
        ahora,
        oferta_reventa_id=oferta.id,
    )
    await outbox.publicar(
        sesion,
        "oferta.vendida",
        oferta.id,
        {
            "oferta_id": str(oferta.id),
            "vendedor_cuenta_id": str(oferta.vendedor_cuenta_id),
            "neto_centimos": int(oferta.neto_centimos),
        },
        ahora=ahora,
    )
    return [nueva]


# --- expirar (E09 §11.4; trabajo expirar_ofertas_reventa) ----------------------------------


async def expirar_una(bd: Any, oferta_id: UUID, ahora: datetime) -> bool:
    async with bd.transaccion() as sesion:
        oferta = await repositorio.obtener(sesion, oferta_id, bloquear=True)
        if oferta is None or oferta.estado != "publicada":
            return False
        funcion = await catalogo.obtener_funcion(sesion, oferta.funcion_id)
        if funcion is None or funcion.inicia_en > ahora:
            return False
        return await _cerrar(
            sesion,
            oferta,
            "expirada",
            dominio.CIERRE_INICIO_FUNCION,
            ahora,
            sin_reserva_vigente=True,
        )


async def expirar_ofertas_reventa(ctx: Any) -> bool:
    """Cada 60 s (E02 §9): ofertas ``publicada`` de funciones ya iniciadas y sin reserva vigente
    → ``expirada``; la entrada vuelve a ``vigente`` (RN-33, CB-54). Una oferta reservada se deja:
    su compra se completa (y la oferta queda ``vendida``) o vence y la siguiente vuelta la expira.
    Una transaccion por oferta. Devuelve ``True`` si el lote vino lleno."""
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        funcion_ids = await repositorio.funciones_con_publicadas(sesion)
        basicas = await catalogo.funciones_basicas(sesion, funcion_ids) if funcion_ids else {}
        iniciadas = [f for f, b in basicas.items() if b.inicia_en <= ahora]
        candidatas = (
            await repositorio.por_expirar(sesion, iniciadas, ahora, LOTE_EXPIRAR)
            if iniciadas
            else []
        )
    expiradas = 0
    for oferta_id in candidatas:
        try:
            expiradas += int(await expirar_una(ctx.bd, oferta_id, ahora))
        except Exception:
            _registro.exception("expirar_oferta_fallo", oferta_id=str(oferta_id))
    if expiradas:
        _registro.info("ofertas_expiradas", cantidad=expiradas)
    return len(candidatas) >= LOTE_EXPIRAR and expiradas > 0


# --- correo (plantillas reventa_* de E08 §2) ----------------------------------------------


async def contexto_correo(
    sesion: AsyncSession, oferta_id: UUID
) -> tuple[dict[str, str], list[Any]] | None:
    """Solo lo que se muestra: pelicula, funcion, asiento y montos. Sin datos personales."""
    oferta = await repositorio.obtener(sesion, oferta_id)
    if oferta is None:
        return None
    funcion = await catalogo.obtener_funcion(sesion, oferta.funcion_id)
    entrada = await entradas.obtener(sesion, oferta.entrada_id)
    if funcion is None or entrada is None:
        return None
    return (
        {
            "pelicula": funcion.titulo,
            "funcion": funcion.inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M"),
            "sala": str(funcion.sala_numero),
            "asiento": entrada.asiento_etiqueta,
            "precio": a_texto(oferta.precio_centimos),
            "comision": a_texto(oferta.comision_centimos),
            "neto": a_texto(oferta.neto_centimos),
        },
        [],
    )
