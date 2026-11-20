"""Entradas: llaves de firma, emision, anulacion y vistas (E09 §9, E06 §8, E07 §7).

- La llave privada Ed25519 vive solo cifrada en ``llave_firma`` (AES-256-GCM con
  ``KC_CLAVE_DATOS``, E10 §6) y nunca sale del servidor (CS-15). Si no hay llave ``activa``, la
  primera operacion que la necesita la crea; dos a la vez no crean dos (``llave_firma_activa_uq``).
- ``token_qr`` no se guarda: Ed25519 es determinista y se vuelve a firmar al mostrar la entrada.
- Las transiciones son las de E05 §2.2, escritas como ``UPDATE … WHERE estado = <origen>``.
"""

import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

import uuid6
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.entradas import dominio, repositorio
from kuntur.inventario import fachada as inventario
from kuntur.plataforma import outbox
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima
from kuntur.precios import fachada as precios

AAD_PRIVADA = "llave_firma.clave_privada_cifrada"  # E10 §6: "<tabla>.<columna>"
EstadoEntrada = Literal["vigente", "en_reventa", "usada", "anulada", "vencida"]
MotivoAnulacion = Literal["reembolso", "funcion_cancelada", "revendida"]

# E05 §2.2: desde donde se anula segun el motivo.
_ORIGEN_ANULACION: dict[str, tuple[str, ...]] = {
    "reembolso": ("vigente",),
    "funcion_cancelada": ("vigente",),
    "revendida": ("en_reventa",),
}

# --- complementos de modulos de nivel superior (E03 §7.3) ---------------------------------
# La vista de E07 §7 lleva ``funcion_resumen`` (de cartelera, N7) y ``codigo_compra`` (de compras,
# N6). entradas (N5) no puede importarlos: ``principal`` registra quien los da.

ResumenFunciones = Callable[[AsyncSession, Sequence[UUID], datetime], Awaitable[dict[UUID, Any]]]
CodigosCompra = Callable[[AsyncSession, Sequence[UUID]], Awaitable[dict[UUID, str]]]
# ``oferta_reventa_id`` de E07 §7: la oferta ``publicada`` de cada entrada (reventa, N7).
OfertasDeEntradas = Callable[[AsyncSession, Sequence[UUID]], Awaitable[dict[UUID, UUID]]]
_resumen_funciones: list[ResumenFunciones] = []
_codigos_compra: list[CodigosCompra] = []
_ofertas_de_entradas: list[OfertasDeEntradas] = []


def registrar_resumen_funciones(fuente: ResumenFunciones) -> None:
    _resumen_funciones[:] = [fuente]


def registrar_codigos_compra(fuente: CodigosCompra) -> None:
    _codigos_compra[:] = [fuente]


def registrar_ofertas_de_entradas(fuente: OfertasDeEntradas) -> None:
    _ofertas_de_entradas[:] = [fuente]


# --- llaves -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Firmador:
    """Firma con la llave activa. Se crea por peticion: la llave privada no queda en memoria."""

    kid: str
    _privada: Ed25519PrivateKey

    def firmar(self, carga: dominio.CargaQR) -> str:
        return dominio.firmar(carga, self.kid, self._privada.sign)


def _privada(cifrador: Cifrador, cifrada: bytes) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(cifrador.descifrar_bytes(cifrada, AAD_PRIVADA))


def _siguiente_kid(existentes: Sequence[str]) -> str:
    numeros = [int(m.group(1)) for k in existentes if (m := re.fullmatch(r"k(\d+)", k))]
    return f"k{max(numeros, default=0) + 1}"


async def asegurar_llave_activa(sesion: AsyncSession, cifrador: Cifrador, ahora: datetime) -> str:
    """El ``kid`` de la llave activa; la crea si no hay ninguna."""
    fila = await repositorio.llave_activa(sesion)
    if fila is not None:
        return str(fila.kid)
    privada = Ed25519PrivateKey.generate()
    crudo_privado = privada.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    publica = privada.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    await repositorio.insertar_llave_si_no_hay_activa(
        sesion,
        _siguiente_kid(await repositorio.kids(sesion)),
        publica,
        cifrador.cifrar(crudo_privado, AAD_PRIVADA),
        ahora,
    )
    # Si otra transaccion la creo a la vez, esta consulta (READ COMMITTED) ya la ve.
    fila = await repositorio.llave_activa(sesion)
    if fila is None:
        raise RuntimeError("no se pudo crear la llave de firma activa")
    return str(fila.kid)


