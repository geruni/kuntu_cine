"""Eventos en vivo por SSE (E08 §3, E03 §7.6).

Publicacion: ``await vivo.publicar(canal, tipo, datos)`` **despues** del ``COMMIT`` (usar
``bd.al_confirmar``). Va por Redis Pub/Sub (``kc:vivo:<canal>``) para que llegue a las conexiones
de cualquier replica. Es de mejor esfuerzo: si Redis falla se registra y se sigue; el cliente se
corrige con la siguiente instantanea.

Reparto: cada proceso ``api`` tiene un ``Repartidor`` con una suscripcion a ``kc:vivo:*`` y
entrega a sus conexiones locales:

- ``asientos.cambiados`` se agrupa por canal durante 500 ms; si un asiento cambia dos veces en la
  ventana se queda el cambio de mayor ``version``.
- Cada conexion tiene una cola de 256 mensajes. Si se llena se vacia y se envia ``resincronizar``
  con ``mensajes_perdidos`` por cada canal (contrapresion). Lo mismo si se corta la suscripcion a
  Redis: lo publicado mientras tanto se perdio.
- Latido (``: latido``) cada 15 s sin mensajes; ``fin`` con ``duracion_maxima`` a los 20 min; los
  permisos se vuelven a verificar cada 60 s (``fin`` con ``pase_vencido`` o ``sesion_cerrada``).
  Estos tiempos usan el reloj real (E03 §7.4).

Acceso: ``plataforma`` no conoce sesiones ni pases. ``principal`` registra con ``configurar_acceso``
como identificar la sesion y un autorizador por tipo de canal (inversion de dependencias, E03
§7.3). Sin registro, ``GET /eventos`` responde ``NO_AUTENTICADO`` y un tipo de canal sin
autorizador, ``SIN_PERMISO``: se niega por omision.
"""

import asyncio
import contextlib
import json
import re
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from kuntur.plataforma import metricas
from kuntur.plataforma.errores import ErrorDeNegocio, ServicioNoDisponible

PREFIJO_REDIS = "kc:vivo:"  # E02 §13

