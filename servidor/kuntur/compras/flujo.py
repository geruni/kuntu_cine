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

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import dominio, repositorio
from kuntur.comprobantes import fachada as comprobantes
from kuntur.cuentas.fachada import Usuario, exigir_permiso
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.dinero import a_texto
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


def _linea(tipo_entrada: str, titulo: str, inicia_en: datetime, etiqueta: str | None) -> str:
    momento = inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m %H:%M")
    tipo = tipo_entrada.replace("_", " ")
    titulo = titulo if len(titulo) <= 150 else titulo[:149] + "…"
    return f"Entrada {tipo} - {titulo} - {momento} - {etiqueta or '?'}"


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
        # Taquilla: la venta en caja llega con su tarea (no hay turnos de caja aun; duda 73).
        funcion = None if ap is None else await _funcion(sesion, ap.funcion_id)
        exigir_permiso(usuario, "taquilla.vender", None if funcion is None else funcion.sede_id)
        raise ErrorDeNegocio("TURNO_CAJA_REQUERIDO")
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
        "canal": "web",
        "cuenta_id": usuario.cuenta_id,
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
        "correo_entrega": None,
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
) -> Respuesta:
    if medio == "efectivo":
        # Efectivo solo en taquilla (E07 §6.3), que llega con su tarea.
        if usuario.es_cliente:
            raise ErrorDeNegocio(
                "VALIDACION",
                "El efectivo se paga en taquilla.",
                errores=[{"campo": "medio", "mensaje": "Solo en taquilla"}],
            )
        raise ErrorDeNegocio("TURNO_CAJA_REQUERIDO")
    if not token:
        raise ErrorDeNegocio(
            "VALIDACION", "Falta el token.", errores=[{"campo": "token", "mensaje": "Requerido"}]
        )
    servicio = entorno.pagos

    # --- T1: registrar la intencion -------------------------------------------------------
    ahora = entorno.reloj.ahora()
    reanudar_emision = False
    async with entorno.bd.transaccion() as sesion:
        compra = _propia(await repositorio.obtener(sesion, compra_id, bloquear=True), usuario)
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
            # PAGOS_BLOQUEADOS llega con antifraude (T-043).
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
    return await _responder(entorno, compra.id, intento_id, desconocido=desconocido)


# --- T2 (E09 §5.2) -------------------------------------------------------------------------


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
    # antifraude.registrar_fallo('pago', cuenta) llega con T-043.
    ap = (
        None
        if compra.apartado_id is None
        else await inventario.apartado_de(sesion, compra.apartado_id, bloquear=True)
    )
    destino = dominio.destino_tras_resultado(
        estado_resultado="rechazado",
        reintentable=resultado.reintentable,
        rechazos_tras_este=rechazos,
        max_intentos=await parametros.valor(sesion, "pago_max_intentos"),
        apartado_activo=ap is not None and ap.estado == "activo",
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
    """Idempotente: solo actua sobre una compra ``cobrada``."""
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if compra is None or compra.estado != "cobrada":
            return
        if compra.origen != "venta":
            # Reventa (§11.3) y regularizacion (§17.3) llegan con sus tareas.
            raise NotImplementedError(f"emision de origen {compra.origen}")
        await _emitir_venta(sesion, entorno, compra, ahora, avisos)
        await entorno.fallas.punto("durante_emision")  # dentro de T3: provoca ROLLBACK
    await entorno.fallas.punto("despues_de_emitir")
    await publicar(entorno, avisos)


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
        motivo = dominio.MOTIVO_FALLA_POST_COBRO
        if not await repositorio.pasar(
            sesion, compra.id, "cobrada", "reembolsando", ahora, motivo_fin=motivo
        ):
            raise RuntimeError("la compra dejo de estar cobrada con el bloqueo tomado")
        # En la misma transaccion: si se revierte, no queda ni la compra en reembolsando ni el
        # reembolso (E09 §5.3).
        aprobado = next(
            i for i in await pagos.intentos_de_compra(sesion, compra.id) if i.estado == "aprobado"
        )
        await pagos.solicitar_reembolso(
            sesion,
            aprobado.id,
            compra.total_centimos,
            motivo,
            [],
            f"falla:{compra.id}",
            ahora,
        )
        if ap.estado == "activo":
            liberados = await inventario.liberar_apartado(sesion, ap.id, "fallido", ahora)
            avisos.asientos_de(ap.funcion_id, liberados or [])
        await outbox.publicar(
            sesion,
            "compra.reembolsando",
            compra.id,
            {"compra_id": str(compra.id), "cuenta_id": cuenta, "motivo": motivo},
            ahora=ahora,
        )
        avisos.compra.append(actualizada(compra.id, "reembolsando", "aprobado", motivo))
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
