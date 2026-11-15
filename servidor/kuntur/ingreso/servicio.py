"""Ingreso en linea y aforo (E09 §10.1, §10.4; E07 §8).

- **La sede sale del recurso:** del dispositivo, de la funcion o de la sede pedida, leida de la
  base; nunca de un campo de la peticion (E10 §3 regla 2).
- **Orden de bloqueo:** ``entrada`` (``FOR UPDATE``) y despues ``aforo_funcion``.
- **Dos puertas con la misma entrada:** la segunda espera el bloqueo de la entrada y la encuentra
  ``usada``.
- **Mismo ``id`` de validacion dos veces:** se devuelve el resultado guardado. Si llegan a la vez,
  la que pierde el ``INSERT … ON CONFLICT DO NOTHING`` se revierte entera (no toca el aforo).
- **Eventos:** ``aforo.umbral_alcanzado`` por la bandeja de salida (no puede perderse); el aviso
  ``aforo.actualizado`` por ``vivo.publicar`` despues del ``COMMIT``.
- **Registros:** nunca el ``token_qr`` ni el cuerpo de la peticion.
"""

import asyncio
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas.fachada import Usuario, exigir_sede
from kuntur.entradas import fachada as entradas
from kuntur.ingreso import dominio, repositorio
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import bd as kc_bd
from kuntur.plataforma import outbox
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj, en_lima
from kuntur.precios import fachada as precios

_registro = structlog.get_logger("kuntur.ingreso")

PERMISO = "ingreso.validar"
MAX_FUNCIONES_MANIFIESTO = 10  # E07 §8
LATIDO_EN_LINEA = timedelta(seconds=60)  # E07 §8: en_linea = latido hace menos de 60 s
# Una funcion dura bastante menos que esto: acota la busqueda de las que ocupan la sala ahora.
_DURACION_MAXIMA = timedelta(hours=12)


@dataclass
class Entorno:
    bd: BaseDatos
    reloj: Reloj
    vivo: Any = None


# --- llaves publicas en memoria (duda 54: no se releen de la base en cada validacion) -----------


class CacheLlaves:
    """``kid`` → llave publica. Se recarga cada ``vigencia`` segundos y, ante un ``kid``
    desconocido o una firma que no verifica (una llave nueva o rotada), como mucho una vez cada
    ``reintento`` segundos: un QR falso no obliga a leer la base en cada peticion."""

    def __init__(self, vigencia: float = 300.0, reintento: float = 5.0) -> None:
        self._llaves: dict[str, bytes] = {}
        self._cargada = -1e18
        self._vigencia = vigencia
        self._reintento = reintento
        self._candado = asyncio.Lock()

    def olvidar(self) -> None:
        self._llaves, self._cargada = {}, -1e18

    def _edad(self) -> float:
        return time.monotonic() - self._cargada

    async def _recargar(self, bd: BaseDatos) -> None:
        async with bd.transaccion() as sesion:
            self._llaves = await entradas.llaves_para_verificar(sesion)
        self._cargada = time.monotonic()

    async def obtener(self, bd: BaseDatos, kid: str | None) -> dict[str, bytes]:
        def hace_falta() -> bool:
            edad = self._edad()
            return edad >= self._vigencia or (
                kid is not None and kid not in self._llaves and edad >= self._reintento
            )

        if hace_falta():
            async with self._candado:
                if hace_falta():
                    await self._recargar(bd)
        return self._llaves

    async def refrescar(self, bd: BaseDatos) -> dict[str, bytes] | None:
        """Tras una firma que no verifico: las llaves de la base si la copia tiene mas de
        ``reintento`` segundos; ``None`` si no se recargo."""
        if self._edad() < self._reintento:
            return None
        async with self._candado:
            if self._edad() < self._reintento:
                return None
            await self._recargar(bd)
        return self._llaves


llaves = CacheLlaves()


def _kid_de(token: str) -> str | None:
    partes = token.split(".")
    return partes[1] if len(partes) == 4 and partes[0] == entradas.dominio.PREFIJO else None


