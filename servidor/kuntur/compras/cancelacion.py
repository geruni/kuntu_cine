"""Cancelacion o reprogramacion de una funcion del lado de las compras (E09 §8, RN-29; T-041).

- **Suscriptor de ``funcion.cancelada``** (``al_cancelar_funcion``). El despachador corre los
  suscriptores en una sola transaccion; una funcion llena son cientos de compras, y la fila de
  riesgo de T-041 (G01) prohibe tratarlas todas en una. Por eso este suscriptor no usa la sesion
  del despachador para el trabajo: recorre las compras por lotes de 100 y abre **una transaccion
  por compra** (o por apartado). Cada paso es idempotente: la opcion es unica por compra y funcion,
  los reembolsos llevan clave y el aviso al comprador va en la misma transaccion que crea la opcion.
  Si el proceso muere a la mitad (CB-61), el evento se vuelve a entregar y se sigue donde quedo.
  Si alguna compra falla, se tratan las demas y al final se lanza: el evento se reintenta.
- **La funcion de una entrada es siempre ``entrada.funcion_id``**: tras un cambio, la compra sigue
  apuntando a la funcion original.
- **Orden de bloqueo:** ``compra`` → ``opcion_cancelacion`` → ``oferta_reventa`` (la retira
  ``reventa``) → ``apartado`` → ``asiento_funcion`` (por ``asiento_id``) → ``entrada`` →
  ``intento_pago``.
- Nunca se llama a la pasarela: los reembolsos quedan ``pendiente`` para ``procesar_reembolsos``.
"""

from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta
from functools import partial
from typing import Any, Final
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import dominio, repositorio
from kuntur.compras.flujo import (
    Avisos,
    Entorno,
    _medio_aprobado,
    _resumen_funciones,
    actualizada,
    publicar,
)
from kuntur.cuentas.fachada import Usuario
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.notificaciones import fachada as notificaciones
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import ZONA_LIMA, en_lima

LOTE = 100  # E09 §8: lotes de 100
MOTIVO_REEMBOLSO = "cancelacion_funcion"  # E02 §7
MOTIVO_ANULACION: Final = "funcion_cancelada"  # E05 §2.2
_registro = structlog.get_logger("kuntur.compras")

# --- complementos (E03 §7.3) ---------------------------------------------------------------
# ``reventa`` (N7) esta por encima de ``compras`` (N6): ``principal`` y el ``worker`` registran su
# ``retirar_de_funcion`` (duda 248), que se llama en la transaccion de cada compra.
RetiroReventa = Callable[[AsyncSession, UUID, datetime, Sequence[UUID]], Awaitable[list[UUID]]]
_retiro_reventa: list[RetiroReventa] = []
# El suscriptor recibe solo (sesion, evento); para abrir sus propias transacciones necesita el
# entorno del proceso (API o worker), que se configura al arrancar.
_entorno: list[Entorno] = []


def registrar_retiro_reventa(fn: RetiroReventa) -> None:
    _retiro_reventa[:] = [fn]


def configurar(entorno: Entorno) -> None:
    _entorno[:] = [entorno]


# --- respuesta de la cancelacion (E07 §12) ---------------------------------------------------


async def contar_afectadas(sesion: AsyncSession, funcion_id: UUID) -> int:
    """``compras_afectadas``: las compras ``completada`` con entradas ``vigente`` o ``en_reventa``
    en la funcion, las que recibiran opcion (duda 79 de la verificadora). No cuenta los apartados
    ni las compras sin terminar, ni las regularizaciones (no tienen entradas propias)."""
    total = 0
    despues: UUID | None = None
    while True:
        ids = await entradas.compras_con_vivas(sesion, funcion_id, despues, LOTE)
        if ids:
            total += await repositorio.contar_completadas(sesion, ids)
        if len(ids) < LOTE:
            return total
        despues = ids[-1]


# --- suscriptor de funcion.cancelada -----------------------------------------------------------


class CancelacionIncompleta(Exception):
    """Alguna compra no se pudo tratar: el evento se reintenta (las hechas no se repiten)."""