async def firmador_activo(sesion: AsyncSession, cifrador: Cifrador, ahora: datetime) -> Firmador:
    kid = await asegurar_llave_activa(sesion, cifrador, ahora)
    fila = await repositorio.llave(sesion, kid)
    assert fila is not None and fila.clave_privada_cifrada is not None  # noqa: S101
    return Firmador(kid, _privada(cifrador, fila.clave_privada_cifrada))


async def _firmador_de(sesion: AsyncSession, cifrador: Cifrador, kid: str) -> Firmador | None:
    """La llave con la que se emitio la entrada. ``None`` si ya se retiro (sin privada)."""
    fila = await repositorio.llave(sesion, kid)
    if fila is None or fila.clave_privada_cifrada is None or fila.estado == "retirada":
        return None
    return Firmador(kid, _privada(cifrador, fila.clave_privada_cifrada))


async def llaves_publicas(
    sesion: AsyncSession, cifrador: Cifrador, ahora: datetime
) -> dict[str, Any]:
    """``GET /entradas/llaves-publicas`` (E07 §7): las ``activa`` y ``solo_verificacion``."""
    await asegurar_llave_activa(sesion, cifrador, ahora)
    return {
        "llaves": [
            {
                "kid": f.kid,
                "algoritmo": f.algoritmo,
                "clave_publica": dominio.b64url(f.clave_publica),
            }
            for f in await repositorio.llaves_publicas(sesion)
        ]
    }


async def llaves_para_verificar(sesion: AsyncSession) -> dict[str, bytes]:
    """``kid`` → llave publica cruda, para ``dominio.verificar`` (ingreso, T-032)."""
    return {f.kid: bytes(f.clave_publica) for f in await repositorio.llaves_publicas(sesion)}


# --- emision y anulacion ----------------------------------------------------------------


@dataclass(frozen=True)
class EntradaPorEmitir:
    funcion_id: UUID
    asiento_id: UUID
    asiento_etiqueta: str
    tipo_entrada: str
    precio_centimos: int
    compra_item_id: UUID | None = None
    # La entrada que esta reemplaza (cambio de funcion, E09 §8); si es nulo vale el de ``emitir``.
    entrada_origen_id: UUID | None = None


async def emitir(
    sesion: AsyncSession,
    cifrador: Cifrador,
    items: Sequence[EntradaPorEmitir],
    *,
    cuenta_id: UUID | None,
    ahora: datetime,
    compra_id: UUID | None = None,
    cortesia_id: UUID | None = None,
    entrada_origen_id: UUID | None = None,
) -> list[UUID]:
    """Crea las entradas ``vigente`` en la transaccion de quien llama y publica
    ``entrada.emitida`` por cada una (outbox). Devuelve los ``id`` en el orden de ``items``.

    Un asiento que ya tiene una entrada viva viola ``entrada_viva_uq`` (INV-01) y la transaccion
    entera se revierte: nunca se vende un asiento dos veces.
    """
    if not items:
        return []
    tipos = await precios.datos_tipos(sesion)
    es_cortesia = cortesia_id is not None
    kid = await asegurar_llave_activa(sesion, cifrador, ahora)
    filas: list[dict[str, Any]] = []
    for item in items:
        tipo = tipos.get(item.tipo_entrada)
        if tipo is None:
            raise ErrorDeNegocio("VALIDACION", f"No existe el tipo de entrada {item.tipo_entrada}.")
        if es_cortesia != (item.precio_centimos == 0) or item.precio_centimos < 0:
            raise ErrorDeNegocio("VALIDACION", "Precio de entrada invalido.")
        filas.append(
            {
                "id": uuid6.uuid7(),
                "compra_id": compra_id,
                "compra_item_id": item.compra_item_id,
                "cortesia_id": cortesia_id,
                "funcion_id": item.funcion_id,
                "asiento_id": item.asiento_id,
                "asiento_etiqueta": item.asiento_etiqueta,
                "cuenta_id": cuenta_id,
                "tipo_entrada": item.tipo_entrada,
                "es_cortesia": es_cortesia,
                "precio_centimos": item.precio_centimos,
                # Una cortesia no es tarifa reducida: no hay documento que verificar (RN-17).
                "requiere_documento": bool(tipo.requiere_documento) and not es_cortesia,
                "entrada_origen_id": item.entrada_origen_id or entrada_origen_id,
                "kid": kid,
                "emitida_en": ahora,
            }
        )
    await repositorio.insertar(sesion, filas)
    ids: list[UUID] = [f["id"] for f in filas]
    for fila in filas:
        await outbox.publicar(
            sesion,
            "entrada.emitida",
            str(fila["id"]),
            {
                "entrada_id": str(fila["id"]),
                "funcion_id": str(fila["funcion_id"]),
                "cuenta_id": None if cuenta_id is None else str(cuenta_id),
            },
            ahora=ahora,
        )
    return ids