# --- parametros --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Parametros:
    abre_min: int
    cierra_min: int
    alerta_pct: int

    def ventana(self, inicia_en: datetime) -> dominio.Ventana:
        return dominio.ventana(inicia_en, self.abre_min, self.cierra_min)


async def _parametros(sesion: AsyncSession) -> Parametros:
    return Parametros(
        await parametros.valor(sesion, "ingreso_abre_min_antes"),
        await parametros.valor(sesion, "ingreso_cierra_min_despues"),
        await parametros.valor(sesion, "aforo_alerta_pct"),
    )


# --- dispositivos y funciones del dia (E07 §8) -------------------------------------------------


def _vista_dispositivo(d: Any) -> dict[str, Any]:
    return {"id": str(d.id), "sede_id": str(d.sede_id), "nombre": d.nombre}


async def registrar_dispositivo(
    sesion: AsyncSession, usuario: Usuario, dispositivo_id: UUID, nombre: str, ahora: datetime
) -> dict[str, Any]:
    """El dispositivo queda en la sede de quien lo registra. Repetirlo no duplica ni lo cambia; si
    ese ``id`` ya es de otra sede, ``SIN_PERMISO``."""
    if usuario.sede_id is None:
        raise ErrorDeNegocio("SIN_PERMISO")
    await repositorio.insertar_dispositivo(
        sesion, dispositivo_id, usuario.sede_id, nombre, usuario.cuenta_id, ahora
    )
    d = await repositorio.dispositivo(sesion, dispositivo_id)
    assert d is not None  # noqa: S101  (se acaba de insertar o ya existia)
    exigir_sede(usuario, PERMISO, d.sede_id)
    return _vista_dispositivo(d)


async def funciones_del_dia(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """Las funciones de la sede cuya ventana de ingreso toca las proximas 6 h."""
    exigir_sede(usuario, PERMISO, sede_id)
    p = await _parametros(sesion)
    hasta = ahora + dominio.HORIZONTE_FUNCIONES_DEL_DIA
    candidatas = await catalogo.funciones_de_sede_por_inicio(
        sesion,
        sede_id,
        ahora - timedelta(minutes=p.cierra_min),
        hasta + timedelta(minutes=p.abre_min, microseconds=1),
    )
    items = []
    for f in candidatas:
        v = p.ventana(f.inicia_en)
        if v.toca(ahora, hasta):
            items.append(
                {
                    "id": str(f.id),
                    "sala_numero": int(f.sala_numero),
                    "pelicula_titulo": f.pelicula_titulo,
                    "clasificacion": f.clasificacion,
                    "inicia_en": en_lima(f.inicia_en),
                    "ingreso_abre_en": en_lima(v.abre_en),
                    "ingreso_cierra_en": en_lima(v.cierra_en),
                }
            )
    return {"items": items}


async def _funciones_de_la_sede(
    sesion: AsyncSession, usuario: Usuario, permiso: str, funcion_ids: Sequence[UUID]
) -> dict[UUID, Any]:
    """Primero el permiso por sede de las que existen; despues ``NO_ENCONTRADO`` (duda 93)."""
    funciones = await catalogo.funciones_para_entradas(sesion, funcion_ids)
    for f in funciones.values():
        exigir_sede(usuario, permiso, f.sede_id)
    if len(funciones) != len(set(funcion_ids)):
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    return funciones


async def manifiesto(
    sesion: AsyncSession, usuario: Usuario, funcion_ids: Sequence[UUID], ahora: datetime
) -> dict[str, Any]:
    """E07 §8.1: todas las entradas de cada funcion, en cualquier estado, sin datos personales.
    ``requiere_documento`` es el de ahora: una regularizacion lo apaga sin publicar evento
    (duda 137), y el manifiesto se arma leyendo la base cada vez."""
    ids = list(dict.fromkeys(funcion_ids))
    if not ids or len(ids) > MAX_FUNCIONES_MANIFIESTO:
        raise ErrorDeNegocio(
            "VALIDACION",
            f"Pide entre 1 y {MAX_FUNCIONES_MANIFIESTO} funciones.",
            errores=[{"campo": "funcion_id", "mensaje": "entre 1 y 10"}],
        )
    funciones = await _funciones_de_la_sede(sesion, usuario, PERMISO, ids)
    p = await _parametros(sesion)
    por_funcion: dict[UUID, list[dict[str, Any]]] = {i: [] for i in ids}
    for e in await entradas.de_funciones(sesion, ids):
        por_funcion[e.funcion_id].append(
            {
                "id": str(e.id),
                "asiento_etiqueta": e.asiento_etiqueta,
                "estado": e.estado,
                "tipo_entrada": e.tipo_entrada,
                "requiere_documento": e.requiere_documento,
                "fuera": e.fuera,
            }
        )
    # El lector descarga el manifiesto cada 30 s: aqui si se leen de la base, siempre al dia.
    publicas = await entradas.llaves_para_verificar(sesion)
    return {
        "generado_en": en_lima(ahora),
        "parametros": {
            "ingreso_abre_min_antes": p.abre_min,
            "ingreso_cierra_min_despues": p.cierra_min,
        },
        "llaves": [
            {"kid": kid, "clave_publica": entradas.dominio.b64url(clave)}
            for kid, clave in sorted(publicas.items())
        ],
        "funciones": [
            {
                "id": str(f.id),
                "sede_codigo": f.sede_codigo,
                "sala_numero": int(f.sala_numero),
                "pelicula_titulo": f.pelicula_titulo,
                "clasificacion": f.clasificacion,
                "inicia_en": en_lima(f.inicia_en),
                "termina_en": en_lima(f.termina_en),
                "entradas": por_funcion[f.id],
            }
            for f in (funciones[i] for i in ids)
        ],
    }


# --- validacion en linea (E09 §10.1, E07 §8.2) ---------------------------------------------------


@dataclass(frozen=True)
class PedidoValidacion:
    id: UUID
    dispositivo_id: UUID
    tipo: dominio.TipoValidacion
    token_qr: str
    funciones_activas: tuple[UUID, ...]
    ocurrida_en: datetime
    hlc: str


class _YaRegistrada(Exception):
    """Otra peticion con el mismo ``id`` guardo su validacion primero: esta se revierte."""


_MOVIMIENTO_AFORO = {"usada": (1, 0, 0), "salida": (0, 1, 0), "reingreso": (0, 0, 1)}


async def _dispositivo_de(sesion: AsyncSession, usuario: Usuario, dispositivo_id: UUID) -> Any:
    d = await repositorio.dispositivo(sesion, dispositivo_id)
    if d is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "Ese lector no esta registrado.")
    exigir_sede(usuario, PERMISO, d.sede_id)
    return d