# E02 §8
TIPOS_VIVO: frozenset[str] = frozenset(
    {
        "asientos.cambiados",
        "funcion.agotada",
        "funcion.cancelada",
        "compra.actualizada",
        "notificacion.nueva",
        "aforo.actualizado",
        "aforo.alerta",
        "resincronizar",
        "fin",
    }
)
TIPOS_DE_CANAL = ("funcion", "compra", "cuenta", "aforo")
_CANAL = re.compile(
    r"^(funcion|compra|cuenta|aforo):[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)

MAX_CANALES = 4
MAX_CONEXIONES_POR_SESION = 3
TAMANO_COLA = 256
AGRUPACION_SEG = 0.5
LATIDO_SEG = 15.0
DURACION_MAXIMA_SEG = 20 * 60.0
REVERIFICACION_SEG = 60.0

_registro = structlog.get_logger("kuntur.vivo")

Mensaje = tuple[str, dict[str, Any]]  # (event, data)


@dataclass(frozen=True)
class IdentidadVivo:
    """Lo minimo que ``vivo`` necesita de una sesion. ``datos`` lo usan los autorizadores."""

    sesion_id: str
    datos: Any = None


Identificador = Callable[[Request], Awaitable[IdentidadVivo]]
# Recibe la identidad y el id del canal; lanza ErrorDeNegocio si no puede suscribirse.
Autorizador = Callable[[IdentidadVivo, str], Awaitable[None]]


async def _sin_sesion(_: Request) -> IdentidadVivo:
    raise ErrorDeNegocio("NO_AUTENTICADO")


def validar_canal(canal: str) -> tuple[str, str]:
    if not _CANAL.match(canal):
        raise ErrorDeNegocio(
            "VALIDACION",
            "Canal invalido.",
            errores=[{"campo": "canal", "mensaje": "Debe ser <tipo>:<uuid>"}],
        )
    tipo, _, ident = canal.partition(":")
    return tipo, ident


def formatear(id_mensaje: int, evento: str, datos: Mapping[str, Any]) -> bytes:
    """Un mensaje SSE (E08 §3.2). ``data`` en una sola linea."""
    cuerpo = json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {id_mensaje}\nevent: {evento}\ndata: {cuerpo}\n\n".encode()


LATIDO = b": latido\n\n"


@dataclass(eq=False)
class Conexion:
    canales: tuple[str, ...]
    sesion_id: str
    tamano_cola: int = TAMANO_COLA
    cola: asyncio.Queue[Mensaje | None] = field(init=False)
    descartes: int = 0

    def __post_init__(self) -> None:
        # Una posicion extra por canal y una para el aviso de cierre: asi el resincronizar y el
        # cierre siempre caben tras vaciar.
        self.cola = asyncio.Queue(maxsize=self.tamano_cola + len(self.canales) + 1)

    def _vaciar(self) -> None:
        while not self.cola.empty():
            self.cola.get_nowait()

    def entregar(self, mensaje: Mensaje) -> None:
        if self.cola.qsize() < self.tamano_cola:
            self.cola.put_nowait(mensaje)
            return
        self.perdio_mensajes()

    def perdio_mensajes(self) -> None:
        self.descartes += 1
        metricas.m().vivo_resincronizaciones.add(1, {"tipo": "mensajes_perdidos"})
        self._vaciar()
        for canal in self.canales:
            self.cola.put_nowait(("resincronizar", {"canal": canal, "motivo": "mensajes_perdidos"}))

    def cerrar(self) -> None:
        """Cierre sin ``fin`` (la replica se apaga): el cliente reconecta a otra (RNF-FIA-07)."""
        self._vaciar()
        self.cola.put_nowait(None)


class Repartidor:
    """Suscripcion a Redis y reparto a las conexiones locales del proceso."""

    def __init__(self, redis: Any, *, agrupacion_seg: float = AGRUPACION_SEG) -> None:
        self._redis = redis
        self._agrupacion = agrupacion_seg
        self._por_canal: dict[str, set[Conexion]] = {}
        self._por_sesion: dict[str, int] = {}
        self._pendientes: dict[str, dict[str, dict[str, Any]]] = {}
        self._tarea: asyncio.Task[None] | None = None
        self._listo = asyncio.Event()

    # --- conexiones ------------------------------------------------------------------------
    def registrar(self, conexion: Conexion) -> None:
        if self._por_sesion.get(conexion.sesion_id, 0) >= MAX_CONEXIONES_POR_SESION:
            raise ErrorDeNegocio(
                "LIMITE_DE_PETICIONES",
                "Demasiadas conexiones abiertas.",
                cabeceras={"Retry-After": "5"},
            )
        self._por_sesion[conexion.sesion_id] = self._por_sesion.get(conexion.sesion_id, 0) + 1
        for canal in conexion.canales:
            self._por_canal.setdefault(canal, set()).add(conexion)

    def quitar(self, conexion: Conexion) -> None:
        restantes = self._por_sesion.get(conexion.sesion_id, 1) - 1
        if restantes > 0:
            self._por_sesion[conexion.sesion_id] = restantes
        else:
            self._por_sesion.pop(conexion.sesion_id, None)
        for canal in conexion.canales:
            conjunto = self._por_canal.get(canal)
            if conjunto is not None:
                conjunto.discard(conexion)
                if not conjunto:
                    del self._por_canal[canal]

    @property
    def conexiones(self) -> int:
        return sum(self._por_sesion.values())

    # --- reparto ---------------------------------------------------------------------------
    def recibir(self, canal: str, tipo: str, datos: Mapping[str, Any]) -> None:
        if canal not in self._por_canal:
            return  # nadie lo escucha en este proceso
        if tipo == "asientos.cambiados":
            self._agrupar(canal, datos)
            return
        self._difundir(canal, (tipo, {**datos, "canal": canal}))

    def _difundir(self, canal: str, mensaje: Mensaje) -> None:
        destino = tuple(self._por_canal.get(canal, ()))
        if destino:
            # Una sola suma por mensaje (no una por conexion): con miles de conexiones importa.
            metricas.m().vivo_mensajes.add(len(destino), {"tipo": mensaje[0]})
        for conexion in destino:
            conexion.entregar(mensaje)

    def _agrupar(self, canal: str, datos: Mapping[str, Any]) -> None:
        nueva = canal not in self._pendientes
        pendientes = self._pendientes.setdefault(canal, {})
        for cambio in datos.get("cambios", ()):
            actual = pendientes.get(cambio["asiento_id"])
            if actual is None or int(cambio["version"]) > int(actual["version"]):
                pendientes[cambio["asiento_id"]] = dict(cambio)
        if nueva:
            asyncio.get_running_loop().call_later(self._agrupacion, self._vaciar_grupo, canal)

    def _vaciar_grupo(self, canal: str) -> None:
        cambios = self._pendientes.pop(canal, {})
        if cambios:
            mensaje = ("asientos.cambiados", {"canal": canal, "cambios": list(cambios.values())})
            self._difundir(canal, mensaje)

    def _todas_perdieron(self) -> None:
        vistas: set[int] = set()
        for conjunto in self._por_canal.values():
            for conexion in conjunto:
                if id(conexion) not in vistas:
                    vistas.add(id(conexion))
                    conexion.perdio_mensajes()

    # --- suscripcion a Redis ---------------------------------------------------------------
    async def iniciar(self) -> None:
        if self._tarea is None:
            self._tarea = asyncio.create_task(self._escuchar(), name="vivo_repartidor")

    async def esperar_listo(self, tiempo: float = 5.0) -> None:
        await asyncio.wait_for(self._listo.wait(), tiempo)

    async def detener(self) -> None:
        for conjunto in list(self._por_canal.values()):
            for conexion in list(conjunto):
                conexion.cerrar()
        if self._tarea is not None:
            self._tarea.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._tarea
            self._tarea = None

    async def _escuchar(self) -> None:
        espera = 0.5
        primera = True
        while True:
            try:
                async with self._redis.pubsub() as suscripcion:
                    await suscripcion.psubscribe(PREFIJO_REDIS + "*")
                    if not primera:
                        # Lo publicado mientras no estabamos suscritos se perdio.
                        self._todas_perdieron()
                    primera = False
                    espera = 0.5
                    self._listo.set()
                    async for mensaje in suscripcion.listen():
                        if mensaje.get("type") != "pmessage":
                            continue
                        self._procesar(mensaje)
            except asyncio.CancelledError:
                raise
            except Exception:
                self._listo.clear()
                _registro.warning("vivo_suscripcion_caida")
                await asyncio.sleep(espera)
                espera = min(espera * 2, 15.0)

    def _procesar(self, mensaje: Mapping[str, Any]) -> None:
        try:
            clave = mensaje["channel"]
            clave = clave.decode() if isinstance(clave, bytes) else str(clave)
            cuerpo = json.loads(mensaje["data"])
            self.recibir(clave.removeprefix(PREFIJO_REDIS), cuerpo["tipo"], cuerpo["datos"])
        except Exception:
            _registro.exception("vivo_mensaje_invalido")


class Vivo:
    """Lo que el resto del sistema usa: publicar, y la configuracion de acceso de ``/eventos``."""

    def __init__(self, redis: Any, repartidor: Repartidor | None = None) -> None:
        self._redis = redis
        self.repartidor = repartidor or Repartidor(redis)
        self.identificar: Identificador = _sin_sesion
        self.autorizadores: dict[str, Autorizador] = {}

    def configurar_acceso(
        self, identificar: Identificador, autorizadores: Mapping[str, Autorizador]
    ) -> None:
        desconocidos = set(autorizadores) - set(TIPOS_DE_CANAL)
        if desconocidos:
            raise ValueError(f"tipos de canal fuera de E02 §8: {sorted(desconocidos)}")
        self.identificar = identificar
        self.autorizadores = dict(autorizadores)

    async def publicar(self, canal: str, tipo: str, datos: Mapping[str, Any]) -> None:
        """Llamar **despues** del ``COMMIT``. Nunca lanza por una falla de Redis."""
        validar_canal(canal)
        if tipo not in TIPOS_VIVO or tipo in ("resincronizar", "fin"):
            raise ValueError(f"tipo de evento en vivo invalido: {tipo}")
        cuerpo = json.dumps({"tipo": tipo, "datos": dict(datos)}, default=str)
        try:
            await self._redis.publish(PREFIJO_REDIS + canal, cuerpo)
        except Exception:
            _registro.warning("vivo_publicacion_perdida", tipo=tipo)

    async def autorizar(self, identidad: IdentidadVivo, canales: tuple[str, ...]) -> None:
        for canal in canales:
            tipo, ident = validar_canal(canal)
            autorizador = self.autorizadores.get(tipo)
            if autorizador is None:
                raise ErrorDeNegocio("SIN_PERMISO")
            await autorizador(identidad, ident)


async def flujo(
    vivo: Vivo,
    conexion: Conexion,
    request: Request,
    *,
    latido_seg: float = LATIDO_SEG,
    duracion_maxima_seg: float = DURACION_MAXIMA_SEG,
    reverificacion_seg: float = REVERIFICACION_SEG,
) -> AsyncGenerator[bytes]:
    consecutivo = 0

    def siguiente(evento: str, datos: Mapping[str, Any]) -> bytes:
        nonlocal consecutivo
        consecutivo += 1
        return formatear(consecutivo, evento, datos)

    inicio = time.monotonic()
    proxima_verificacion = inicio + reverificacion_seg
    try:
        for canal in conexion.canales:
            metricas.m().vivo_resincronizaciones.add(1, {"tipo": "conexion"})
            yield siguiente("resincronizar", {"canal": canal, "motivo": "conexion"})
        while True:
            ahora = time.monotonic()
            if ahora - inicio >= duracion_maxima_seg:
                for canal in conexion.canales:
                    yield siguiente("fin", {"canal": canal, "motivo": "duracion_maxima"})
                return
            if ahora >= proxima_verificacion:
                proxima_verificacion = ahora + reverificacion_seg
                motivo = await _motivo_de_cierre(vivo, request, conexion)
                if motivo is not None:
                    for canal in conexion.canales:
                        yield siguiente("fin", {"canal": canal, "motivo": motivo})
                    return
            fin_duracion = inicio + duracion_maxima_seg
            espera = min(latido_seg, fin_duracion - ahora, proxima_verificacion - ahora)
            try:
                mensaje = await asyncio.wait_for(conexion.cola.get(), max(espera, 0.0))
            except TimeoutError:
                if time.monotonic() - ahora >= latido_seg - 0.001:
                    yield LATIDO
                continue
            if mensaje is None:
                return
            yield siguiente(*mensaje)
    finally:
        vivo.repartidor.quitar(conexion)


async def _motivo_de_cierre(vivo: Vivo, request: Request, conexion: Conexion) -> str | None:
    try:
        identidad = await vivo.identificar(request)
    except ErrorDeNegocio:
        return "sesion_cerrada"
    try:
        await vivo.autorizar(identidad, conexion.canales)
    except ErrorDeNegocio:
        return "pase_vencido"
    except ServicioNoDisponible:
        # Sin Redis no se sabe si el pase sigue: la conexion ya abierta sigue y se vuelve a
        # verificar en la proxima vuelta. Una conexion nueva si responde 503 (E09 §6.6).
        return None
    return None


router = APIRouter(tags=["eventos"])


@router.get(
    "/eventos",
    summary="Flujo SSE de eventos en vivo (con sesion; E08 §3)",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
    # La sesion la valida ``identificar`` (lo registra principal con cuentas), no una dependencia.
    openapi_extra={"x-kc-acceso": "sesion"},
)
async def eventos(
    request: Request,
    canal: Annotated[list[str], Query(min_length=1, max_length=MAX_CANALES)],
) -> StreamingResponse:
    vivo: Vivo = request.app.state.vivo
    canales = tuple(dict.fromkeys(canal))  # sin repetidos, en el orden pedido
    for c in canales:
        validar_canal(c)
    identidad = await vivo.identificar(request)
    await vivo.autorizar(identidad, canales)
    conexion = Conexion(canales=canales, sesion_id=identidad.sesion_id)
    vivo.repartidor.registrar(conexion)
    return StreamingResponse(
        flujo(vivo, conexion, request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