async def al_cancelar_funcion(sesion: AsyncSession, evento: outbox.Evento) -> None:
    if not _entorno:
        raise RuntimeError("compras.cancelacion sin configurar")
    entorno = _entorno[0]
    funcion_id = UUID(str(evento.datos["funcion_id"]))
    sugerida = evento.datos.get("funcion_sugerida_id")
    sugerida_id = None if sugerida is None else UUID(str(sugerida))
    # El plazo se mide desde la cancelacion (el evento), no desde la entrega: una segunda entrega
    # no lo corre (RN-29).
    horas = await parametros.valor(sesion, "cancelacion_plazo_eleccion_h")
    vence_en = evento.creado_en + timedelta(hours=horas)
    fallas = 0

    async def cada_una(paso: Callable[[], Awaitable[Any]], **contexto: str) -> None:
        nonlocal fallas
        try:
            await paso()
        except Exception:
            fallas += 1
            _registro.exception("cancelacion_paso_fallo", funcion_id=str(funcion_id), **contexto)

    # (a) apartados activos → liberados; compras iniciada sin intento en proceso → expirada.
    async with entorno.bd.transaccion() as s:
        apartados = await inventario.activos_de_funcion(s, funcion_id)
        sin_apartado = await repositorio.iniciadas_sin_apartado_de_funcion(s, funcion_id)
    for apartado_id in apartados:
        await cada_una(
            partial(_liberar_apartado, entorno, apartado_id), apartado_id=str(apartado_id)
        )
    for compra_id in sin_apartado:
        await cada_una(partial(_expirar_iniciada, entorno, compra_id), compra_id=str(compra_id))

    # (b) compras completada con entradas vivas en la funcion → anuladas + opcion + aviso.
    despues: UUID | None = None
    while True:
        async with entorno.bd.transaccion() as s:
            lote = await entradas.compras_con_vivas(s, funcion_id, despues, LOTE)
        for compra_id in lote:
            await cada_una(
                partial(_opcion_para, entorno, compra_id, funcion_id, sugerida_id, vence_en),
                compra_id=str(compra_id),
            )
        if len(lote) < LOTE:
            break
        despues = lote[-1]

    # (c) regularizaciones completada de entradas de la funcion → reembolso total automatico.
    async with entorno.bd.transaccion() as s:
        regularizaciones = await repositorio.regularizaciones_completadas(
            s, await entradas.ids_de_funcion(s, funcion_id)
        )
    for compra_id in regularizaciones:
        await cada_una(
            partial(_reembolsar_regularizacion, entorno, compra_id), compra_id=str(compra_id)
        )
    if fallas:
        raise CancelacionIncompleta(f"{fallas} paso(s) sin terminar")


async def _liberar_apartado(entorno: Entorno, apartado_id: UUID) -> None:
    """Como ``expirar_apartados`` pero sin mirar el vencimiento. Con un pago en vuelo la compra
    sigue ``iniciada``: si se aprueba, ``emitir`` vera la funcion cancelada y el apartado cerrado
    y pasara a ``reembolsando`` (CB-59)."""
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.de_apartado(sesion, apartado_id, bloquear=True)
        ap = await inventario.apartado_de(sesion, apartado_id, bloquear=True)
        if ap is None or ap.estado != "activo":
            return
        cambios = await inventario.liberar_apartado(sesion, ap.id, "cancelado", ahora)
        avisos.asientos_de(ap.funcion_id, cambios or [])
        if compra is not None and compra.estado == "iniciada":
            await _a_expirada(sesion, compra, ahora, avisos)
    await publicar(entorno, avisos)


async def _expirar_iniciada(entorno: Entorno, compra_id: UUID) -> None:
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if compra is None or compra.estado != "iniciada":
            return
        await _a_expirada(sesion, compra, ahora, avisos)
    await publicar(entorno, avisos)