async def _bloque_entrada(
    sesion: AsyncSession, entrada: Any, funcion: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``entrada`` y ``verificar`` de la respuesta (E07 §8.2, RF-ING-05). ``requiere_documento`` es
    el actual de la base, no la bandera ``d`` del QR (una regularizacion la apaga, RN-17)."""
    tipo = (await precios.datos_tipos(sesion)).get(entrada.tipo_entrada)
    documento = bool(entrada.requiere_documento)
    bloque = {
        "id": str(entrada.id),
        "asiento_etiqueta": entrada.asiento_etiqueta,
        "sala_numero": int(funcion.sala_numero),
        "tipo_entrada": entrada.tipo_entrada,
        # E09 §10.1: OTRA_FUNCION "indica sala y hora correctas" (dudas 53 y 144).
        "inicia_en": en_lima(funcion.inicia_en),
    }
    verificar = {
        "documento": documento,
        "documento_texto": (tipo.documento_texto if tipo is not None else None)
        if documento
        else None,
        "edad_18": funcion.clasificacion == "M18",
    }
    return bloque, verificar


def _respuesta(
    validacion_id: UUID,
    motivo: str | None,
    bloque: dict[str, Any] | None = None,
    verificar: dict[str, Any] | None = None,
    aforo: Any = None,
) -> dict[str, Any]:
    return {
        "id": str(validacion_id),
        "resultado": "aceptada" if motivo is None else "rechazada",
        "motivo_rechazo": motivo,
        "entrada": bloque,
        "verificar": verificar,
        "aforo": None
        if aforo is None
        else {"dentro": int(aforo.dentro), "capacidad": int(aforo.capacidad)},
    }


async def _respuesta_guardada(
    sesion: AsyncSession, previa: Any, sede_puerta: UUID
) -> dict[str, Any]:
    """Lo mismo que se respondio la primera vez; ``aforo`` es el de ahora."""
    if previa.entrada_id is None:
        return _respuesta(previa.id, previa.motivo_rechazo)
    entrada = await entradas.obtener(sesion, previa.entrada_id)
    funcion = (await catalogo.funciones_para_entradas(sesion, [entrada.funcion_id]))[
        entrada.funcion_id
    ]
    bloque, verificar = await _bloque_entrada(sesion, entrada, funcion)
    aforo = None
    if funcion.sede_id == sede_puerta and previa.motivo_rechazo not in (
        "OTRA_SEDE",
        "OTRA_FUNCION",
    ):
        aforo = (await repositorio.aforos(sesion, [funcion.id])).get(funcion.id)
    return _respuesta(previa.id, previa.motivo_rechazo, bloque, verificar, aforo)


def _fila_validacion(
    pedido: PedidoValidacion,
    usuario: Usuario,
    ahora: datetime,
    motivo: str | None,
    entrada_id: UUID | None = None,
    funcion_id: UUID | None = None,
) -> dict[str, Any]:
    return {
        "id": pedido.id,
        "entrada_id": entrada_id,
        "funcion_id": funcion_id,
        "dispositivo_id": pedido.dispositivo_id,
        "personal_id": usuario.cuenta_id,
        "tipo": pedido.tipo,
        "modo": "en_linea",
        "resultado": "aceptada" if motivo is None else "rechazada",
        "motivo_rechazo": motivo,
        "ocurrida_en": pedido.ocurrida_en,
        "hlc": pedido.hlc,
        "recibida_en": ahora,
    }


async def validar(entorno: Entorno, usuario: Usuario, pedido: PedidoValidacion) -> dict[str, Any]:
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        puerta = await _dispositivo_de(sesion, usuario, pedido.dispositivo_id)
        previa = await repositorio.validacion(sesion, pedido.id)
        if previa is not None:
            return await _repetida(sesion, previa, puerta)
    try:
        return await _validar_en_transaccion(entorno, usuario, pedido, puerta, ahora)
    except _YaRegistrada:
        async with entorno.bd.transaccion() as sesion:
            previa = await repositorio.validacion(sesion, pedido.id)
            assert previa is not None  # noqa: S101  (por eso se revirtio)
            return await _repetida(sesion, previa, puerta)


async def _repetida(sesion: AsyncSession, previa: Any, puerta: Any) -> dict[str, Any]:
    """E07 §8.2: el mismo ``id`` devuelve el mismo resultado sin efecto adicional. Un ``id`` que ya
    uso otro lector no es una repeticion: es otra validacion con un ``id`` repetido."""
    if previa.dispositivo_id != puerta.id:
        raise ErrorDeNegocio("IDEMPOTENCIA_CONFLICTO", "Ese id de validacion ya se uso.")
    return await _respuesta_guardada(sesion, previa, puerta.sede_id)


async def _verificar(bd: BaseDatos, token: str) -> Any:
    """E09 §9.2 con las llaves en memoria; si la firma no verifica, una segunda vez con las de la
    base (una llave rotada o, en pruebas, recreada por el reinicio)."""
    try:
        return entradas.dominio.verificar(token, await llaves.obtener(bd, _kid_de(token)))
    except entradas.dominio.TokenInvalido as exc:
        if exc.motivo != "FIRMA_INVALIDA":
            raise
        nuevas = await llaves.refrescar(bd)
        if nuevas is None:
            raise
        return entradas.dominio.verificar(token, nuevas)


async def _validar_en_transaccion(
    entorno: Entorno, usuario: Usuario, pedido: PedidoValidacion, puerta: Any, ahora: datetime
) -> dict[str, Any]:
    try:
        carga = await _verificar(entorno.bd, pedido.token_qr)
    except entradas.dominio.TokenInvalido as exc:
        # Los rechazos tambien se registran, sin entrada si el QR no se pudo leer (E09 §10.1).
        async with entorno.bd.transaccion() as sesion:
            fila = _fila_validacion(pedido, usuario, ahora, exc.motivo)
            if not await repositorio.insertar_validacion(sesion, fila):
                raise _YaRegistrada from None
        return _respuesta(pedido.id, exc.motivo)

    async with entorno.bd.transaccion() as sesion:
        entrada = await entradas.obtener(sesion, carga.e, bloquear=True)
        if entrada is None:
            # Firma valida de una entrada que la base no tiene: que lo vea el supervisor.
            fila = _fila_validacion(pedido, usuario, ahora, "ENTRADA_DESCONOCIDA")
            if not await repositorio.insertar_validacion(sesion, fila):
                raise _YaRegistrada
            return _respuesta(pedido.id, "ENTRADA_DESCONOCIDA")
        funcion = (await catalogo.funciones_para_entradas(sesion, [entrada.funcion_id]))[
            entrada.funcion_id
        ]
        p = await _parametros(sesion)
        motivo, movimiento = dominio.decidir(
            dominio.Caso(
                tipo=pedido.tipo,
                ahora=ahora,
                sede_puerta=puerta.sede_id,
                funciones_activas=frozenset(pedido.funciones_activas),
                funcion_id=funcion.id,
                sede_funcion=funcion.sede_id,
                ventana_ingreso=p.ventana(funcion.inicia_en),
                termina_en=funcion.termina_en,
                estado=entrada.estado,
                fuera=bool(entrada.fuera),
            )
        )
        aforo = None
        if movimiento is not None:
            if movimiento == "usada":
                cambio = await entradas.marcar_usada(sesion, entrada.id, ahora)
            else:
                cambio = await entradas.cambiar_fuera(
                    sesion, entrada.id, fuera=movimiento == "salida"
                )
            # La entrada esta bloqueada desde la lectura: no puede haber cambiado. Por si acaso,
            # nunca se mueve el aforo sin mover la entrada.
            if not cambio:
                raise RuntimeError("la entrada cambio pese al bloqueo")
            aforo = await repositorio.mover_aforo(
                sesion, funcion.id, *_MOVIMIENTO_AFORO[movimiento]
            )
            if aforo is None:
                raise RuntimeError("funcion sin aforo_funcion")
            if await repositorio.marcar_alerta(sesion, funcion.id, p.alerta_pct, ahora):
                await outbox.publicar(
                    sesion,
                    "aforo.umbral_alcanzado",
                    str(funcion.id),
                    {
                        "funcion_id": str(funcion.id),
                        "sede_id": str(funcion.sede_id),
                        "dentro": int(aforo.dentro),
                        "capacidad": int(aforo.capacidad),
                        # Para la alerta en vivo (E08 §3.2): notificaciones no lee catalogo
                        # (duda 145).
                        "sala_numero": int(funcion.sala_numero),
                    },
                    ahora=ahora,
                )
        elif motivo not in ("OTRA_SEDE", "OTRA_FUNCION"):
            aforo = (await repositorio.aforos(sesion, [funcion.id])).get(funcion.id)
        fila = _fila_validacion(pedido, usuario, ahora, motivo, entrada.id, funcion.id)
        if not await repositorio.insertar_validacion(sesion, fila):
            raise _YaRegistrada
        bloque, verificar = await _bloque_entrada(sesion, entrada, funcion)
        if movimiento is not None and entorno.vivo is not None:
            _avisar_aforo(sesion, entorno.vivo, aforo)
    return _respuesta(pedido.id, motivo, bloque, verificar, aforo)


def _avisar_aforo(sesion: AsyncSession, vivo: Any, aforo: Any) -> None:
    datos = {
        "funcion_id": str(aforo.funcion_id),
        "dentro": int(aforo.dentro),
        "capacidad": int(aforo.capacidad),
        "porcentaje": dominio.porcentaje(int(aforo.dentro), int(aforo.capacidad)),
    }
    canal = f"aforo:{aforo.sede_id}"

    async def avisar() -> None:
        await vivo.publicar(canal, "aforo.actualizado", datos)

    kc_bd.al_confirmar(sesion, avisar)


# --- supervisor (E07 §8, E09 §10.4) -------------------------------------------------------------


async def _sede_visible(
    sesion: AsyncSession, usuario: Usuario, permiso: str, sede_id: UUID
) -> None:
    """La sede pedida es el recurso: con alcance ``sede`` debe ser la del usuario; con alcance de
    todas, debe existir (despues del permiso, duda 93)."""
    exigir_sede(usuario, permiso, sede_id)
    if not await catalogo.sedes_existentes(sesion, [sede_id]):
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa sede.")


def _conteo_completo(dispositivos: Sequence[Any], activas: set[UUID], ahora: datetime) -> bool:
    """E09 §10.4: falso si algun lector con funciones activas lleva mas de 60 s sin latido o
    reporto pendientes. Los latidos llegan con T-033; hasta entonces ningun lector tiene
    ``funciones_activas`` y el conteo esta completo."""
    for d in dispositivos:
        if not activas.intersection(d.funciones_activas or ()):
            continue
        sin_latido = d.ultimo_latido_en is None or ahora - d.ultimo_latido_en >= LATIDO_EN_LINEA
        if sin_latido or d.pendientes_reportados > 0:
            return False
    return True


async def _funciones_con_aforo(
    sesion: AsyncSession, sede_id: UUID, ahora: datetime, p: Parametros
) -> list[Any]:
    """Ventana de ingreso abierta o en curso, hasta ``ocupa_sala_hasta`` (E09 §10.4)."""
    candidatas = await catalogo.funciones_de_sede_por_inicio(
        sesion,
        sede_id,
        ahora - _DURACION_MAXIMA,
        ahora + timedelta(minutes=p.abre_min, microseconds=1),
    )
    return [f for f in candidatas if p.ventana(f.inicia_en).abre_en <= ahora < f.ocupa_sala_hasta]


async def aforo_de_sede(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID, ahora: datetime
) -> dict[str, Any]:
    await _sede_visible(sesion, usuario, "aforo.ver", sede_id)
    p = await _parametros(sesion)
    funciones = await _funciones_con_aforo(sesion, sede_id, ahora, p)
    aforos = await repositorio.aforos(sesion, [f.id for f in funciones])
    items = []
    for f in funciones:
        a = aforos.get(f.id)
        if a is None:
            continue
        dentro, capacidad = int(a.dentro), int(a.capacidad)
        items.append(
            {
                "funcion_id": str(f.id),
                "sala_numero": int(f.sala_numero),
                "pelicula_titulo": f.pelicula_titulo,
                "inicia_en": en_lima(f.inicia_en),
                "dentro": dentro,
                "capacidad": capacidad,
                "porcentaje": dominio.porcentaje(dentro, capacidad),
                "en_alerta": dominio.en_alerta(dentro, capacidad, p.alerta_pct),
            }
        )
    dispositivos = await repositorio.dispositivos_de_sede(sesion, sede_id)
    return {
        "items": items,
        "conteo_completo": _conteo_completo(dispositivos, {f.id for f in funciones}, ahora),
    }


async def lectores_de_sede(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID, ahora: datetime
) -> dict[str, Any]:
    await _sede_visible(sesion, usuario, "lectores.ver", sede_id)
    p = await _parametros(sesion)
    funciones = await _funciones_con_aforo(sesion, sede_id, ahora, p)
    dispositivos = await repositorio.dispositivos_de_sede(sesion, sede_id)
    return {
        "items": [
            {
                "dispositivo_id": str(d.id),
                "nombre": d.nombre,
                "en_linea": d.ultimo_latido_en is not None
                and ahora - d.ultimo_latido_en < LATIDO_EN_LINEA,
                "ultimo_latido_en": None
                if d.ultimo_latido_en is None
                else en_lima(d.ultimo_latido_en),
                "ultima_sincronizacion_en": None
                if d.ultima_sincronizacion_en is None
                else en_lima(d.ultima_sincronizacion_en),
                "pendientes_reportados": int(d.pendientes_reportados),
            }
            for d in dispositivos
        ],
        "conteo_completo": _conteo_completo(dispositivos, {f.id for f in funciones}, ahora),
    }
