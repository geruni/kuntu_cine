"""Crear los comprobantes pendientes y mostrarlos (E09 §17.1, E07 §10).

El suscriptor solo deja el comprobante ``pendiente`` (no llama al proveedor, E03 §7.2); lo envia
el trabajo ``emitir_comprobantes``. Todo es idempotente por ``clave_idempotencia``
(``compra:<id>``, ``reembolso:<id>``): un evento entregado dos veces (F19) no crea dos.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.comprobantes import dominio, pdf, repositorio
from kuntur.notificaciones.fachada import Adjunto
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.outbox import Evento
from kuntur.plataforma.reloj import en_lima

_registro = structlog.get_logger("kuntur.comprobantes")


@dataclass(frozen=True)
class DatosVenta:
    """Lo que ``compras`` (N6, encima) entrega para la boleta o factura de una compra.

    ``receptor_doc_numero`` va en claro solo en memoria: aqui se vuelve a cifrar.
    """

    compra_id: UUID
    tipo: str  # 'boleta' | 'factura'
    total_centimos: int
    lineas: list[dict[str, Any]]
    receptor_doc_tipo: str | None = None
    receptor_doc_numero: str | None = field(default=None, repr=False)
    receptor_nombre: str | None = field(default=None, repr=False)


FuenteVenta = Callable[[AsyncSession, UUID], Awaitable[DatosVenta | None]]
# (existe, cuenta_id del dueno) de una compra, para el permiso "dueno" de E07 §10.
DuenoCompra = Callable[[AsyncSession, UUID], Awaitable[tuple[bool, UUID | None]]]


@dataclass
class _Config:
    cifrador: Cifrador | None = None
    fuente_venta: FuenteVenta | None = None
    dueno_compra: DuenoCompra | None = None


_config = _Config()


def configurar(cifrador: Cifrador, fuente_venta: FuenteVenta, dueno_compra: DuenoCompra) -> None:
    """Lo llaman ``principal`` y el ``worker`` (E03 §7.3: compras esta encima)."""
    _config.cifrador = cifrador
    _config.fuente_venta = fuente_venta
    _config.dueno_compra = dueno_compra


def _cifrador() -> Cifrador:
    if _config.cifrador is None:
        raise RuntimeError("comprobantes sin configurar")
    return _config.cifrador


# --- crear pendientes ------------------------------------------------------------------------


async def solicitar_comprobante(sesion: AsyncSession, venta: DatosVenta, ahora: datetime) -> UUID:
    """Boleta o factura ``pendiente`` de la compra. Devuelve su id (nuevo o el que ya estaba)."""
    clave = dominio.clave_compra(venta.compra_id)
    dominio.validar_lineas(venta.lineas)
    m = dominio.montos(venta.total_centimos)
    nuevo = await repositorio.insertar(
        sesion,
        {
            "id": uuid6.uuid7(),
            "tipo": venta.tipo,
            "compra_id": venta.compra_id,
            "reembolso_id": None,
            "comprobante_afectado_id": None,
            "receptor_doc_tipo": venta.receptor_doc_tipo,
            "receptor_doc_cifrado": None
            if not venta.receptor_doc_numero
            else _cifrador().cifrar(venta.receptor_doc_numero, dominio.AAD_RECEPTOR),
            "receptor_nombre": venta.receptor_nombre,
            "total_centimos": m.total,
            "base_imponible_centimos": m.base,
            "igv_centimos": m.igv,
            "es_gratuita": False,
            "detalle": {"lineas": venta.lineas},
            "clave_idempotencia": clave,
            "proximo_intento_en": ahora,
            "creado_en": ahora,
        },
    )
    if nuevo is not None:
        return nuevo
    existente = await repositorio.por_clave(sesion, clave)
    assert existente is not None  # noqa: S101 (el conflicto fue por esa clave)
    return UUID(str(existente.id))


async def solicitar_comprobante_cortesia(
    sesion: AsyncSession, cortesia_id: UUID, lineas: list[dict[str, Any]], ahora: datetime
) -> UUID:
    """Boleta ``B001`` gratuita de una cortesia (E09 §17.1, AV-04): total 0 y, en ``detalle``, el
    precio de lista de cada entrada como valor referencial. Sin receptor (no hay comprador).
    Idempotente por ``cortesia:<id>``."""
    clave = dominio.clave_cortesia(cortesia_id)
    dominio.validar_lineas(lineas)
    nuevo = await repositorio.insertar(
        sesion,
        {
            "id": uuid6.uuid7(),
            "tipo": "boleta",
            "compra_id": None,
            "cortesia_id": cortesia_id,
            "reembolso_id": None,
            "comprobante_afectado_id": None,
            "receptor_doc_tipo": None,
            "receptor_doc_cifrado": None,
            "receptor_nombre": None,
            "total_centimos": 0,
            "base_imponible_centimos": 0,
            "igv_centimos": 0,
            "es_gratuita": True,
            "detalle": {"lineas": lineas},
            "clave_idempotencia": clave,
            "proximo_intento_en": ahora,
            "creado_en": ahora,
        },
    )
    if nuevo is not None:
        return nuevo
    existente = await repositorio.por_clave(sesion, clave)
    assert existente is not None  # noqa: S101 (el conflicto fue por esa clave)
    return UUID(str(existente.id))


async def solicitar_nota_credito(
    sesion: AsyncSession,
    reembolso_id: UUID,
    compra_id: UUID,
    monto_centimos: int,
    ahora: datetime,
) -> UUID | None:
    """Nota de credito ``pendiente`` sobre la boleta o factura de la compra (E09 §17.1).

    Si la compra aun no tiene comprobante, primero se crea el de la venta (con su misma clave
    ``compra:<id>``) y luego la nota. Pasa en dos casos:
    - la compra se cobro pero nunca llego a ``completada`` (``reembolsando`` por
      ``falla_post_cobro``): el dinero si se recibio, y V02 CA-RF-CLI-08-2 pide la nota de credito;
      el proveedor no acepta una nota sin documento afectado (duda 119);
    - su ``compra.completada`` todavia no se proceso (la bandeja no garantiza el orden).
    """
    clave = dominio.clave_reembolso(reembolso_id)
    if await repositorio.por_clave(sesion, clave) is not None:
        return None
    afectado = next(
        (c for c in await repositorio.de_compra(sesion, compra_id) if c.tipo != "nota_credito"),
        None,
    )
    if afectado is None:
        if _config.fuente_venta is None:
            raise RuntimeError("comprobantes sin fuente de ventas")
        venta = await _config.fuente_venta(sesion, compra_id)
        if venta is None:
            _registro.error("nota_credito_sin_compra", compra_id=str(compra_id))
            return None
        afectado = await repositorio.obtener(
            sesion, await solicitar_comprobante(sesion, venta, ahora)
        )
        assert afectado is not None  # noqa: S101
    m = dominio.montos(monto_centimos)
    return await repositorio.insertar(
        sesion,
        {
            "id": uuid6.uuid7(),
            "tipo": "nota_credito",
            "compra_id": compra_id,
            "reembolso_id": reembolso_id,
            "comprobante_afectado_id": afectado.id,
            # El mismo receptor del comprobante que se anula (mismo AAD: se copia cifrado).
            "receptor_doc_tipo": afectado.receptor_doc_tipo,
            "receptor_doc_cifrado": afectado.receptor_doc_cifrado,
            "receptor_nombre": afectado.receptor_nombre,
            "total_centimos": m.total,
            "base_imponible_centimos": m.base,
            "igv_centimos": m.igv,
            "es_gratuita": False,
            "detalle": {"lineas": dominio.lineas_nota(monto_centimos, afectado.tipo)},
            "clave_idempotencia": clave,
            "proximo_intento_en": ahora,
            "creado_en": ahora,
        },
    )


# --- suscriptores (E08 §1.2) ---------------------------------------------------------------


async def al_completar_compra(sesion: AsyncSession, evento: Evento) -> None:
    """``compra.completada`` → boleta o factura ``pendiente``. Sin reloj: usa la hora del evento."""
    if _config.fuente_venta is None:
        raise RuntimeError("comprobantes sin fuente de ventas")
    compra_id = UUID(str(evento.datos["compra_id"]))
    venta = await _config.fuente_venta(sesion, compra_id)
    if venta is None:
        _registro.error("comprobante_sin_compra", compra_id=str(compra_id))
        return
    await solicitar_comprobante(sesion, venta, evento.creado_en)


async def al_completar_reembolso(sesion: AsyncSession, evento: Evento) -> None:
    """``reembolso.completado`` → nota de credito, salvo ``pago_sin_compra`` (nunca tuvo
    comprobante; ``compra_id`` nulo)."""
    datos = evento.datos
    if datos.get("motivo") == "pago_sin_compra" or datos.get("compra_id") is None:
        return
    await solicitar_nota_credito(
        sesion,
        UUID(str(datos["reembolso_id"])),
        UUID(str(datos["compra_id"])),
        int(datos["monto_centimos"]),
        evento.creado_en,
    )


# --- vistas (E07 §10) ----------------------------------------------------------------------


def receptor_en_claro(c: Any) -> str | None:
    if c.receptor_doc_cifrado is None:
        return None
    return _cifrador().descifrar(bytes(c.receptor_doc_cifrado), dominio.AAD_RECEPTOR)


def _afectado(c: Any, afectados: dict[UUID, Any]) -> dict[str, Any] | None:
    if c.comprobante_afectado_id is None:
        return None
    a = afectados.get(c.comprobante_afectado_id)
    if a is None:
        return {"id": str(c.comprobante_afectado_id)}
    return {"id": str(a.id), "tipo": a.tipo, "serie": a.serie, "numero": a.numero}


def vista(c: Any, afectados: dict[UUID, Any]) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "tipo": c.tipo,
        "serie": c.serie,
        "numero": c.numero,
        "estado": c.estado,
        "total": a_texto(c.total_centimos),
        "base_imponible": a_texto(c.base_imponible_centimos),
        "igv": a_texto(c.igv_centimos),
        "es_gratuita": c.es_gratuita,
        "receptor": {
            "doc_tipo": c.receptor_doc_tipo,
            "doc_numero_enmascarado": dominio.enmascarar(receptor_en_claro(c)),
            "nombre": c.receptor_nombre,
        },
        "comprobante_afectado": _afectado(c, afectados),
        "emitido_en": None if c.emitido_en is None else en_lima(c.emitido_en),
    }


async def vistas(sesion: AsyncSession, filas: Sequence[Any]) -> list[dict[str, Any]]:
    ids = [c.comprobante_afectado_id for c in filas if c.comprobante_afectado_id is not None]
    afectados = await repositorio.varios(sesion, ids)
    return [vista(c, afectados) for c in filas]


async def vistas_de_compra(sesion: AsyncSession, compra_id: UUID) -> list[dict[str, Any]]:
    return await vistas(sesion, await repositorio.de_compra(sesion, compra_id))


async def resumenes_de_compra(sesion: AsyncSession, compra_id: UUID) -> list[dict[str, Any]]:
    """El campo ``comprobantes`` de la compra (E07 §6.2): ``[{id, tipo, serie, numero, estado,
    total}]``."""
    return [
        {
            "id": str(c.id),
            "tipo": c.tipo,
            "serie": c.serie,
            "numero": c.numero,
            "estado": c.estado,
            "total": a_texto(c.total_centimos),
        }
        for c in await repositorio.de_compra(sesion, compra_id)
    ]


# --- acceso: dueno · reporte.exportar (E07 §10) -------------------------------------------


def _no_existe(que: str = "ese comprobante") -> ErrorDeNegocio:
    return ErrorDeNegocio("NO_ENCONTRADO", f"No existe {que}.")


async def exigir_acceso_compra(
    sesion: AsyncSession, usuario: Any, compra_id: UUID, *, puede_exportar: bool
) -> None:
    """Un cliente solo ve lo suyo (una compra ajena no existe, V01 §5); el personal necesita
    ``reporte.exportar`` (lo revisa quien llama: ``puede_exportar``)."""
    if not usuario.es_cliente:
        if not puede_exportar:
            raise ErrorDeNegocio("SIN_PERMISO", "No tienes permiso para ver comprobantes.")
        return
    if _config.dueno_compra is None:
        raise RuntimeError("comprobantes sin dueno de compras")
    existe, cuenta = await _config.dueno_compra(sesion, compra_id)
    if not existe or cuenta != usuario.cuenta_id:
        raise _no_existe("esa compra")


async def visible(
    sesion: AsyncSession, usuario: Any, comprobante_id: UUID, *, puede_exportar: bool
) -> Any:
    if not usuario.es_cliente and not puede_exportar:
        raise ErrorDeNegocio("SIN_PERMISO", "No tienes permiso para ver comprobantes.")
    c = await repositorio.obtener(sesion, comprobante_id)
    if c is None:
        raise _no_existe()
    if usuario.es_cliente:
        # Las cortesias no tienen compra: nunca son de un cliente por esta ruta.
        if c.compra_id is None:
            raise _no_existe()
        try:
            await exigir_acceso_compra(sesion, usuario, c.compra_id, puede_exportar=False)
        except ErrorDeNegocio:
            raise _no_existe() from None
    return c


# --- para el correo ``comprobante_emitido`` (notificaciones, N2, lo pide al enviar) ----------

NOMBRE_TIPO = {"boleta": "boleta", "factura": "factura", "nota_credito": "nota de crédito"}


async def contexto_correo(
    sesion: AsyncSession, comprobante_id: UUID
) -> tuple[dict[str, str], list[Adjunto]] | None:
    """Valores de la plantilla y el PDF adjunto. ``None`` si no existe o no esta emitido."""
    c = await repositorio.obtener(sesion, comprobante_id)
    if c is None or c.estado != "emitido":
        return None
    (v,) = await vistas(sesion, [c])
    nombre = f"{c.serie}-{c.numero}"
    return (
        {"comprobante": nombre, "tipo_nombre": NOMBRE_TIPO[c.tipo], "total": v["total"]},
        [Adjunto(f"{nombre}.pdf", "application/pdf", pdf.de_comprobante(v, c.detalle["lineas"]))],
    )