async def _a_expirada(sesion: AsyncSession, compra: Any, ahora: datetime, avisos: Avisos) -> None:
    """``iniciada → expirada`` solo si no hay un intento ``en_proceso`` (nunca se da por perdido un
    pago sin respuesta)."""
    if any(i.estado == "en_proceso" for i in await pagos.intentos_de_compra(sesion, compra.id)):
        return
    motivo = dominio.MOTIVO_FUNCION_CANCELADA
    if not await repositorio.pasar(
        sesion, compra.id, "iniciada", "expirada", ahora, motivo_fin=motivo
    ):
        return
    await outbox.publicar(
        sesion,
        "compra.expirada",
        compra.id,
        {
            "compra_id": str(compra.id),
            "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
            "motivo": motivo,
        },
        ahora=ahora,
    )
    avisos.compra.append(actualizada(compra.id, "expirada", None, motivo))


async def _opcion_para(
    entorno: Entorno,
    compra_id: UUID,
    funcion_id: UUID,
    sugerida_id: UUID | None,
    vence_en: datetime,
) -> None:
    """Una transaccion: retira las ofertas de sus entradas (``en_reventa → vigente``), las anula
    (``vigente → anulada``, CB-06: todo en esta transaccion), suelta sus asientos (INV-02), crea la
    opcion y pide el aviso. Una compra que ya tiene opcion para esta funcion no se toca."""
    ahora = entorno.reloj.ahora()
    avisos = Avisos()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if compra is None or compra.estado != "completada" or compra.origen == "regularizacion":
            return
        if await repositorio.opcion_de(sesion, compra.id, funcion_id) is not None:
            return
        vivas = [
            e
            for e in await entradas.de_compra(sesion, compra.id)
            if e.funcion_id == funcion_id and e.estado in ("vigente", "en_reventa")
        ]
        if not vivas:
            return
        en_reventa = [e.id for e in vivas if e.estado == "en_reventa"]
        if en_reventa:
            if not _retiro_reventa:
                raise RuntimeError("sin retiro de reventa registrado")
            vueltas = await _retiro_reventa[0](sesion, funcion_id, ahora, en_reventa)
            if sorted(vueltas) != sorted(en_reventa):
                raise RuntimeError("una entrada en_reventa no tenia oferta publicada (INV-13)")
        ids = [e.id for e in vivas]
        await inventario.bloquear_vendidos(sesion, funcion_id, ids)
        anuladas = await entradas.anular(sesion, ids, MOTIVO_ANULACION, ahora)
        if len(anuladas) != len(ids):
            raise RuntimeError("una entrada cambio de estado con la compra bloqueada")
        cambios = await inventario.liberar_vendidos(sesion, funcion_id, anuladas, ahora)
        monto = sum(int(e.precio_centimos) for e in vivas)
        opcion_id = uuid6.uuid7()
        if not await repositorio.insertar_opcion(
            sesion,
            {
                "id": opcion_id,
                "compra_id": compra.id,
                "funcion_id": funcion_id,
                "funcion_sugerida_id": sugerida_id,
                "monto_centimos": monto,
                "entradas": [str(e) for e in sorted(anuladas)],
                "vence_en": vence_en,
            },
        ):
            raise RuntimeError("la opcion aparecio con la compra bloqueada")
        await notificaciones.avisar_funcion_cancelada(
            sesion,
            cuenta_id=compra.cuenta_id,
            compra_id=compra.id,
            opcion_id=opcion_id,
            monto_centimos=monto,
            vence_en=vence_en,
            sugerida=sugerida_id is not None,
            ahora=ahora,
        )
        avisos.asientos_de(funcion_id, cambios)
    await publicar(entorno, avisos)


async def _reembolsar_regularizacion(entorno: Entorno, compra_id: UUID) -> None:
    """E09 §8 (c): reembolso del total, sin opcion de cambio. La compra pasa a ``reembolsada``
    cuando el reembolso se completa (E09 §5.8)."""
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        compra = await repositorio.obtener(sesion, compra_id, bloquear=True)
        if compra is None or compra.estado != "completada" or compra.origen != "regularizacion":
            return
        aprobado = await _medio_aprobado(sesion, compra.id)
        # Sin entradas: la regularizada ya va en el reembolso de la opcion de su compra original.
        await pagos.solicitar_reembolso(
            sesion,
            aprobado.id,
            compra.total_centimos,
            MOTIVO_REEMBOLSO,
            [],
            f"funcion:{compra.id}",
            ahora,
        )


# --- el comprador: ver y elegir (E07 §6) -------------------------------------------------------


