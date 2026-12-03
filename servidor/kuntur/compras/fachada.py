"""Compras: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5).

Apartados por la API (T-018); la compra, el pago (T1, T2, T3), ``expirar_apartados`` y
``conciliar_pagos`` pasos A y B (T-023). El aviso de la pasarela (T-024) llama a
``procesar_resultado_pago``, igual que la respuesta y la conciliacion.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.compras import cancelacion, dominio, flujo, repositorio, servicio
from kuntur.compras.cancelacion import (
    configurar as configurar_cancelacion,
)
from kuntur.compras.cancelacion import (
    contar_afectadas,
    puede_cambiarse_a,
    registrar_retiro_reventa,
)
from kuntur.compras.cancelacion import (
    contexto_correo as contexto_correo_opcion,
)
from kuntur.compras.flujo import (
    CompraPorFinalizar,
    Entorno,
    Finalizador,
    ItemPorFinalizar,
    PedidoCompra,
    PedidoReventa,
    codigos_de,
    contexto_correo,
    correo_de_compra,
    crear_de_reventa,
    cuenta_de_compra,
    datos_para_comprobante,
    emitir,
    procesar_resultado_pago,
    receptor_de_pagos,
    registrar_finalizador,
    registrar_resumen_funciones,
    vista_de,
)
from kuntur.compras.servicio import completadas_desde, rechazos_de_cuenta
from kuntur.compras.titular import impide_borrar as impide_borrar_cuenta
from kuntur.compras.titular import limpiar as limpiar_cuenta_borrada
from kuntur.compras.titular import parte_datos as parte_datos_titular
from kuntur.compras.trabajos import (
    conciliar_pagos,
    expirar_apartados,
    medir_atascadas,
    resolver_opciones_cancelacion,
)
from kuntur.cuentas.fachada import Usuario
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import ZONA_LIMA


@dataclass(frozen=True)
class VentasPanel:
    """``por_dia``: ``fecha, compras, entradas, total_centimos``; ``por_tipo``: ``tipo_entrada,
    entradas, total_centimos``."""

    por_dia: list[Any]
    por_tipo: list[Any]
    compra_ids: list[UUID]


__all__ = [
    "CompraPorFinalizar",
    "Entorno",
    "Finalizador",
    "ItemPorFinalizar",
    "PedidoCompra",
    "PedidoReventa",
    "VentasPanel",
    "autorizador_compra",
    "cancelacion",
    "codigos_de",
    "codigos_y_funciones",
    "completadas_desde",
    "completar_compra",
    "compra_id_por_codigo",
    "compras_para_cuadre",
    "conciliar_pagos",
    "configurar_cancelacion",
    "contar_afectadas",
    "contexto_correo",
    "contexto_correo_opcion",
    "correo_de_compra",
    "crear_de_reventa",
    "cuenta_de_compra",
    "datos_para_comprobante",
    "dominio",
    "emitir",
    "expirar_apartados",
    "impide_borrar_cuenta",
    "limpiar_cuenta_borrada",
    "medir_atascadas",
    "parte_datos_titular",
    "procesar_resultado_pago",
    "puede_cambiarse_a",
    "receptor_de_pagos",
    "rechazos_de_cuenta",
    "registrar_finalizador",
    "registrar_resumen_funciones",
    "registrar_retiro_reventa",
    "resolver_opciones_cancelacion",
    "ventas_entre",
    "ventas_para_panel",
    "vista_de",
]


def autorizador_compra(bd: BaseDatos) -> Any:
    """``compra:<id>`` (E08 §3.1): solo el dueno; si no, ``404 NO_ENCONTRADO``."""

    async def autorizar(identidad: Any, compra_id: str) -> None:
        usuario = identidad.datos
        if not isinstance(usuario, Usuario) or not usuario.es_cliente:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa compra.")
        async with bd.transaccion() as sesion:
            compra = await repositorio.obtener(sesion, UUID(compra_id))
        if compra is None or compra.cuenta_id != usuario.cuenta_id:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa compra.")

    return autorizar


async def completar_compra(
    entorno: Entorno,
    usuario: Usuario,
    funcion_id: UUID,
    asiento_ids: Sequence[UUID],
    tipos: Sequence[str],
    medio: str,
    token: str,
    clave: UUID,
) -> dict[str, Any]:
    """El flujo real de punta a punta (apartar, comprar, pagar) para ``POST
    /api/prueba/compras-completadas`` (V03 §2). Quien llama ya dio el pase y tokenizo."""
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        apartado, posterior = await servicio.apartar(
            sesion, entorno.redis, usuario, funcion_id, asiento_ids, ahora
        )
    await flujo.publicar(entorno, flujo.Avisos(asientos={funcion_id: posterior.cambios}))
    por_asiento = dict(zip(asiento_ids, tipos, strict=True))
    async with entorno.bd.transaccion() as sesion:
        compra = await flujo.crear(
            sesion,
            entorno,
            usuario,
            PedidoCompra(
                apartado_id=UUID(apartado["id"]),
                items=[(UUID(a["asiento_id"]), por_asiento[UUID(a["asiento_id"])])
                       for a in apartado["asientos"]],
                comprobante_tipo="boleta",
            ),
            ahora,
        )  # fmt: skip
    respuesta = await flujo.pagar(
        entorno, usuario, UUID(compra["id"]), clave=clave, medio=medio, token=token
    )
    return respuesta.compra


async def compras_para_cuadre(sesion: AsyncSession, intento_ids: Sequence[UUID]) -> dict[UUID, Any]:
    """Para ``GET /api/prueba/cuadre-dinero``: por intento, su compra y sus entradas vivas."""
    return await repositorio.para_cuadre(sesion, intento_ids)


async def ventas_entre(sesion: AsyncSession, desde: Any, hasta: Any) -> list[Any]:
    """Para ``ventas.csv`` (``reportes``, RF-FIN-03): ``id, codigo, canal, origen, estado,
    funcion_id, total_centimos, comprobante_tipo, receptor_nombre, completada_en, items``."""
    return await repositorio.ventas_entre(sesion, desde, hasta)


async def codigos_y_funciones(sesion: AsyncSession, compra_ids: Sequence[UUID]) -> dict[UUID, Any]:
    """Por ``id``: ``codigo, funcion_id`` (``reembolsos.csv``)."""
    return await repositorio.codigos_y_funciones(sesion, compra_ids)


async def compra_id_por_codigo(sesion: AsyncSession, codigo: str) -> UUID | None:
    """Para ``reclamos``: la compra que el reclamante cita por su ``codigo`` (E07 §10.1)."""
    fila = await repositorio.por_codigo(sesion, codigo)
    return None if fila is None else fila.id


async def ventas_para_panel(
    sesion: AsyncSession,
    desde: datetime | None,
    hasta: datetime | None,
    funcion_ids: Sequence[UUID] | None,
) -> VentasPanel:
    """Para el panel (``reportes``, RF-GER-12): las ventas de ``ventas.csv`` (compras que llegaron
    a ``completada`` con ``completada_en`` en ``[desde, hasta)``), de esas funciones (``None``:
    todas), agregadas en SQL: por dia de Lima, por tipo de entrada y los ids (para los medios)."""
    zona = ZONA_LIMA.key
    return VentasPanel(
        por_dia=await repositorio.ventas_por_dia(sesion, desde, hasta, funcion_ids, zona),
        por_tipo=await repositorio.ventas_por_tipo(sesion, desde, hasta, funcion_ids),
        compra_ids=await repositorio.ids_de_ventas(sesion, desde, hasta, funcion_ids),
    )