async def anular(
    sesion: AsyncSession, entrada_ids: Sequence[UUID], motivo: MotivoAnulacion, ahora: datetime
) -> list[UUID]:
    """``vigente → anulada`` (``reembolso``, ``funcion_cancelada``) o ``en_reventa → anulada``
    (``revendida``), E05 §2.2. Idempotente: devuelve solo las que cambio ahora; las demas (ya
    anuladas, usadas, vencidas…) no se tocan. Publica ``entrada.anulada`` por cada una."""
    origenes = _ORIGEN_ANULACION.get(motivo)
    if origenes is None:
        raise ValueError(f"motivo de anulacion desconocido: {motivo}")
    cambiadas = await repositorio.anular(sesion, sorted(set(entrada_ids)), origenes, motivo, ahora)
    for fila in cambiadas:
        await outbox.publicar(
            sesion,
            "entrada.anulada",
            fila.id,
            {"entrada_id": str(fila.id), "funcion_id": str(fila.funcion_id), "motivo": motivo},
            ahora=ahora,
        )
    return [f.id for f in cambiadas]


# --- vistas (E07 §7) --------------------------------------------------------------------


def carga_de(entrada: Any, funcion: Any, tipo: Any) -> dominio.CargaQR:
    return dominio.CargaQR(
        e=entrada.id,
        f=entrada.funcion_id,
        s=funcion.sede_codigo,
        l=int(funcion.sala_numero),
        a=entrada.asiento_etiqueta,
        t=dominio.ABREVIATURA_CORTESIA if entrada.es_cortesia else tipo.abreviatura,
        d=dominio.banderas(
            requiere_documento=entrada.requiere_documento, clasificacion=funcion.clasificacion
        ),
        i=dominio.segundos_unix(funcion.inicia_en),
        m=dominio.segundos_unix(entrada.emitida_en),
    )


async def _vistas(
    sesion: AsyncSession, cifrador: Cifrador, entradas: Sequence[Any], ahora: datetime
) -> list[dict[str, Any]]:
    if not entradas:
        return []
    funcion_ids = sorted({e.funcion_id for e in entradas})
    funciones = await catalogo.funciones_para_entradas(sesion, funcion_ids)
    tipos = await precios.datos_tipos(sesion)
    resumenes = (
        await _resumen_funciones[0](sesion, funcion_ids, ahora) if _resumen_funciones else {}
    )
    compra_ids = sorted({e.compra_id for e in entradas if e.compra_id is not None})
    codigos = await _codigos_compra[0](sesion, compra_ids) if _codigos_compra and compra_ids else {}
    en_reventa = [e.id for e in entradas if e.estado == "en_reventa"]
    ofertas = (
        await _ofertas_de_entradas[0](sesion, en_reventa)
        if _ofertas_de_entradas and en_reventa
        else {}
    )
    firmadores: dict[str, Firmador | None] = {}
    vistas = []
    for e in entradas:
        funcion, tipo = funciones[e.funcion_id], tipos[e.tipo_entrada]
        token = None
        # RN-33: una entrada en reventa (o en cualquier estado que no sea vigente) no muestra QR.
        if e.estado == "vigente":
            if e.kid not in firmadores:
                firmadores[e.kid] = await _firmador_de(sesion, cifrador, e.kid)
            firmador = firmadores[e.kid]
            token = None if firmador is None else firmador.firmar(carga_de(e, funcion, tipo))
        vistas.append(
            {
                "id": str(e.id),
                "estado": e.estado,
                "compra_id": None if e.compra_id is None else str(e.compra_id),
                "codigo_compra": codigos.get(e.compra_id) if e.compra_id else None,
                "funcion": resumenes.get(e.funcion_id) or {"id": str(e.funcion_id)},
                "asiento_etiqueta": e.asiento_etiqueta,
                "tipo_entrada": e.tipo_entrada,
                "es_cortesia": e.es_cortesia,
                "precio": a_texto(e.precio_centimos),
                "requiere_documento": e.requiere_documento,
                "documento_texto": tipo.documento_texto if e.requiere_documento else None,
                "token_qr": token,
                "revendible": revendible(e, funcion, tipo, ahora),
                "oferta_reventa_id": None if e.id not in ofertas else str(ofertas[e.id]),
                "emitida_en": en_lima(e.emitida_en),
            }
        )
    return vistas