async def vistas(
    sesion: AsyncSession, filas: Sequence[Any], ahora: datetime
) -> list[dict[str, Any]]:
    """``opcion`` (E07 §6 no fija la forma, duda 79 de la verificadora): las columnas de E06 §7
    con los nombres de la API (``monto`` en soles), mas el ``funcion_resumen`` de la funcion
    cancelada y de la sugerida, para la web."""
    ids = {f.funcion_id for f in filas} | {
        f.funcion_sugerida_id for f in filas if f.funcion_sugerida_id is not None
    }
    resumenes: dict[UUID, Any] = {}
    if _resumen_funciones and ids:
        resumenes = await _resumen_funciones[0](sesion, sorted(ids), ahora)

    def texto(valor: Any) -> str | None:
        return None if valor is None else str(valor)

    return [
        {
            "id": str(f.id),
            "compra_id": str(f.compra_id),
            "codigo_compra": getattr(f, "compra_codigo", None),
            "funcion_id": str(f.funcion_id),
            "funcion": resumenes.get(f.funcion_id),
            "funcion_sugerida_id": texto(f.funcion_sugerida_id),
            "funcion_sugerida": resumenes.get(f.funcion_sugerida_id)
            if f.funcion_sugerida_id is not None
            else None,
            "estado": f.estado,
            "monto": a_texto(int(f.monto_centimos)),
            "entradas": [str(e) for e in f.entradas],
            "funcion_destino_id": texto(f.funcion_destino_id),
            "vence_en": en_lima(f.vence_en),
            "resuelta_en": None if f.resuelta_en is None else en_lima(f.resuelta_en),
        }
        for f in filas
    ]


async def de_cuenta(sesion: AsyncSession, usuario: Usuario, ahora: datetime) -> dict[str, Any]:
    """``GET /yo/opciones-cancelacion``: todas las de sus compras, tambien las ya resueltas."""
    filas = await repositorio.opciones_de_cuenta(sesion, usuario.cuenta_id)
    return {"items": await vistas(sesion, filas, ahora)}


def _no_existe() -> ErrorDeNegocio:
    return ErrorDeNegocio("NO_ENCONTRADO", "No existe esa opcion.")


