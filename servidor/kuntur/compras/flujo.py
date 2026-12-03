"""La compra completa: crear, pagar (T1), registrar el resultado (T2) y emitir (T3) (E09 §5.1–5.3).

Reglas que este archivo no rompe (G01 §4):

- **Nunca se llama a la pasarela con una transaccion abierta:** T1 → ``COMMIT`` → cobro → T2.
- Los tres caminos del resultado (respuesta, aviso, conciliacion) llaman a
  ``procesar_resultado_pago``, que empieza comprobando si el intento sigue ``en_proceso``. No se
  supone que la respuesta llegue antes que el aviso.
- Un tiempo agotado deja el intento ``en_proceso``: nunca se marca rechazado.
- Orden de bloqueo: ``compra`` → ``apartado`` → ``asiento_funcion`` (por ``asiento_id``) →
  ``entrada``.
- Lo que no puede perderse va a la bandeja de salida dentro de la transaccion; los avisos en vivo,
  despues del ``COMMIT``.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.antifraude import fachada as antifraude
from kuntur.auditoria import fachada as auditoria
from kuntur.caja import fachada as caja
from kuntur.catalogo import fachada as catalogo
from kuntur.compras import dominio, repositorio
from kuntur.comprobantes import fachada as comprobantes
from kuntur.cuentas.fachada import Usuario, exigir_permiso
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import metricas, outbox, telemetria
from kuntur.plataforma.bd import BaseDatos, al_confirmar
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.dinero import a_texto, desde_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.reloj import ZONA_LIMA, Reloj, en_lima

AAD_DOCUMENTO = "compra.receptor_doc_cifrado"  # E10 §6: "<tabla>.<columna>"
INTENTOS_CODIGO = 5
_registro = structlog.get_logger("kuntur.compras")

# --- complementos de modulos de nivel superior (E03 §7.3) ---------------------------------
# La compra de E07 §6.2 lleva el ``funcion_resumen`` de la cartelera (N7); compras es N6. Lo
# registra ``principal``, como en entradas (duda 90).
ResumenFunciones = Callable[[AsyncSession, Sequence[UUID], datetime], Awaitable[dict[UUID, Any]]]
_resumen_funciones: list[ResumenFunciones] = []


def registrar_resumen_funciones(fuente: ResumenFunciones) -> None:
    _resumen_funciones[:] = [fuente]


@dataclass(frozen=True)
class ItemPorFinalizar:
    id: UUID
    asiento_id: UUID
    tipo_entrada: str
    precio_centimos: int


@dataclass(frozen=True)
class CompraPorFinalizar:
    """Lo que un finalizador ve de la compra ``cobrada`` (ya bloqueada por T3)."""

    id: UUID
    cuenta_id: UUID | None
    funcion_id: UUID
    oferta_reventa_id: UUID | None
    total_centimos: int
    items: list[ItemPorFinalizar]


# Cuerpo de T3 de un origen que vive en otro modulo (E03 §7.3: ``reventa`` registra 'reventa').
# Corre en la transaccion de T3, despues del bloqueo de la compra. Devuelve las entradas emitidas
# (la compra pasa a 'completada') o ``None`` si ya no se puede entregar lo cobrado (la compra pasa
# a 'reembolsando' con el reembolso del total, E09 §11.3 "si no"). La compra la cambia compras.
Finalizador = Callable[
    [AsyncSession, Cifrador, CompraPorFinalizar, datetime], Awaitable[list[UUID] | None]
]
_finalizadores: dict[str, Finalizador] = {}


def registrar_finalizador(origen: str, fn: Finalizador) -> None:
    _finalizadores[origen] = fn


@dataclass
class Entorno:
    """Lo que el flujo necesita fuera de la base. Lo arma ``principal`` (API) o el ``worker``."""

    bd: BaseDatos
    reloj: Reloj
    fallas: PuntosDeFalla
    redis: Any
    pagos: pagos.ServicioPagos | None
    cifrador_entradas: Cifrador
    cifrador_datos: Cifrador
    vivo: Any = None  # plataforma.vivo.Vivo; None: sin avisos en vivo (pruebas)


@dataclass
class Avisos:
    """Lo que se publica en vivo despues del ``COMMIT`` (E03 §7.6)."""

    compra: list[dict[str, Any]] = field(default_factory=list)
    asientos: dict[UUID, list[dict[str, Any]]] = field(default_factory=dict)
    liberar_cupo: tuple[str, UUID] | None = None

    def asientos_de(self, funcion_id: UUID, cambios: Sequence[inventario.Cambio]) -> None:
        if cambios:
            self.asientos.setdefault(funcion_id, []).extend(c.a_json() for c in cambios)


async def publicar(entorno: Entorno, avisos: Avisos) -> None:
    """Mejor esfuerzo: nunca lanza (el cambio ya esta confirmado)."""
    try:
        if entorno.vivo is not None:
            for funcion_id, cambios in avisos.asientos.items():
                await entorno.vivo.publicar(
                    f"funcion:{funcion_id}", "asientos.cambiados", {"cambios": cambios}
                )
            for datos in avisos.compra:
                await entorno.vivo.publicar(
                    f"compra:{datos['compra_id']}", "compra.actualizada", datos
                )
        if avisos.liberar_cupo is not None:
            await fila.liberar_cupo(entorno.redis, *avisos.liberar_cupo)
    except Exception:
        _registro.warning("avisos_en_vivo_perdidos")


def actualizada(
    compra_id: UUID, estado: str, pago_estado: str | None, motivo: str | None
) -> dict[str, Any]:
    """``compra.actualizada`` (E08 §3.2)."""
    return {
        "compra_id": str(compra_id),
        "estado": estado,
        "pago_estado": pago_estado,
        "motivo_fin": motivo,
    }


# --- acceso --------------------------------------------------------------------------------


async def _funcion(sesion: AsyncSession, funcion_id: UUID) -> Any:
    funcion = await catalogo.obtener_funcion(sesion, funcion_id)
    if funcion is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    return funcion


def _no_existe() -> ErrorDeNegocio:
    return ErrorDeNegocio("NO_ENCONTRADO", "No existe esa compra.")


async def compra_visible(sesion: AsyncSession, usuario: Usuario, compra_id: UUID) -> Any:
    """``GET /compras/{id}`` (E07 §6): dueno · ``taquilla.vender`` (sede) · ``reembolso.manual``.

    Una compra ajena no existe para un cliente (V01 §5). El personal pasa primero por su permiso,
    para no revelar la existencia a quien no puede verla (como en la duda 93).
    """
    compra = await repositorio.obtener(sesion, compra_id)
    if usuario.es_cliente:
        if compra is None or compra.cuenta_id != usuario.cuenta_id:
            raise _no_existe()
        return compra
    try:
        exigir_permiso(usuario, "reembolso.manual")
    except ErrorDeNegocio:
        sede_id = None
        if compra is not None:
            sede_id = (await _funcion(sesion, compra.funcion_id)).sede_id
        exigir_permiso(usuario, "taquilla.vender", sede_id)
    if compra is None:
        raise _no_existe()
    return compra


def _propia(compra: Any, usuario: Usuario) -> Any:
    if compra is None or compra.cuenta_id is None or compra.cuenta_id != usuario.cuenta_id:
        raise _no_existe()
    return compra


async def _de_taquilla(
    sesion: AsyncSession, usuario: Usuario, compra: Any
) -> tuple[Any, caja.Turno]:
    """Una compra de taquilla para el cajero que la cobra: ``taquilla.vender`` de la sede de la
    funcion (de la base), turno abierto y que la compra sea de ese turno. Devuelve el turno.

    Una compra de otro turno (p. ej. una regularizacion que quedo de un turno ya cerrado) se
    rechaza con ``ESTADO_INVALIDO``: su dinero iria al arqueo de otro turno (duda 135).
    """
    sede_id = (
        usuario.sede_id if compra is None else (await _funcion(sesion, compra.funcion_id)).sede_id
    )
    exigir_permiso(usuario, "taquilla.vender", sede_id)
    if compra is None or compra.canal != "taquilla":
        raise _no_existe()
    turno = await caja.exigir_turno(sesion, usuario)
    if compra.turno_caja_id != turno.id:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La compra es de otro turno de caja.")
    return compra, turno


def _correo_entrega(correo: str | None) -> str | None:
    """Solo forma basica: el proveedor rechaza lo que no se pueda entregar (duda 134)."""
    if correo is None or not correo.strip():
        return None
    correo = correo.strip()
    usuario, arroba, dominio_correo = correo.rpartition("@")
    if not arroba or not usuario or "." not in dominio_correo or any(c.isspace() for c in correo):
        raise ErrorDeNegocio(
            "VALIDACION",
            "El correo de entrega no es valido.",
            errores=[{"campo": "correo_entrega", "mensaje": "Correo invalido"}],
        )
    return correo


# --- vista (E07 §6.2) ----------------------------------------------------------------------


async def vista(
    sesion: AsyncSession, entorno: Entorno, compra: Any, ahora: datetime
) -> dict[str, Any]:
    funcion = await _funcion(sesion, compra.funcion_id)
    etiquetas = {a.id: a.etiqueta for a in await catalogo.plano_de_sala(sesion, funcion.sala_id)}
    items = await repositorio.items(sesion, compra.id)
    intentos = await pagos.intentos_de_compra(sesion, compra.id)
    ultimo = intentos[-1] if intentos else None
    maximo = await parametros.valor(sesion, "pago_max_intentos")
    resumen: dict[UUID, Any] = (
        await _resumen_funciones[0](sesion, [compra.funcion_id], ahora)
        if _resumen_funciones
        else {}
    )
    con_entradas = compra.estado in ("completada", "reembolsada", "reembolsando")
    return {
        "id": str(compra.id),
        "codigo": compra.codigo,
        "canal": compra.canal,
        "origen": compra.origen,
        "estado": compra.estado,
        "funcion": resumen.get(compra.funcion_id) or {"id": str(compra.funcion_id)},
        "total": a_texto(compra.total_centimos),
        "vence_en": en_lima(compra.vence_en),
        "items": [
            {
                "asiento_id": str(i.asiento_id),
                "etiqueta": etiquetas.get(i.asiento_id),
                "tipo_entrada": i.tipo_entrada,
                "precio": a_texto(i.precio_centimos),
            }
            for i in sorted(items, key=lambda i: (etiquetas.get(i.asiento_id) or "", i.asiento_id))
        ],
        "comprobante_solicitado": {"tipo": compra.comprobante_tipo},
        "pago": None
        if ultimo is None
        else {
            "intento_pago_id": str(ultimo.id),
            "medio": ultimo.medio,
            "estado": ultimo.estado,
            "motivo_rechazo": ultimo.motivo_rechazo,
            "reintentable": ultimo.reintentable,
        },
        "intentos_restantes": dominio.intentos_restantes(compra.rechazos, maximo),
        "entradas": await entradas.vistas_de_compra(
            sesion, entorno.cifrador_entradas, compra.id, ahora
        )
        if con_entradas
        else [],
        "reembolsos": [
            pagos.vista_reembolso(r) for r in await pagos.reembolsos_de_compra(sesion, compra.id)
        ],
        "comprobantes": await comprobantes.resumenes_de_compra(sesion, compra.id),
        "motivo_fin": compra.motivo_fin,
    }


async def ver(
    sesion: AsyncSession, entorno: Entorno, usuario: Usuario, compra_id: UUID
) -> dict[str, Any]:
    compra = await compra_visible(sesion, usuario, compra_id)
    return await vista(sesion, entorno, compra, entorno.reloj.ahora())


async def de_cuenta(
    sesion: AsyncSession,
    entorno: Entorno,
    cuenta_id: UUID,
    limite: int,
    cursor: tuple[datetime, UUID] | None,
) -> tuple[list[dict[str, Any]], tuple[datetime, UUID] | None]:
    """``GET /yo/compras`` (RF-CLI-11): las mas recientes primero. ``compra_resumen`` no esta
    definido en E07: es la misma ``compra`` (duda 98)."""
    ahora = entorno.reloj.ahora()
    filas = await repositorio.de_cuenta(sesion, cuenta_id, limite + 1, cursor)
    visibles = filas[:limite]
    items = [await vista(sesion, entorno, c, ahora) for c in visibles]
    siguiente = None
    if len(filas) > limite:
        siguiente = (visibles[-1].creado_en, visibles[-1].id)
    return items, siguiente


async def codigos_de(sesion: AsyncSession, compra_ids: Sequence[UUID]) -> dict[UUID, str]:
    """Para ``entradas.registrar_codigos_compra`` (duda 90)."""
    return await repositorio.codigos(sesion, compra_ids)


# --- comprobantes (E09 §17.1; comprobantes es N4: se lo pasa principal) -----------------


def _linea(
    tipo_entrada: str,
    titulo: str,
    inicia_en: datetime,
    etiqueta: str | None,
    *,
    regularizacion: bool = False,
) -> str:
    momento = inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m %H:%M")
    tipo = tipo_entrada.replace("_", " ")
    titulo = titulo if len(titulo) <= 150 else titulo[:149] + "…"
    concepto = f"Diferencia de tarifa a {tipo}" if regularizacion else f"Entrada {tipo}"
    return f"{concepto} - {titulo} - {momento} - {etiqueta or '?'}"


def datos_para_comprobante(cifrador_datos: Cifrador) -> comprobantes.FuenteVenta:
    """La boleta o factura de una compra: total, lineas y receptor (el documento, descifrado
    solo en memoria para que ``comprobantes`` lo vuelva a cifrar con su propio AAD)."""

    async def fuente(sesion: AsyncSession, compra_id: UUID) -> comprobantes.DatosVenta | None:
        # Orden de bloqueo: la compra primero. Sin esto, el INSERT del comprobante (su FK toma
        # FOR KEY SHARE de la compra) se cruzaba con el suscriptor de reembolso.completado, que
        # ya tiene la compra FOR UPDATE y espera el mismo 'compra:<id>': interbloqueo.
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        receptor = await repositorio.receptor(sesion, compra_id)
        if compra is None or receptor is None:
            return None
        funcion = await _funcion(sesion, compra.funcion_id)
        etiquetas = {
            a.id: a.etiqueta for a in await catalogo.plano_de_sala(sesion, funcion.sala_id)
        }
        items = sorted(
            await repositorio.items(sesion, compra_id),
            key=lambda i: (etiquetas.get(i.asiento_id) or "", i.asiento_id),
        )
        return comprobantes.DatosVenta(
            compra_id=compra.id,
            tipo=compra.comprobante_tipo,
            total_centimos=compra.total_centimos,
            lineas=[
                {
                    "descripcion": _linea(
                        i.tipo_entrada,
                        funcion.titulo,
                        funcion.inicia_en,
                        etiquetas.get(i.asiento_id),
                        regularizacion=compra.origen == "regularizacion",
                    ),
                    "cantidad": 1,
                    "precio_centimos": i.precio_centimos,
                }
                for i in items
            ],
            receptor_doc_tipo=receptor.receptor_doc_tipo,
            receptor_doc_numero=None
            if receptor.receptor_doc_cifrado is None
            else cifrador_datos.descifrar(bytes(receptor.receptor_doc_cifrado), AAD_DOCUMENTO),
            receptor_nombre=receptor.receptor_nombre,
        )

    return fuente


async def contexto_correo(
    sesion: AsyncSession, compra_id: UUID
) -> tuple[dict[str, str], list[Any]] | None:
    """Para las plantillas ``compra_*`` y ``reembolso_en_taquilla`` de ``notificaciones`` (N2):
    solo lo que se muestra (sin DNI ni tokens; el QR se ve en Mis entradas, duda 122)."""
    compra = await repositorio.obtener(sesion, compra_id)
    if compra is None:
        return None
    funcion = await _funcion(sesion, compra.funcion_id)
    etiquetas = {a.id: a.etiqueta for a in await catalogo.plano_de_sala(sesion, funcion.sala_id)}
    asientos = sorted(
        etiquetas.get(i.asiento_id) or "?" for i in await repositorio.items(sesion, compra_id)
    )
    return (
        {
            "codigo": compra.codigo,
            "pelicula": funcion.titulo,
            "funcion": funcion.inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M"),
            "sala": str(funcion.sala_numero),
            "asientos": ", ".join(asientos),
            "total": a_texto(compra.total_centimos),
        },
        [],
    )


async def cuenta_de_compra(sesion: AsyncSession, compra_id: UUID) -> tuple[bool, UUID | None]:
    """Para el permiso "dueno" de ``comprobantes`` (E07 §10)."""
    compra = await repositorio.obtener(sesion, compra_id)
    return (False, None) if compra is None else (True, compra.cuenta_id)


# --- crear (E07 §6.2) ----------------------------------------------------------------------


@dataclass(frozen=True)
class PedidoCompra:
    apartado_id: UUID
    items: list[tuple[UUID, str]]
    comprobante_tipo: str
    dni: str | None = None
    ruc: str | None = None
    razon_social: str | None = None
    correo_entrega: str | None = None


async def crear(
    sesion: AsyncSession, entorno: Entorno, usuario: Usuario, pedido: PedidoCompra, ahora: datetime
) -> dict[str, Any]:
    """``POST /compras``: la compra ``iniciada`` sobre un apartado activo (E05 §2.3)."""
    ap = await inventario.apartado_de(sesion, pedido.apartado_id, bloquear=True)
    turno: caja.Turno | None = None
    correo_entrega: str | None = None
    if usuario.es_cliente:
        if ap is None or ap.cuenta_id is None or ap.cuenta_id != usuario.cuenta_id:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese apartado.")
        if pedido.correo_entrega is not None:
            raise ErrorDeNegocio(
                "VALIDACION",
                "El correo de entrega es solo de taquilla.",
                errores=[{"campo": "correo_entrega", "mensaje": "Solo taquilla"}],
            )
    else:
        # Taquilla (E07 §11): el apartado es del turno abierto del cajero, en su sede.
        funcion = None if ap is None else await _funcion(sesion, ap.funcion_id)
        exigir_permiso(
            usuario, "taquilla.vender", usuario.sede_id if funcion is None else funcion.sede_id
        )
        turno = await caja.exigir_turno(sesion, usuario)
        if ap is None or ap.canal != "taquilla" or ap.turno_caja_id != turno.id:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese apartado.")
        correo_entrega = _correo_entrega(pedido.correo_entrega)
    if await repositorio.de_apartado(sesion, ap.id) is not None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "El apartado ya tiene una compra.")
    if ap.estado != "activo" or ahora >= ap.vence_en:
        raise ErrorDeNegocio("APARTADO_VENCIDO")

    congelados = await inventario.asientos_congelados(sesion, ap)
    items = dominio.armar_items(
        [
            dominio.AsientoApartado(
                a.asiento_id,
                a.etiqueta,
                a.tipo,
                a.precio_adulto_centimos,
                a.precios_por_tipo,
                a.tipos_permitidos,
                a.detalle_precio,
            )
            for a in congelados
        ],
        pedido.items,
    )
    comprobante = dominio.comprobante(
        pedido.comprobante_tipo, pedido.dni, pedido.ruc, pedido.razon_social
    )
    total = sum(i.precio_centimos for i in items)
    dominio.exigir_documento(
        comprobante, total, await parametros.valor(sesion, "boleta_monto_dni_centimos")
    )

    compra_id = uuid6.uuid7()
    datos = {
        "id": compra_id,
        "canal": "web" if turno is None else "taquilla",
        # Venta anonima en taquilla (RN-26): sin cuenta (E06 §7 lo exige).
        "cuenta_id": usuario.cuenta_id if turno is None else None,
        "turno_caja_id": None if turno is None else turno.id,
        "funcion_id": ap.funcion_id,
        "apartado_id": ap.id,
        "total_centimos": total,
        "comprobante_tipo": comprobante.tipo,
        "receptor_doc_tipo": comprobante.doc_tipo,
        "receptor_doc_cifrado": None
        if comprobante.documento is None
        else entorno.cifrador_datos.cifrar(comprobante.documento, AAD_DOCUMENTO),
        "receptor_nombre": comprobante.razon_social,
        # En web se usa el correo de la cuenta (E07 §6.2): no se copia aqui.
        "correo_entrega": correo_entrega,
        "vence_en": ap.vence_en,
        "creado_en": ahora,
    }
    for intento in range(INTENTOS_CODIGO):
        try:
            await repositorio.insertar(sesion, {**datos, "codigo": dominio.nuevo_codigo()})
            break
        except repositorio.ApartadoConCompra:
            raise ErrorDeNegocio("ESTADO_INVALIDO", "El apartado ya tiene una compra.") from None
        except repositorio.CodigoRepetido:
            if intento == INTENTOS_CODIGO - 1:
                raise
    await repositorio.insertar_items(
        sesion,
        [
            {
                "id": uuid6.uuid7(),
                "compra_id": compra_id,
                "asiento_id": i.asiento_id,
                "tipo_entrada": i.tipo_entrada,
                "precio_centimos": i.precio_centimos,
                "precio_adulto_centimos": i.precio_adulto_centimos,
                "detalle_precio": dominio.detalle_json(i.detalle_precio),
            }
            for i in items
        ],
    )
    compra = await repositorio.obtener(sesion, compra_id)
    return await vista(sesion, entorno, compra, ahora)


@dataclass(frozen=True)
class PedidoReventa:
    """Lo que ``reventa`` pasa para crear la compra de una oferta (E09 §11.2)."""

    oferta_id: UUID
    funcion_id: UUID
    asiento_id: UUID
    entrada_original_id: UUID
    precio_centimos: int
    comprobante_tipo: str
    dni: str | None = None
    ruc: str | None = None
    razon_social: str | None = None


async def crear_de_reventa(
    sesion: AsyncSession,
    entorno: Entorno,
    usuario: Usuario,
    pedido: PedidoReventa,
    vence_en: datetime,
    ahora: datetime,
) -> UUID:
    """``INSERT compra`` de origen ``reventa`` (E09 §11.2): web, de la cuenta del comprador, total
    = precio de la oferta, un item ``adulto`` del asiento de la entrada. Se inserta **antes** de la
    reserva porque ``oferta_reventa.reserva_compra_id`` es FK a ``compra``; si la reserva no se
    obtiene, quien llama lanza y la compra se revierte con la transaccion."""
    comprobante = dominio.comprobante(
        pedido.comprobante_tipo, pedido.dni, pedido.ruc, pedido.razon_social
    )
    dominio.exigir_documento(
        comprobante,
        pedido.precio_centimos,
        await parametros.valor(sesion, "boleta_monto_dni_centimos"),
    )
    compra_id = uuid6.uuid7()
    datos = {
        "id": compra_id,
        "canal": "web",
        "origen": "reventa",
        "cuenta_id": usuario.cuenta_id,
        "funcion_id": pedido.funcion_id,
        "apartado_id": None,
        "oferta_reventa_id": pedido.oferta_id,
        "total_centimos": pedido.precio_centimos,
        "comprobante_tipo": comprobante.tipo,
        "receptor_doc_tipo": comprobante.doc_tipo,
        "receptor_doc_cifrado": None
        if comprobante.documento is None
        else entorno.cifrador_datos.cifrar(comprobante.documento, AAD_DOCUMENTO),
        "receptor_nombre": comprobante.razon_social,
        "correo_entrega": None,
        "vence_en": vence_en,
        "creado_en": ahora,
    }
    for intento in range(INTENTOS_CODIGO):
        try:
            await repositorio.insertar(sesion, {**datos, "codigo": dominio.nuevo_codigo()})
            break
        except repositorio.CodigoRepetido:
            if intento == INTENTOS_CODIGO - 1:
                raise
    await repositorio.insertar_items(
        sesion,
        [
            {
                "id": uuid6.uuid7(),
                "compra_id": compra_id,
                "asiento_id": pedido.asiento_id,
                "tipo_entrada": "adulto",
                "precio_centimos": pedido.precio_centimos,
                # Una entrada adulto no se regulariza (RN-17): la tarifa adulto de esta compra es
                # su propio precio.
                "precio_adulto_centimos": pedido.precio_centimos,
                "detalle_precio": dominio.detalle_json(
                    {
                        "reventa": {
                            "oferta_id": str(pedido.oferta_id),
                            "entrada_original_id": str(pedido.entrada_original_id),
                            "precio_centimos": pedido.precio_centimos,
                        }
                    }
                ),
            }
        ],
    )
    return compra_id


async def vista_de(
    sesion: AsyncSession, entorno: Entorno, compra_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """La ``compra`` de E07 §6.2 por su id, sin control de acceso (quien llama ya lo hizo)."""
    compra = await repositorio.obtener(sesion, compra_id)
    if compra is None:
        raise _no_existe()
    return await vista(sesion, entorno, compra, ahora)


# --- pagar (E09 §5.1) ----------------------------------------------------------------------


@dataclass(frozen=True)
class Respuesta:
    """Resultado de ``POST /compras/{id}/pagos``: ``estado`` HTTP y la compra."""

    estado: Literal[200, 202]
    compra: dict[str, Any]


def _rechazo(intento: Any, compra: Any, max_intentos: int) -> ErrorDeNegocio:
    return ErrorDeNegocio(
        "PAGO_RECHAZADO",
        "El pago fue rechazado.",
        motivo=intento.motivo_rechazo,
        reintentable=bool(intento.reintentable),
        intentos_restantes=dominio.intentos_restantes(compra.rechazos, max_intentos),
        compra_estado=compra.estado,
    )


async def _responder(
    entorno: Entorno, compra_id: UUID, intento_id: UUID, *, desconocido: bool = False
) -> Respuesta:
    """La respuesta segun el estado del intento y de la compra (E07 §6.3).

    ``desconocido``: la pasarela no dio resultado (o dio ``pendiente``). E09 §5.1 responde ``202``
    con la compra tal como este, aunque otro camino (el aviso, que puede llegar antes de que se
    agote el tiempo) ya la haya resuelto.
    """
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id)
        intento = await pagos.intento(sesion, intento_id)
        assert compra is not None and intento is not None  # noqa: S101
        if desconocido:
            return Respuesta(202, await vista(sesion, entorno, compra, ahora))
        if intento.estado == "rechazado":
            raise _rechazo(intento, compra, await parametros.valor(sesion, "pago_max_intentos"))
        cuerpo = await vista(sesion, entorno, compra, ahora)
    return Respuesta(202 if intento.estado == "en_proceso" else 200, cuerpo)


async def pagar(
    entorno: Entorno,
    usuario: Usuario,
    compra_id: UUID,
    *,
    clave: UUID,
    medio: str,
    token: str | None,
    monto_recibido: str | None = None,
) -> Respuesta:
    """E09 §5.1. Tramo ``compra.pagar`` y ``kc_compra_duracion_seg{tramo="pagar"}``."""
    with telemetria.tramo("compra.pagar", medio=medio), metricas.medir_compra("pagar"):
        return await _pagar(
            entorno,
            usuario,
            compra_id,
            clave=clave,
            medio=medio,
            token=token,
            monto_recibido=monto_recibido,
        )


async def _pagar(
    entorno: Entorno,
    usuario: Usuario,
    compra_id: UUID,
    *,
    clave: UUID,
    medio: str,
    token: str | None,
    monto_recibido: str | None = None,
) -> Respuesta:
    if medio == "efectivo":
        # Efectivo solo en taquilla (E07 §6.3, RN-22).
        if usuario.es_cliente:
            raise ErrorDeNegocio(
                "VALIDACION",
                "El efectivo se paga en taquilla.",
                errores=[{"campo": "medio", "mensaje": "Solo en taquilla"}],
            )
        if monto_recibido is None:
            raise ErrorDeNegocio(
                "VALIDACION",
                "Falta el monto recibido.",
                errores=[{"campo": "monto_recibido", "mensaje": "Requerido"}],
            )
        return await _pagar_en_efectivo(entorno, usuario, compra_id, clave, monto_recibido)
    if not token:
        raise ErrorDeNegocio(
            "VALIDACION", "Falta el token.", errores=[{"campo": "token", "mensaje": "Requerido"}]
        )
    servicio = entorno.pagos

    # --- T1: registrar la intencion -------------------------------------------------------
    ahora = entorno.reloj.ahora()
    reanudar_emision = False
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if usuario.es_cliente:
            compra = _propia(compra, usuario)
        else:
            compra, _ = await _de_taquilla(sesion, usuario, compra)
        previo = await pagos.intento_por_clave(sesion, compra.id, clave)
        if previo is not None:
            if not pagos.misma_peticion(previo, medio, token):
                raise ErrorDeNegocio("IDEMPOTENCIA_CONFLICTO")
            if previo.estado == "rechazado":
                raise _rechazo(previo, compra, await parametros.valor(sesion, "pago_max_intentos"))
            # Aprobado con la compra aun 'cobrada' (la emision fallo antes): se reintenta T3,
            # que es idempotente.
            reanudar_emision = previo.estado == "aprobado" and compra.estado == "cobrada"
            intento_id = previo.id
        else:
            intentos = await pagos.intentos_de_compra(sesion, compra.id)
            dominio.exigir_pagable(
                estado=compra.estado,
                hay_en_proceso=any(i.estado == "en_proceso" for i in intentos),
                vence_en=compra.vence_en,
                ahora=ahora,
                medio=medio,
                total_centimos=compra.total_centimos,
                yape_max_centimos=await parametros.valor(sesion, "yape_max_cargo_centimos"),
            )
            if compra.cuenta_id is not None:
                await antifraude.exigir_pagos_libres(sesion, compra.cuenta_id, ahora)  # R2
            if servicio is None:
                raise ErrorDeNegocio(
                    "PASARELA_NO_DISPONIBLE",
                    "No hay pasarela configurada.",
                    cabeceras={"Retry-After": "30"},
                )
            # Antes de crear el intento: si el circuito no deja pasar, no se crea nada.
            await servicio.permitir_cobro()
            nuevo = await pagos.registrar_intento(
                sesion,
                compra_id=compra.id,
                clave_idempotencia=clave,
                medio=medio,
                token=token,
                pasarela=servicio.nombre_pasarela,
                monto_centimos=compra.total_centimos,
                ahora=ahora,
            )
            intento_id = nuevo.id
    if previo is not None:
        if reanudar_emision:
            await emitir(entorno, compra.id)
        return await _responder(entorno, compra.id, intento_id)
    assert servicio is not None  # noqa: S101
    await publicar(
        entorno, Avisos(compra=[actualizada(compra.id, compra.estado, "en_proceso", None)])
    )

    # --- llamada externa, sin transaccion ------------------------------------------------
    await entorno.fallas.punto("antes_de_cobrar")
    resultado = await servicio.cobrar(
        intento_id=intento_id,
        monto_centimos=compra.total_centimos,
        medio=medio,
        token=token,
        referencia=compra.codigo,
    )
    await entorno.fallas.punto("despues_de_cobrar")

    # --- T2 (y T3) ------------------------------------------------------------------------
    if resultado is not None:
        await procesar_resultado_pago(entorno, intento_id, resultado, "respuesta")
    # Sin respuesta o 'pendiente': el intento sigue en_proceso; lo resuelve el aviso o la
    # conciliacion (E09 §5.1). Nunca se marca rechazado por tiempo.
    desconocido = resultado is None or resultado.estado == "pendiente"
    if desconocido:
        metricas.m().pagos.add(
            1, {"resultado": "en_proceso", "medio": medio, "resuelto_por": "ninguno"}
        )
    return await _responder(entorno, compra.id, intento_id, desconocido=desconocido)


async def _pagar_en_efectivo(
    entorno: Entorno, usuario: Usuario, compra_id: UUID, clave: UUID, monto_recibido: str
) -> Respuesta:
    """Efectivo en taquilla (E09 §5.3): **una sola transaccion** crea el intento ``aprobado``
    (pasarela ``caja``), pasa la compra a ``cobrada`` y ejecuta el cuerpo de T3 (entradas y
    movimiento de caja). No hay sistema externo que llamar.

    ``monto_recibido`` menor al total es ``VALIDACION`` y no crea intento. La misma clave con el
    mismo monto responde lo mismo (con el mismo ``vuelto``); con otro monto,
    ``IDEMPOTENCIA_CONFLICTO``.
    """
    recibido = desde_texto(monto_recibido, "monto_recibido")
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    async with entorno.bd.transaccion() as sesion:
        compra, _ = await _de_taquilla(
            sesion, usuario, await repositorio.obtener(sesion, compra_id, bloquear=True)
        )
        previo = await pagos.intento_por_clave(sesion, compra.id, clave)
        if previo is not None:
            if not pagos.misma_peticion(previo, "efectivo", monto_recibido):
                raise ErrorDeNegocio("IDEMPOTENCIA_CONFLICTO")
        else:
            intentos = await pagos.intentos_de_compra(sesion, compra.id)
            dominio.exigir_pagable(
                estado=compra.estado,
                hay_en_proceso=any(i.estado == "en_proceso" for i in intentos),
                vence_en=compra.vence_en,
                ahora=ahora,
                medio="efectivo",
                total_centimos=compra.total_centimos,
                yape_max_centimos=0,  # no aplica al efectivo
            )
            if recibido < compra.total_centimos:
                raise ErrorDeNegocio(
                    "VALIDACION",
                    "El monto recibido es menor al total.",
                    errores=[{"campo": "monto_recibido", "mensaje": "Menor al total"}],
                )
            await pagos.registrar_efectivo(
                sesion,
                compra_id=compra.id,
                clave_idempotencia=clave,
                monto_centimos=compra.total_centimos,
                monto_recibido=monto_recibido,
                ahora=ahora,
            )
            if not await repositorio.pasar(sesion, compra.id, "iniciada", "cobrada", ahora):
                raise RuntimeError("la compra dejo de estar iniciada con el bloqueo tomado")
            _contar_pago(sesion, "aprobado", "efectivo", "caja")
            await outbox.publicar(
                sesion, "compra.cobrada", compra.id, {"compra_id": str(compra.id)}, ahora=ahora
            )
            await _cuerpo_t3(sesion, entorno, compra, ahora, avisos)
            await entorno.fallas.punto("durante_emision")  # dentro de la transaccion: ROLLBACK
    if previo is None:
        await entorno.fallas.punto("despues_de_emitir")
        await publicar(entorno, avisos)
    async with entorno.bd.transaccion() as sesion:
        final: Any = await repositorio.obtener(sesion, compra_id)
        cuerpo = await vista(sesion, entorno, final, entorno.reloj.ahora())
    cuerpo["vuelto"] = a_texto(recibido - final.total_centimos)
    return Respuesta(200, cuerpo)


# --- T2 (E09 §5.2) -------------------------------------------------------------------------


def _contar_pago(sesion: AsyncSession, resultado: str, medio: str, resuelto_por: str) -> None:
    """``kc_pagos_total`` despues del ``COMMIT`` del intento (un ``ROLLBACK`` no cuenta)."""
    etiquetas = {"resultado": resultado, "medio": medio, "resuelto_por": resuelto_por}

    async def contar() -> None:
        metricas.m().pagos.add(1, etiquetas)

    al_confirmar(sesion, contar)


async def procesar_resultado_pago(
    entorno: Entorno,
    intento_id: UUID,
    resultado: pagos.ResultadoCargo,
    origen: Literal["respuesta", "aviso", "conciliacion"],
) -> None:
    """Idempotente. Si el intento ya no esta ``en_proceso``, otro camino ya lo proceso."""
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    cobrada = False
    compra_id: UUID | None = None
    async with entorno.bd.transaccion() as sesion:
        sin_bloqueo = await pagos.intento(sesion, intento_id)
        if sin_bloqueo is None:
            return
        compra_id = sin_bloqueo.compra_id
        # Orden de bloqueo: la compra antes que el intento.
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        intento = await pagos.intento(sesion, intento_id, para_actualizar=True)
        if compra is None or intento is None or intento.estado != "en_proceso":
            return
        if resultado.estado == "pendiente":
            await pagos.aplicar_resultado(sesion, intento_id, resultado, origen, ahora)
            return
        if not await pagos.aplicar_resultado(sesion, intento_id, resultado, origen, ahora):
            return
        _contar_pago(sesion, resultado.estado, intento.medio, origen)
        if resultado.estado == "aprobado":
            # E05 §2.3 regla 1: con un intento en proceso la compra no salio de 'iniciada'.
            if await repositorio.pasar(sesion, compra.id, "iniciada", "cobrada", ahora):
                await outbox.publicar(
                    sesion, "compra.cobrada", compra.id, {"compra_id": str(compra.id)}, ahora=ahora
                )
                cobrada = True
            else:
                _registro.error("cobro_de_compra_no_iniciada", estado=compra.estado)
            avisos.compra.append(actualizada(compra.id, "cobrada", "aprobado", None))
        else:
            await _registrar_rechazo(sesion, compra, resultado, ahora, avisos)
    await publicar(entorno, avisos)
    await entorno.fallas.punto("despues_de_registrar_cobro")
    if cobrada and compra_id is not None:
        await emitir(entorno, compra_id)


def receptor_de_pagos(entorno: Entorno) -> pagos.Receptor:
    """Lo que ``pagos`` llama al conocer un resultado por el aviso (E03 §7.3)."""

    async def recibir(
        intento_id: UUID,
        resultado: pagos.ResultadoCargo,
        origen: Literal["respuesta", "aviso", "conciliacion"],
    ) -> None:
        await procesar_resultado_pago(entorno, intento_id, resultado, origen)

    return recibir


async def _registrar_rechazo(
    sesion: AsyncSession,
    compra: Any,
    resultado: pagos.ResultadoCargo,
    ahora: datetime,
    avisos: Avisos,
) -> None:
    rechazos = await repositorio.sumar_rechazo(sesion, compra.id)
    if compra.cuenta_id is not None:
        # R2 y R5 en esta transaccion (E09 §5.2): el intento ya esta 'rechazado' y se cuenta con
        # los demas guardados, asi que el mismo resultado procesado dos veces no suma dos.
        await antifraude.registrar_fallo("pago", compra.cuenta_id, sesion=sesion, ahora=ahora)
    ap = (
        None
        if compra.apartado_id is None
        else await inventario.apartado_de(sesion, compra.apartado_id, bloquear=True)
    )
    if compra.origen == "reventa":
        # Sin apartado: lo que se puede seguir pagando es la reserva de la oferta, que vence con
        # la compra (E09 §11.2). Un rechazo reintentable con la reserva vigente deja la compra
        # 'iniciada', como con un apartado activo.
        vigente = ahora < compra.vence_en
    else:
        vigente = ap is not None and ap.estado == "activo"
    destino = dominio.destino_tras_resultado(
        estado_resultado="rechazado",
        reintentable=resultado.reintentable,
        rechazos_tras_este=rechazos,
        max_intentos=await parametros.valor(sesion, "pago_max_intentos"),
        apartado_activo=vigente,
    )
    cuenta = None if compra.cuenta_id is None else str(compra.cuenta_id)
    estado = compra.estado
    if destino == "fallida":
        motivo = resultado.motivo or "rechazado"
        if await repositorio.pasar(
            sesion, compra.id, "iniciada", "fallida", ahora, motivo_fin=motivo
        ):
            estado = "fallida"
            if ap is not None:
                cambios = await inventario.liberar_apartado(sesion, ap.id, "fallido", ahora)
                avisos.asientos_de(ap.funcion_id, cambios or [])
            await outbox.publicar(
                sesion,
                "compra.fallida",
                compra.id,
                {"compra_id": str(compra.id), "cuenta_id": cuenta, "motivo": motivo},
                ahora=ahora,
            )
    elif destino == "expirada":
        motivo = dominio.MOTIVO_APARTADO_VENCIDO
        if await repositorio.pasar(
            sesion, compra.id, "iniciada", "expirada", ahora, motivo_fin=motivo
        ):
            estado = "expirada"
            await outbox.publicar(
                sesion,
                "compra.expirada",
                compra.id,
                {"compra_id": str(compra.id), "cuenta_id": cuenta, "motivo": motivo},
                ahora=ahora,
            )
    avisos.compra.append(
        actualizada(compra.id, estado, "rechazado", None if estado == "iniciada" else motivo)
    )


# --- T3 (E09 §5.3) -------------------------------------------------------------------------


async def emitir(entorno: Entorno, compra_id: UUID) -> None:
    """Idempotente: solo actua sobre una compra ``cobrada``. Tramo ``compra.emitir``."""
    with telemetria.tramo("compra.emitir"), metricas.medir_compra("emitir"):
        await _emitir(entorno, compra_id)


async def _emitir(entorno: Entorno, compra_id: UUID) -> None:
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if compra is None or compra.estado != "cobrada":
            return
        await _cuerpo_t3(sesion, entorno, compra, ahora, avisos)
        await entorno.fallas.punto("durante_emision")  # dentro de T3: provoca ROLLBACK
    await entorno.fallas.punto("despues_de_emitir")
    await publicar(entorno, avisos)


async def _cuerpo_t3(
    sesion: AsyncSession, entorno: Entorno, compra: Any, ahora: datetime, avisos: Avisos
) -> None:
    """El cuerpo de T3 segun el origen, sobre una compra ``cobrada`` ya bloqueada."""
    if compra.origen == "venta":
        await _emitir_venta(sesion, entorno, compra, ahora, avisos)
    elif compra.origen == "regularizacion":
        await _emitir_regularizacion(sesion, compra, ahora, avisos)
    else:
        await _emitir_con_finalizador(sesion, entorno, compra, ahora, avisos)


async def _emitir_con_finalizador(
    sesion: AsyncSession, entorno: Entorno, compra: Any, ahora: datetime, avisos: Avisos
) -> None:
    """Cuerpo de T3 de un origen registrado (``reventa``, E09 §11.3). Sin finalizador se lanza:
    la compra queda 'cobrada' y la retoma ``conciliar_pagos`` cuando el proceso lo tenga."""
    finalizador = _finalizadores.get(compra.origen)
    if finalizador is None:
        raise RuntimeError(f"sin finalizador para el origen {compra.origen}")
    items = await repositorio.items(sesion, compra.id)
    entrada_ids = await finalizador(
        sesion,
        entorno.cifrador_entradas,
        CompraPorFinalizar(
            id=compra.id,
            cuenta_id=compra.cuenta_id,
            funcion_id=compra.funcion_id,
            oferta_reventa_id=compra.oferta_reventa_id,
            total_centimos=compra.total_centimos,
            items=[
                ItemPorFinalizar(i.id, i.asiento_id, i.tipo_entrada, int(i.precio_centimos))
                for i in items
            ],
        ),
        ahora,
    )
    if entrada_ids is None:
        await _a_reembolsando(sesion, compra, ahora, avisos)
    else:
        if not await repositorio.pasar(sesion, compra.id, "cobrada", "completada", ahora):
            raise RuntimeError("la compra dejo de estar cobrada con el bloqueo tomado")
        await outbox.publicar(
            sesion,
            "compra.completada",
            compra.id,
            {
                "compra_id": str(compra.id),
                "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
                "funcion_id": str(compra.funcion_id),
                "canal": compra.canal,
                "origen": compra.origen,
                "total_centimos": compra.total_centimos,
                "entrada_ids": [str(e) for e in entrada_ids],
            },
            ahora=ahora,
        )
        avisos.compra.append(actualizada(compra.id, "completada", "aprobado", None))
    if compra.cuenta_id is not None and compra.canal == "web":
        # Como en una venta: el pase con que se compro se suelta al terminar T3 (duda 102).
        funcion = await _funcion(sesion, compra.funcion_id)
        avisos.liberar_cupo = (await fila.ambito_de(sesion, funcion.preventa_id), compra.cuenta_id)


async def _medio_aprobado(sesion: AsyncSession, compra_id: UUID) -> Any:
    return next(
        i for i in await pagos.intentos_de_compra(sesion, compra_id) if i.estado == "aprobado"
    )


async def _a_reembolsando(
    sesion: AsyncSession, compra: Any, ahora: datetime, avisos: Avisos
) -> None:
    """``cobrada → reembolsando`` con el reembolso del total en la misma transaccion (E09 §5.3):
    si se revierte, no queda ni la compra en reembolsando ni el reembolso."""
    motivo = dominio.MOTIVO_FALLA_POST_COBRO
    if not await repositorio.pasar(
        sesion, compra.id, "cobrada", "reembolsando", ahora, motivo_fin=motivo
    ):
        raise RuntimeError("la compra dejo de estar cobrada con el bloqueo tomado")
    aprobado = await _medio_aprobado(sesion, compra.id)
    await pagos.solicitar_reembolso(
        sesion, aprobado.id, compra.total_centimos, motivo, [], f"falla:{compra.id}", ahora
    )
    await outbox.publicar(
        sesion,
        "compra.reembolsando",
        compra.id,
        {
            "compra_id": str(compra.id),
            "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
            "motivo": motivo,
        },
        ahora=ahora,
    )
    avisos.compra.append(actualizada(compra.id, "reembolsando", "aprobado", motivo))


async def _emitir_regularizacion(
    sesion: AsyncSession, compra: Any, ahora: datetime, avisos: Avisos
) -> None:
    """Cuerpo de T3 de ``origen = 'regularizacion'`` (E09 §17.3). Orden de bloqueo: ``compra`` (ya
    tomada) → ``entrada``. El precio de la entrada no cambia."""
    entrada = await entradas.obtener(sesion, compra.entrada_regularizada_id, bloquear=True)
    ok = (
        entrada is not None
        and entrada.estado == "vigente"
        and entrada.tipo_entrada != "adulto"
        and not entrada.es_cortesia
    )
    if not ok or not await entradas.regularizar(sesion, entrada.id):
        await _a_reembolsando(sesion, compra, ahora, avisos)
        return
    aprobado = await _medio_aprobado(sesion, compra.id)
    await caja.registrar_movimiento(
        sesion,
        compra.turno_caja_id,
        "diferencia_tarifa",
        aprobado.medio,
        compra.total_centimos,
        ahora,
        compra_id=compra.id,
        entrada_id=entrada.id,
    )
    if not await repositorio.pasar(sesion, compra.id, "cobrada", "completada", ahora):
        raise RuntimeError("la compra dejo de estar cobrada con el bloqueo tomado")
    await outbox.publicar(
        sesion,
        "compra.completada",
        compra.id,
        {
            "compra_id": str(compra.id),
            "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
            "funcion_id": str(compra.funcion_id),
            "canal": compra.canal,
            "origen": compra.origen,
            "total_centimos": compra.total_centimos,
            # No se emite ninguna entrada: la regularizada ya existia.
            "entrada_ids": [],
        },
        ahora=ahora,
    )
    avisos.compra.append(actualizada(compra.id, "completada", "aprobado", None))


async def _emitir_venta(
    sesion: AsyncSession, entorno: Entorno, compra: Any, ahora: datetime, avisos: Avisos
) -> None:
    ap = await inventario.apartado_de(sesion, compra.apartado_id, bloquear=True)
    asientos = await inventario.bloquear_asientos_de_apartado(sesion, ap.id)
    items = await repositorio.items(sesion, compra.id)
    funcion = await _funcion(sesion, compra.funcion_id)
    cuenta = None if compra.cuenta_id is None else str(compra.cuenta_id)
    ok = (
        ap.estado == "activo"
        and sorted(asientos) == sorted(i.asiento_id for i in items)
        and funcion.estado != "cancelada"
    )
    if ok:
        etiquetas = {
            a.asiento_id: a.etiqueta for a in await inventario.asientos_congelados(sesion, ap)
        }
        entrada_ids = await entradas.emitir(
            sesion,
            entorno.cifrador_entradas,
            [
                entradas.EntradaPorEmitir(
                    funcion_id=compra.funcion_id,
                    asiento_id=i.asiento_id,
                    asiento_etiqueta=etiquetas[i.asiento_id],
                    tipo_entrada=i.tipo_entrada,
                    precio_centimos=i.precio_centimos,
                    compra_item_id=i.id,
                )
                for i in items
            ],
            cuenta_id=compra.cuenta_id,
            compra_id=compra.id,
            ahora=ahora,
        )
        cambios = await inventario.marcar_vendidos(
            sesion,
            ap.id,
            {i.asiento_id: e for i, e in zip(items, entrada_ids, strict=True)},
            ahora,
        )
        if compra.canal == "taquilla":
            # E09 §5.3: la venta entra al arqueo del turno con el medio con que se pago.
            aprobado = await _medio_aprobado(sesion, compra.id)
            await caja.registrar_movimiento(
                sesion,
                compra.turno_caja_id,
                "venta",
                aprobado.medio,
                compra.total_centimos,
                ahora,
                compra_id=compra.id,
            )
        if not await repositorio.pasar(sesion, compra.id, "cobrada", "completada", ahora):
            raise RuntimeError("la compra dejo de estar cobrada con el bloqueo tomado")
        await outbox.publicar(
            sesion,
            "compra.completada",
            compra.id,
            {
                "compra_id": str(compra.id),
                "cuenta_id": cuenta,
                "funcion_id": str(compra.funcion_id),
                "canal": compra.canal,
                "origen": compra.origen,
                "total_centimos": compra.total_centimos,
                "entrada_ids": [str(e) for e in entrada_ids],
            },
            ahora=ahora,
        )
        avisos.asientos_de(ap.funcion_id, cambios)
        avisos.compra.append(actualizada(compra.id, "completada", "aprobado", None))
    else:
        await _a_reembolsando(sesion, compra, ahora, avisos)
        if ap.estado == "activo":
            liberados = await inventario.liberar_apartado(sesion, ap.id, "fallido", ahora)
            avisos.asientos_de(ap.funcion_id, liberados or [])
    if compra.cuenta_id is not None and compra.canal == "web":
        avisos.liberar_cupo = (ap.ambito_fila, compra.cuenta_id)


# --- cancelacion por el cliente (E09 §7) ---------------------------------------------------

MOTIVO_CANCELACION = "cancelacion_cliente"


async def cancelar(
    sesion: AsyncSession, entorno: Entorno, usuario: Usuario, compra_id: UUID, ahora: datetime
) -> tuple[dict[str, Any], Avisos]:
    """``POST /compras/{id}/cancelacion`` (RF-CLI-16, RN-27, RN-28, RN-30), en la transaccion de
    la peticion: no llama a la pasarela (el reembolso lo envia ``procesar_reembolsos``).

    Orden de bloqueo: ``compra`` → ``asiento_funcion`` (por ``asiento_id``) → ``entrada`` →
    ``intento_pago``.
    """
    compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
    if usuario.es_cliente:
        compra = _propia(compra, usuario)
    else:
        # Taquilla solo cancela compras de taquilla de su sede (E07 §6).
        sede_id = None if compra is None else (await _funcion(sesion, compra.funcion_id)).sede_id
        exigir_permiso(usuario, "taquilla.vender", sede_id)
        if compra is None or compra.canal != "taquilla":
            raise _no_existe()
    if compra.estado != "completada" or compra.origen == "regularizacion":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Esta compra no se puede cancelar.")
    filas = await entradas.de_compra(sesion, compra.id)
    vigentes = [e for e in filas if e.estado == "vigente"]
    # Tras un cambio de funcion (§8) las entradas son de la funcion destino.
    funcion = await _funcion(sesion, vigentes[0].funcion_id if vigentes else compra.funcion_id)
    plazo = timedelta(minutes=await parametros.valor(sesion, "reembolso_plazo_min"))
    if ahora > funcion.inicia_en - plazo:
        raise ErrorDeNegocio("FUERA_DE_PLAZO", "Ya paso el plazo para cancelar.")
    if any(e.estado == "en_reventa" for e in filas):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Retira primero la oferta de reventa.")
    if not vigentes:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La compra no tiene entradas vigentes.")

    ids = [e.id for e in vigentes]
    await inventario.bloquear_vendidos(sesion, funcion.id, ids)
    anuladas = await entradas.anular(sesion, ids, "reembolso", ahora)
    if not anuladas:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La compra no tiene entradas vigentes.")
    if len(anuladas) != len(ids):
        # Alguna dejo de estar 'vigente' entre la lectura y el bloqueo (p. ej. se publico en
        # reventa a la vez): la regla es la de arriba, toda la compra o nada (ROLLBACK).
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Una entrada de la compra cambio de estado.")
    cambios = await inventario.liberar_vendidos(sesion, funcion.id, anuladas, ahora)
    precio = {e.id: e.precio_centimos for e in vigentes}
    aprobado = next(
        i for i in await pagos.intentos_de_compra(sesion, compra.id) if i.estado == "aprobado"
    )
    await pagos.solicitar_reembolso(
        sesion,
        aprobado.id,
        sum(precio[e] for e in anuladas),
        MOTIVO_CANCELACION,
        anuladas,
        f"cancelacion:{compra.id}",
        ahora,
        solicitado_por=usuario.cuenta_id,
    )
    avisos = Avisos()
    avisos.asientos_de(funcion.id, cambios)
    avisos.compra.append(actualizada(compra.id, compra.estado, "aprobado", None))
    return await vista(sesion, entorno, compra, ahora), avisos


# --- suscriptor de reembolso.completado (E09 §5.8) -----------------------------------------

_SIN_EFECTO = ("pago_sin_compra", "pago_a_vendedor_reventa")
_POR_CANCELACION = ("cancelacion_cliente", "cancelacion_funcion", "manual_reclamo")
_ANULADA_DEVUELTA = ("reembolso", "funcion_cancelada")


async def al_completar_reembolso(sesion: AsyncSession, evento: outbox.Evento) -> None:
    """Avanza la compra segun la tabla de E09 §5.8. Idempotente: ``UPDATE … WHERE estado``."""
    datos = evento.datos
    motivo, compra_id = datos.get("motivo"), datos.get("compra_id")
    if motivo in _SIN_EFECTO or compra_id is None:
        return
    compra = await repositorio.obtener(sesion, UUID(str(compra_id)), bloquear=True)
    if compra is None:
        return
    ahora = evento.creado_en
    paso = False
    if motivo == dominio.MOTIVO_FALLA_POST_COBRO:
        paso = await repositorio.pasar(sesion, compra.id, "reembolsando", "reembolsada", ahora)
    elif motivo in _POR_CANCELACION and compra.estado == "completada":
        if compra.origen == "regularizacion":
            completados = [
                r for r in await pagos.reembolsos_de_compra(sesion, compra.id)
                if r.estado == "completado"
            ]  # fmt: skip
            listo = sum(r.monto_centimos for r in completados) >= compra.total_centimos
        else:
            filas = await entradas.de_compra(sesion, compra.id)
            listo = bool(filas) and all(
                e.estado == "anulada" and e.motivo_anulacion in _ANULADA_DEVUELTA for e in filas
            )
        if listo:
            paso = await repositorio.pasar(sesion, compra.id, "completada", "reembolsada", ahora)
    if paso:
        devuelto = sum(
            r.monto_centimos
            for r in await pagos.reembolsos_de_compra(sesion, compra.id)
            if r.estado == "completado"
        )
        await outbox.publicar(
            sesion,
            "compra.reembolsada",
            compra.id,
            {
                "compra_id": str(compra.id),
                "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
                "monto_centimos": devuelto,
            },
            ahora=ahora,
        )


# --- taquilla: buscar, reembolso en efectivo y regularizacion (E07 §6) ---------------------


async def buscar_por_codigo(
    sesion: AsyncSession, entorno: Entorno, usuario: Usuario, codigo: str
) -> dict[str, Any]:
    """``GET /taquilla/compras?codigo=`` (RF-TAQ-03): ``taquilla.vender`` de la sede de la funcion
    de la compra. Sin compra, primero el permiso (sin sede) y despues ``NO_ENCONTRADO``, para no
    revelar si existe en otra sede (como en la duda 93)."""
    compra = await repositorio.por_codigo(sesion, codigo.strip().upper())
    sede_id = (
        usuario.sede_id if compra is None else (await _funcion(sesion, compra.funcion_id)).sede_id
    )
    exigir_permiso(usuario, "taquilla.vender", sede_id)
    if compra is None:
        raise _no_existe()
    return await vista(sesion, entorno, compra, entorno.reloj.ahora())


def _actor(usuario: Usuario) -> Any:
    return auditoria.Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


async def pagar_reembolso_en_efectivo(
    sesion: AsyncSession, usuario: Usuario, reembolso_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """``POST /taquilla/reembolsos/{id}/pago-en-efectivo`` (RN-27, CB-30).

    ``pendiente_en_taquilla → completado`` una sola vez, con la salida de caja (movimiento
    ``reembolso``) en el turno abierto del cajero y la auditoria ``reembolso.pagado_en_taquilla``.
    E07 no pone "(sede)" a esta ruta; se exige la sede de la funcion de la compra, lo mas
    conservador (duda 136). Orden de bloqueo: ``compra`` → ``reembolso``.
    """
    r = await pagos.reembolso(sesion, reembolso_id)
    compra = (
        None
        if r is None or r.compra_id is None
        else await repositorio.obtener(sesion, r.compra_id, bloquear=True)
    )
    sede_id = (
        usuario.sede_id if compra is None else (await _funcion(sesion, compra.funcion_id)).sede_id
    )
    exigir_permiso(usuario, "taquilla.vender", sede_id)
    if r is None or compra is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese reembolso.")
    turno = await caja.exigir_turno(sesion, usuario)
    hecho = await pagos.pagar_en_taquilla(sesion, r.id, _actor(usuario), ahora)
    await caja.registrar_movimiento(
        sesion,
        turno.id,
        "reembolso",
        "efectivo",
        hecho.monto_centimos,
        ahora,
        compra_id=compra.id,
        reembolso_id=hecho.id,
    )
    return pagos.vista_reembolso(hecho)


@dataclass(frozen=True)
class Regularizacion:
    """``201 compra`` (hay diferencia que cobrar) o ``200 entrada`` (diferencia 0)."""

    estado: Literal[200, 201]
    cuerpo: dict[str, Any]


async def regularizar(
    sesion: AsyncSession, entorno: Entorno, usuario: Usuario, entrada_id: UUID, ahora: datetime
) -> Regularizacion:
    """``POST /taquilla/entradas/{id}/regularizacion`` (RN-17, E09 §17.3).

    La diferencia es ``precio_adulto`` congelado al apartar (``compra_item``) menos lo que costo la
    entrada; ambos son multiplos de 50. Se cobra como una compra de taquilla de origen
    ``regularizacion`` que se paga con ``POST /compras/{id}/pagos``; al completarse, la entrada pasa
    a ``adulto`` sin documento (cuerpo de T3).
    """
    entrada = await entradas.obtener(sesion, entrada_id)
    funcion = None if entrada is None else await _funcion(sesion, entrada.funcion_id)
    exigir_permiso(
        usuario, "taquilla.vender", usuario.sede_id if funcion is None else funcion.sede_id
    )
    if entrada is None or funcion is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa entrada.")
    turno = await caja.exigir_turno(sesion, usuario)
    if entrada.estado != "vigente" or entrada.es_cortesia or entrada.tipo_entrada == "adulto":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Esta entrada no se puede regularizar.")
    cierre = timedelta(minutes=await parametros.valor(sesion, "ingreso_cierra_min_despues"))
    if ahora > funcion.inicia_en + cierre:
        raise ErrorDeNegocio("VENTA_CERRADA", "Ya cerro el ingreso de esta funcion.")
    item = (
        None
        if entrada.compra_item_id is None
        else await repositorio.item(sesion, entrada.compra_item_id)
    )
    if item is None:
        # Sin precio adulto congelado no hay diferencia que calcular (no deberia pasar: las
        # cortesias ya se rechazaron arriba).
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Esta entrada no se puede regularizar.")
    adulto = int(item.precio_adulto_centimos)
    diferencia = adulto - entrada.precio_centimos
    if diferencia <= 0:
        # Diferencia 0 (un tipo con 0 % de descuento, duda 52 de la verificadora): se regulariza
        # sin compra. Una diferencia negativa no deberia existir (ningun descuento es negativo);
        # si apareciera, no se devuelve nada: lo conservador es tratarla como 0 (duda 137).
        await entradas.obtener(sesion, entrada.id, bloquear=True)
        if not await entradas.regularizar(sesion, entrada.id):
            raise ErrorDeNegocio("ESTADO_INVALIDO", "Esta entrada no se puede regularizar.")
        hallada = await entradas.una(sesion, entorno.cifrador_entradas, entrada.id, ahora)
        assert hallada is not None  # noqa: S101
        return Regularizacion(200, hallada[2])
    if await repositorio.regularizacion_abierta(sesion, entrada.id):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Ya hay una regularizacion en curso.")

    compra_id = uuid6.uuid7()
    duracion = await parametros.valor(sesion, "apartado_duracion_seg")
    datos = {
        "id": compra_id,
        "canal": "taquilla",
        "origen": "regularizacion",
        "cuenta_id": None,
        "turno_caja_id": turno.id,
        "funcion_id": entrada.funcion_id,
        "apartado_id": None,
        "entrada_regularizada_id": entrada.id,
        "total_centimos": diferencia,
        "comprobante_tipo": "boleta",
        "receptor_doc_tipo": None,
        "receptor_doc_cifrado": None,
        "receptor_nombre": None,
        "correo_entrega": None,
        "vence_en": ahora + timedelta(seconds=duracion),
        "creado_en": ahora,
    }
    for intento in range(INTENTOS_CODIGO):
        try:
            await repositorio.insertar(sesion, {**datos, "codigo": dominio.nuevo_codigo()})
            break
        except repositorio.CodigoRepetido:
            if intento == INTENTOS_CODIGO - 1:
                raise
    await repositorio.insertar_items(
        sesion,
        [
            {
                "id": uuid6.uuid7(),
                "compra_id": compra_id,
                "asiento_id": entrada.asiento_id,
                "tipo_entrada": "adulto",
                "precio_centimos": diferencia,
                "precio_adulto_centimos": adulto,
                "detalle_precio": dominio.detalle_json(
                    {
                        "regularizacion": {
                            "entrada_id": str(entrada.id),
                            "tipo_original": entrada.tipo_entrada,
                            "precio_pagado_centimos": entrada.precio_centimos,
                            "precio_adulto_centimos": adulto,
                        }
                    }
                ),
            }
        ],
    )
    compra = await repositorio.obtener(sesion, compra_id)
    return Regularizacion(201, await vista(sesion, entorno, compra, ahora))


async def correo_de_compra(sesion: AsyncSession, compra_id: UUID) -> str | None:
    """Para ``notificaciones``: el ``correo_entrega`` de una compra de taquilla (E08 §2 regla 1)."""
    return await repositorio.correo_entrega(sesion, compra_id)


# --- expirar las compras sin apartado que no se pagaron (E09 §4.3, ultimo parrafo) ---------


async def expirar_sin_apartado(entorno: Entorno, compra_id: UUID) -> bool:
    """Una regularizacion o una compra de reventa ``iniciada`` que vencio sin intento en proceso
    pasa a ``expirada`` (E05 §2.3). En una reventa no hay nada mas que soltar: la reserva de la
    oferta vence a la misma hora que la compra y la oferta vuelve a la lista sola (§11.2)."""
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if (
            compra is None
            or compra.origen not in ("regularizacion", "reventa")
            or compra.estado != "iniciada"
            or compra.vence_en > ahora
        ):
            return False
        if any(i.estado == "en_proceso" for i in await pagos.intentos_de_compra(sesion, compra.id)):
            return False
        if not await repositorio.pasar(
            sesion, compra.id, "iniciada", "expirada", ahora, motivo_fin=dominio.MOTIVO_VENCIDA
        ):
            return False
        await outbox.publicar(
            sesion,
            "compra.expirada",
            compra.id,
            {
                "compra_id": str(compra.id),
                "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
                "motivo": dominio.MOTIVO_VENCIDA,
            },
            ahora=ahora,
        )
    await publicar(
        entorno, Avisos(compra=[actualizada(compra_id, "expirada", None, dominio.MOTIVO_VENCIDA)])
    )
    return True