def revendible(entrada: Any, funcion: Any, tipo: Any, ahora: datetime) -> bool:
    """RN-31 (E05 §2.2, E09 §11.1) en lo que depende de la entrada: ``vigente``, tipo revendible
    (``adulto``), no cortesia y venta web abierta. El tope de ofertas por persona y funcion lo
    revisa ``POST /reventas``."""
    return (
        entrada.estado == "vigente"
        and tipo_revendible(entrada.tipo_entrada, tipo)
        and not entrada.es_cortesia
        and catalogo.dominio.venta_web_abierta(funcion.estado, funcion.inicia_en, ahora)
    )


def tipo_revendible(codigo: str, tipo: Any) -> bool:
    """E09 §11.1: "su tipo es revendible (``adulto``)". Se piden las dos cosas: aunque alguien
    marcara ``revendible`` en otro tipo, la entrada nueva del comprador siempre es ``adulto``
    (§11.2) y una tarifa reducida no puede volverse adulta en la reventa (RN-31)."""
    return codigo == "adulto" and bool(tipo is not None and tipo.revendible)


async def marcar_en_reventa(sesion: AsyncSession, entrada_id: UUID) -> bool:
    """``vigente → en_reventa`` (E05 §2.2). Falso si ya no estaba ``vigente``."""
    return await repositorio.pasar(sesion, entrada_id, "vigente", "en_reventa")


async def retirar_de_reventa(sesion: AsyncSession, entrada_id: UUID) -> bool:
    """``en_reventa → vigente`` (oferta ``retirada`` o ``expirada``)."""
    return await repositorio.pasar(sesion, entrada_id, "en_reventa", "vigente")


async def datos_tipo(sesion: AsyncSession, codigo: str) -> Any:
    """La fila de ``tipo_entrada`` (o ``None``), para RN-31 en ``reventa``."""
    return (await precios.datos_tipos(sesion)).get(codigo)


def _orden_por_omision(vistas_y_filas: list[tuple[Any, Any]], ahora: datetime) -> list[Any]:
    """E07 §7: primero las de funciones no terminadas (la mas proxima primero); despues las de
    funciones terminadas (la mas reciente primero)."""
    pendientes = [(f, e) for f, e in vistas_y_filas if f.termina_en > ahora]
    terminadas = [(f, e) for f, e in vistas_y_filas if f.termina_en <= ahora]
    pendientes.sort(key=lambda p: (p[0].inicia_en, p[1].asiento_etiqueta, p[1].id))
    terminadas.sort(key=lambda p: (-p[0].inicia_en.timestamp(), p[1].asiento_etiqueta, p[1].id))
    return [e for _, e in pendientes + terminadas]