def _validacion(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


async def elegir(
    sesion: AsyncSession,
    entorno: Entorno,
    usuario: Usuario,
    opcion_id: UUID,
    eleccion: str,
    funcion_destino_id: UUID | None,
    asiento_ids: Sequence[UUID] | None,
    ahora: datetime,
) -> tuple[dict[str, Any], Avisos]:
    """``POST /opciones-cancelacion/{id}/eleccion`` (RN-29), en la transaccion de la peticion.
    Una opcion ajena es ``NO_ENCONTRADO`` (E10 §3 regla 3). Dos elecciones a la vez, o una
    eleccion y ``resolver_opciones_cancelacion``, se ordenan con el bloqueo de la compra: la
    segunda ve la opcion resuelta (``ESTADO_INVALIDO``)."""
    sin_bloqueo = await repositorio.opcion(sesion, opcion_id)
    if sin_bloqueo is None:
        raise _no_existe()
    compra = await repositorio.obtener(sesion, sin_bloqueo.compra_id, bloquear=True)
    if compra is None or compra.cuenta_id is None or compra.cuenta_id != usuario.cuenta_id:
        raise _no_existe()
    opcion = await repositorio.opcion(sesion, opcion_id, bloquear=True)
    assert opcion is not None  # noqa: S101
    if opcion.estado != "pendiente":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Ya elegiste en esta opcion.")
    if ahora >= opcion.vence_en:
        raise ErrorDeNegocio("FUERA_DE_PLAZO", "Ya paso el plazo para elegir.")
    avisos = Avisos()
    if eleccion == "reembolso":
        await _reembolsar(sesion, compra, opcion, "reembolso_elegido", ahora, usuario.cuenta_id)
    else:
        assert funcion_destino_id is not None and asiento_ids is not None  # noqa: S101
        await _cambiar(
            sesion, entorno, compra, opcion, funcion_destino_id, asiento_ids, ahora, avisos
        )
    actual = await repositorio.opcion(sesion, opcion_id)
    (vista,) = await vistas(sesion, [actual], ahora)
    return vista, avisos


async def _reembolsar(
    sesion: AsyncSession,
    compra: Any,
    opcion: Any,
    destino: str,
    ahora: datetime,
    solicitado_por: UUID | None,
) -> bool:
    """El 100 % de lo anulado, al mismo medio, con la clave ``funcion:<opcion_id>`` (E09 §8): una
    eleccion y el reembolso automatico nunca crean dos."""
    if not await repositorio.pasar_opcion(sesion, opcion.id, destino, ahora):
        return False
    aprobado = await _medio_aprobado(sesion, compra.id)
    await pagos.solicitar_reembolso(
        sesion,
        aprobado.id,
        int(opcion.monto_centimos),
        MOTIVO_REEMBOLSO,
        list(opcion.entradas),
        f"funcion:{opcion.id}",
        ahora,
        solicitado_por=solicitado_por,
    )
    return True


async def _cambiar(
    sesion: AsyncSession,
    entorno: Entorno,
    compra: Any,
    opcion: Any,
    destino_id: UUID,
    asiento_ids: Sequence[UUID],
    ahora: datetime,
    avisos: Avisos,
) -> None:
    """S-21: entradas nuevas en la funcion destino, sin cobrar nada. Apartado ``interno`` (reglas
    de E09 §3, sin pase): asientos ``libre → apartado → vendido``. Las originales ya estan
    ``anulada`` desde la cancelacion, asi que ``entrada_viva_uq`` no choca. Si un asiento esta
    ocupado, ``ASIENTO_NO_DISPONIBLE`` revierte todo y la opcion sigue ``pendiente`` (CB-60)."""
    original = await catalogo.obtener_funcion(sesion, opcion.funcion_id)
    destino = await catalogo.obtener_funcion(sesion, destino_id)
    if (
        destino is None
        or original is None
        or destino.id == original.id
        or destino.pelicula_id != original.pelicula_id
    ):
        raise _validacion("funcion_destino_id", "Elige otra funcion de la misma pelicula.")
    if not catalogo.dominio.venta_web_abierta(destino.estado, destino.inicia_en, ahora):
        # E07 §6 no trae un codigo para esto; se usa el de "destino no valido" (duda 252).
        raise _validacion("funcion_destino_id", "La venta de esa funcion no esta abierta.")
    if len(asiento_ids) != len(opcion.entradas) or len(set(asiento_ids)) != len(asiento_ids):
        raise _validacion(
            "asiento_ids", f"Elige {len(opcion.entradas)} asiento(s), tantos como tenias."
        )
    viejas = {e.id: e for e in await entradas.de_compra(sesion, compra.id)}
    # Se emparejan en el orden de las butacas de antes y en el que el comprador eligio las nuevas.
    reemplazadas = sorted(
        (viejas[e] for e in opcion.entradas), key=lambda e: (e.asiento_etiqueta, e.id)
    )
    ambito = await fila.ambito_de(sesion, destino.preventa_id)
    resultado = await inventario.apartar(
        sesion, destino, list(asiento_ids), inventario.Titular(canal="interno"), ambito, ahora
    )
    ap = await inventario.apartado_de(sesion, UUID(resultado.apartado["id"]), bloquear=True)
    congelados = {a.asiento_id: a for a in await inventario.asientos_congelados(sesion, ap)}
    for vieja, asiento_id in zip(reemplazadas, asiento_ids, strict=True):
        if vieja.tipo_entrada not in congelados[asiento_id].tipos_permitidos:
            raise _validacion(
                "asiento_ids",
                f"El asiento {congelados[asiento_id].etiqueta} no admite esa entrada.",
            )
    nuevas = await entradas.emitir(
        sesion,
        entorno.cifrador_entradas,
        [
            entradas.EntradaPorEmitir(
                funcion_id=destino.id,
                asiento_id=asiento_id,
                asiento_etiqueta=congelados[asiento_id].etiqueta,
                tipo_entrada=vieja.tipo_entrada,
                precio_centimos=int(vieja.precio_centimos),
                compra_item_id=vieja.compra_item_id,
                entrada_origen_id=vieja.id,
            )
            for vieja, asiento_id in zip(reemplazadas, asiento_ids, strict=True)
        ],
        cuenta_id=compra.cuenta_id,
        compra_id=compra.id,
        ahora=ahora,
    )
    cambios = await inventario.marcar_vendidos(
        sesion, ap.id, dict(zip(asiento_ids, nuevas, strict=True)), ahora
    )
    if not await repositorio.pasar_opcion(
        sesion, opcion.id, "cambio_elegido", ahora, funcion_destino_id=destino.id
    ):
        raise RuntimeError("la opcion dejo de estar pendiente con la compra bloqueada")
    avisos.asientos_de(destino.id, cambios)


async def puede_cambiarse_a(
    sesion: AsyncSession, cuenta_id: UUID, pelicula_id: UUID, ahora: datetime
) -> bool:
    """Si la cuenta tiene una opcion ``pendiente`` en plazo de una funcion de esa pelicula: para
    elegir un cambio (E09 §8, "sin exigir pase") tiene que poder ver el mapa de la destino aunque
    no tenga pase de la fila (duda 251)."""
    canceladas = await repositorio.funciones_con_opcion_pendiente(sesion, cuenta_id, ahora)
    if not canceladas:
        return False
    basicas = await catalogo.funciones_basicas(sesion, canceladas)
    return any(f.pelicula_id == pelicula_id for f in basicas.values())


# --- trabajo resolver_opciones_cancelacion (E02 §9, cada 10 min) ----------------------------------


async def resolver_una(entorno: Entorno, opcion_id: UUID) -> bool:
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        sin_bloqueo = await repositorio.opcion(sesion, opcion_id)
        if sin_bloqueo is None:
            return False
        compra = await repositorio.obtener(sesion, sin_bloqueo.compra_id, bloquear=True)
        opcion = await repositorio.opcion(sesion, opcion_id, bloquear=True)
        if compra is None or opcion is None or opcion.estado != "pendiente":
            return False
        if opcion.vence_en > ahora:
            return False
        return await _reembolsar(sesion, compra, opcion, "reembolso_automatico", ahora, None)


async def resolver_opciones_cancelacion(entorno: Entorno) -> bool:
    """RN-29: a las 48 h sin eleccion, reembolso automatico. Una transaccion por opcion. Devuelve
    ``True`` si el lote vino lleno."""
    async with entorno.bd.transaccion() as sesion:
        ids = await repositorio.opciones_vencidas(sesion, entorno.reloj.ahora(), LOTE)
    for opcion_id in ids:
        try:
            await resolver_una(entorno, opcion_id)
        except Exception:
            _registro.exception("resolver_opcion_fallo", opcion_id=str(opcion_id))
    return len(ids) == LOTE


# --- correo funcion_cancelada (contexto de notificaciones) ------------------------------------


async def contexto_correo(
    sesion: AsyncSession, opcion_id: UUID
) -> tuple[dict[str, str], list[Any]] | None:
    """Lo que muestra la plantilla ``funcion_cancelada``: sin datos personales."""
    opcion = await repositorio.opcion(sesion, opcion_id)
    if opcion is None:
        return None
    compra = await repositorio.obtener(sesion, opcion.compra_id)
    funcion = await catalogo.obtener_funcion(sesion, opcion.funcion_id)
    if compra is None or funcion is None:
        return None
    sugerida = ""
    if opcion.funcion_sugerida_id is not None:
        nueva = await catalogo.obtener_funcion(sesion, opcion.funcion_sugerida_id)
        if nueva is not None:
            sugerida = (
                "La función se reprogramó para el "
                f"{nueva.inicia_en.astimezone(ZONA_LIMA).strftime('%d/%m/%Y %H:%M')} "
                f"(sala {nueva.sala_numero}); puedes cambiarte a ella."
            )
    return (
        {
            "codigo": compra.codigo,
            "pelicula": funcion.titulo,
            "funcion": funcion.inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M"),
            "sala": str(funcion.sala_numero),
            "limite": opcion.vence_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M"),
            "sugerida": sugerida,
        },
        [],
    )