async def de_cuenta(
    sesion: AsyncSession,
    cifrador: Cifrador,
    cuenta_id: UUID,
    estado: EstadoEntrada | None,
    ahora: datetime,
) -> dict[str, Any]:
    """``GET /yo/entradas`` (RF-CLI-11): solo las de la cuenta."""
    filas = await repositorio.de_cuenta(sesion, cuenta_id, estado)
    funciones = await catalogo.funciones_para_entradas(
        sesion, sorted({e.funcion_id for e in filas})
    )
    ordenadas = _orden_por_omision([(funciones[e.funcion_id], e) for e in filas], ahora)
    return {"items": await _vistas(sesion, cifrador, ordenadas, ahora)}


async def de_compra(sesion: AsyncSession, compra_id: UUID) -> list[Any]:
    """Las filas de las entradas de una compra (estado, funcion, asiento, precio), sin bloqueo:
    ``anular`` bloquea y vuelve a mirar el estado."""
    return await repositorio.de_compra(sesion, compra_id)


async def vistas_de_compra(
    sesion: AsyncSession, cifrador: Cifrador, compra_id: UUID, ahora: datetime
) -> list[dict[str, Any]]:
    """Las entradas de una compra (para la vista de la compra y el correo, T-023 y T-027)."""
    return await _vistas(sesion, cifrador, await repositorio.de_compra(sesion, compra_id), ahora)


async def vistas_de_cortesias(
    sesion: AsyncSession, cifrador: Cifrador, cortesia_ids: Sequence[UUID], ahora: datetime
) -> dict[UUID, list[dict[str, Any]]]:
    """Las entradas de cada cortesia, con su ``token_qr`` si siguen ``vigente`` (E07 §14: para
    imprimirlas si no se envio correo)."""
    por_cortesia: dict[UUID, list[dict[str, Any]]] = {c: [] for c in cortesia_ids}
    if not cortesia_ids:
        return por_cortesia
    filas = await repositorio.de_cortesias(sesion, list(cortesia_ids))
    for fila, vista in zip(filas, await _vistas(sesion, cifrador, filas, ahora), strict=True):
        por_cortesia[fila.cortesia_id].append(vista)
    return por_cortesia


async def obtener(sesion: AsyncSession, entrada_id: UUID, *, bloquear: bool = False) -> Any:
    """La fila de la entrada (o ``None``). Con ``bloquear``, ``FOR UPDATE``: la entrada va al final
    del orden de bloqueo (``compra`` → … → ``entrada``)."""
    return await repositorio.obtener(sesion, entrada_id, bloquear=bloquear)


async def regularizar(sesion: AsyncSession, entrada_id: UUID) -> bool:
    """RN-17 (E09 §17.3): ``tipo_entrada = 'adulto'`` y ``requiere_documento = false``; el precio
    no cambia (cuenta para RN-27 y RN-32). Solo una entrada ``vigente``, no cortesia y no adulto.
    El QR cambia solo en la bandera ``d & 1``: se vuelve a firmar al mostrarse (duda 87)."""
    return await repositorio.regularizar(sesion, entrada_id)


async def una(
    sesion: AsyncSession, cifrador: Cifrador, entrada_id: UUID, ahora: datetime
) -> tuple[Any, Any, dict[str, Any]] | None:
    """``(entrada, funcion, vista)`` o ``None``. La autorizacion la decide el router."""
    filas = await repositorio.por_ids(sesion, [entrada_id])
    if not filas:
        return None
    (entrada,) = filas
    funcion = (await catalogo.funciones_para_entradas(sesion, [entrada.funcion_id]))[
        entrada.funcion_id
    ]
    (vista,) = await _vistas(sesion, cifrador, filas, ahora)
    return entrada, funcion, vista


# --- ingreso (E09 §10.1): la puerta cambia la entrada solo por aqui -------------------------


async def marcar_usada(sesion: AsyncSession, entrada_id: UUID, ahora: datetime) -> bool:
    """``vigente → usada`` (E05 §2.2). Falso si ya no estaba ``vigente``: dos puertas a la vez con
    la misma entrada, solo una la acepta."""
    return await repositorio.marcar_usada(sesion, entrada_id, ahora)


async def cambiar_fuera(sesion: AsyncSession, entrada_id: UUID, *, fuera: bool) -> bool:
    """Salida temporal (``fuera = true``) o reingreso (``false``) de una entrada ``usada``
    (RN-37): el estado no cambia. Falso si ya estaba asi."""
    return await repositorio.cambiar_fuera(sesion, entrada_id, fuera)


async def de_funciones(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> list[Any]:
    """Todas las entradas de esas funciones, en cualquier estado (manifiesto, E07 §8.1): ``id,
    funcion_id, asiento_etiqueta, estado, tipo_entrada, requiere_documento, fuera``. Sin la cuenta
    ni ningun dato personal."""
    return await repositorio.de_funciones(sesion, funcion_ids)


async def vivas_de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, funcion_ids: Sequence[UUID]
) -> int:
    """Entradas vivas (las de ``entrada_viva_uq``) de la cuenta en esas funciones: E09 §3
    regla 2, limite por cuenta en preventa."""
    if not funcion_ids:
        return 0
    return await repositorio.vivas_de_cuenta(sesion, cuenta_id, list(funcion_ids))


# --- derechos del titular (E10 §7.2, T-048) -------------------------------------------------


def parte_datos(cifrador: Cifrador) -> Callable[[AsyncSession, UUID, datetime], Awaitable[Any]]:
    """Las entradas de la cuenta para ``GET /yo/datos`` (la vista de ``GET /yo/entradas``), sin
    ``token_qr``: el archivo puede terminar en cualquier lado y el QR es la entrada (duda 330)."""

    async def entradas_del_titular(
        sesion: AsyncSession, cuenta_id: UUID, ahora: datetime
    ) -> list[dict[str, Any]]:
        vistas = (await de_cuenta(sesion, cifrador, cuenta_id, None, ahora))["items"]
        return [{k: v for k, v in e.items() if k != "token_qr"} for e in vistas]

    return entradas_del_titular


async def impide_borrar(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> bool:
    """S-37: entradas ``vigente`` o ``en_reventa`` de una funcion que todavia no termina (una
    funcion en curso cuenta como futura: la entrada aun sirve para entrar; duda 328)."""
    funcion_ids = await repositorio.funciones_con_vivas_de_cuenta(sesion, cuenta_id)
    if not funcion_ids:
        return False
    funciones = await catalogo.funciones_para_entradas(sesion, funcion_ids)
    return any(f.termina_en > ahora for f in funciones.values())


# --- cancelacion de una funcion (E09 §8, T-041) -------------------------------------------


async def compras_con_vivas(
    sesion: AsyncSession, funcion_id: UUID, despues_de: UUID | None, limite: int
) -> list[UUID]:
    """Las compras con entradas ``vigente`` o ``en_reventa`` **en esa funcion** (por
    ``entrada.funcion_id``: tras un cambio de funcion una compra tiene entradas en otra), en orden
    de ``compra_id`` y desde ``despues_de``, para recorrerlas por lotes."""
    return await repositorio.compras_con_vivas(sesion, funcion_id, despues_de, limite)


async def ids_de_funcion(sesion: AsyncSession, funcion_id: UUID) -> list[UUID]:
    """Todas las entradas de la funcion, en cualquier estado (para hallar sus regularizaciones)."""
    return await repositorio.ids_de_funcion(sesion, funcion_id)


async def al_cancelar_funcion(sesion: AsyncSession, evento: outbox.Evento) -> None:
    """Suscriptor de ``funcion.cancelada`` (E08 §1.2, E09 §8): las cortesias de la funcion pasan a
    ``anulada`` (``funcion_cancelada``) y sus asientos a ``libre`` (INV-02). Son pocas (las limita
    ``cortesia_cupo_pct``): basta la transaccion del despachador. Idempotente: ``anular`` solo
    cambia las que siguen ``vigente``. Orden de bloqueo: ``asiento_funcion`` → ``entrada``."""
    funcion_id = UUID(str(evento.datos["funcion_id"]))
    ids = await repositorio.cortesias_vigentes(sesion, funcion_id)
    if not ids:
        return
    await inventario.bloquear_vendidos(sesion, funcion_id, ids)
    anuladas = await anular(sesion, ids, "funcion_cancelada", evento.creado_en)
    if anuladas:
        await inventario.liberar_vendidos(sesion, funcion_id, anuladas, evento.creado_en)
