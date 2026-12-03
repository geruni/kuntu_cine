"""Llamadas a la pasarela con tiempos, reintentos y cortacircuitos (E09 §5.4, RF-SIS-03).

Vale para cualquier adaptador de ``PasarelaPagos``:

- **Presupuesto:** 10 s para toda la operacion, reintentos incluidos. Cada llamada ademas tiene
  los tiempos del adaptador (conexion 3 s, respuesta 10 s).
- **Reintentos:** solo ante ``ErrorDeProveedor(reintentable=True)`` (conexion, tiempo agotado,
  ``5xx``) o si se agota el tiempo. Hasta 2, con espera de 0,5 s y 1,5 s (± 20 %), y **siempre con
  la misma clave de idempotencia**: una clave nueva cobraria dos veces (G01 §4).
- **Cortacircuitos ``pasarela``:** cuenta una falla por *operacion* que termino sin respuesta tras
  sus reintentos, no una por intento HTTP: asi "5 pagos fallidos" abren el circuito
  (CA-RF-SIS-03-1).
  Cualquier respuesta de la pasarela, tambien un rechazo de negocio (``fondos_insuficientes``) o un
  ``pendiente``, es un exito para el cortacircuitos (G01 §4).

``cobrar`` devuelve ``None`` si el resultado es desconocido: quien llama deja el intento
``en_proceso`` y lo resuelve el aviso o la conciliacion. **Nunca** se convierte en rechazo
(E09 §5.1).
"""

import asyncio
import hashlib
import hmac
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TypeVar
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.pagos import repositorio
from kuntur.pagos.puertos import PasarelaPagos, ResultadoCargo, ResultadoReembolso
from kuntur.plataforma import metricas, telemetria
from kuntur.plataforma.cortacircuitos import Cortacircuitos
from kuntur.plataforma.errores import ErrorDeNegocio, ErrorDeProveedor

T = TypeVar("T")

PRESUPUESTO_S = 10.0  # E09 §5.4
ESPERAS_S = (0.5, 1.5)
VARIACION = 0.2

_registro = structlog.get_logger("kuntur.pagos")


class SinRespuesta(Exception):
    """La pasarela no respondio tras los reintentos: el resultado es desconocido."""


def huella_peticion(medio: str, token: str) -> bytes:
    """``SHA-256(medio || token)`` (E06 §7): detecta una clave reutilizada con otro contenido."""
    return hashlib.sha256(medio.encode() + token.encode()).digest()


@dataclass
class Tiempos:
    """Se inyectan para probar los reintentos sin esperar de verdad."""

    presupuesto_s: float = PRESUPUESTO_S
    esperas_s: tuple[float, ...] = ESPERAS_S
    dormir: Callable[[float], Awaitable[None]] = asyncio.sleep
    monotono: Callable[[], float] = time.monotonic
    azar: Callable[[float, float], float] = random.uniform


class ServicioPagos:
    def __init__(
        self,
        pasarela: PasarelaPagos,
        cortacircuitos: Cortacircuitos,
        tiempos: Tiempos | None = None,
    ) -> None:
        self.pasarela = pasarela
        self.cortacircuitos = cortacircuitos
        self.tiempos = tiempos or Tiempos()

    @property
    def nombre_pasarela(self) -> str:
        return self.pasarela.nombre

    async def cerrar(self) -> None:
        cerrar = getattr(self.pasarela, "cerrar", None)
        if cerrar is not None:
            await cerrar()

    async def permitir_cobro(self) -> None:
        """Lanza ``PASARELA_NO_DISPONIBLE`` con ``Retry-After`` si el cortacircuitos no deja pasar.

        Va en T1, **antes** de crear el intento (E09 §5.1): si no pasa, no se crea nada. En
        semiabierto toma el unico turno de prueba, que ``cobrar`` usa despues sin volver a pedirlo.
        """
        await self.cortacircuitos.permitir()

    async def _con_reintentos(self, operacion: str, llamada: Callable[[], Awaitable[T]]) -> T:
        """Tramo ``pasarela.<operacion>`` y ``kc_pasarela_duracion_seg``: la llamada completa, con
        sus reintentos (es lo que espera quien paga)."""
        with (
            telemetria.tramo(f"pasarela.{operacion}", operacion=operacion),
            metricas.medir_pasarela(operacion),
        ):
            return await self._reintentar(operacion, llamada)

    async def _reintentar(self, operacion: str, llamada: Callable[[], Awaitable[T]]) -> T:
        """Lanza ``SinRespuesta`` si se agotaron los reintentos o el presupuesto, y relanza
        ``ErrorDeProveedor(reintentable=False)``."""
        t = self.tiempos
        limite = t.monotono() + t.presupuesto_s
        for numero in range(len(t.esperas_s) + 1):
            restante = limite - t.monotono()
            if restante <= 0:
                break
            try:
                async with asyncio.timeout(restante):
                    resultado = await llamada()
            except TimeoutError:
                pass  # agoto el presupuesto: igual que un tiempo agotado del adaptador
            except ErrorDeProveedor as exc:
                if not exc.reintentable:
                    # Respondio, pero con algo que reintentar no arregla. No es una caida: no
                    # cuenta para el cortacircuitos. Lo decide quien llama.
                    _registro.warning("pasarela_error_definitivo", operacion=operacion)
                    raise
            else:
                await self.cortacircuitos.exito()
                return resultado
            if numero == len(t.esperas_s):
                break
            espera = t.esperas_s[numero] * t.azar(1 - VARIACION, 1 + VARIACION)
            if t.monotono() + espera >= limite:
                break
            _registro.info("pasarela_reintento", operacion=operacion, numero=numero + 1)
            await t.dormir(espera)
        _registro.warning("pasarela_sin_respuesta", operacion=operacion)
        await self.cortacircuitos.falla()
        raise SinRespuesta(operacion)

    async def cobrar(
        self, *, intento_id: UUID, monto_centimos: int, medio: str, token: str, referencia: str
    ) -> ResultadoCargo | None:
        """Crea el cargo con ``clave_idempotencia = intento_pago.id``. ``None``: resultado
        desconocido (sin respuesta tras los reintentos, o una respuesta que no se entiende).

        Se llama **sin** transaccion abierta (despues del ``COMMIT`` de T1) y despues de
        ``permitir_cobro``.
        """
        clave = str(intento_id)

        async def llamada() -> ResultadoCargo:
            return await self.pasarela.crear_cargo(
                clave_idempotencia=clave,
                monto_centimos=monto_centimos,
                medio=medio,
                token=token,
                referencia=referencia,
            )

        try:
            return await self._con_reintentos("crear_cargo", llamada)
        except (SinRespuesta, ErrorDeProveedor):
            # No sabemos si cobro: el intento queda en_proceso y lo resuelve el aviso o la
            # conciliacion, que consultan con la misma clave (E09 §5.1).
            return None

    # Las demas operaciones piden paso al cortacircuitos (lanzan PASARELA_NO_DISPONIBLE si esta
    # abierto) y lanzan SinRespuesta o ErrorDeProveedor: quien llama (conciliacion, reembolsos)
    # reintenta en su siguiente vuelta.

    async def consultar_cargo(self, intento_id: UUID) -> ResultadoCargo | None:
        """``None``: la pasarela respondio que no existe un cargo con esa clave."""
        await self.cortacircuitos.permitir()
        clave = str(intento_id)

        async def llamada() -> ResultadoCargo | None:
            return await self.pasarela.consultar_cargo(clave_idempotencia=clave)

        return await self._con_reintentos("consultar_cargo", llamada)

    async def listar_cargos(self, desde: datetime, hasta: datetime) -> list[ResultadoCargo]:
        await self.cortacircuitos.permitir()

        async def llamada() -> list[ResultadoCargo]:
            return await self.pasarela.listar_cargos(desde=desde, hasta=hasta)

        return await self._con_reintentos("listar_cargos", llamada)

    async def listar_reembolsos(self, desde: datetime, hasta: datetime) -> list[ResultadoReembolso]:
        await self.cortacircuitos.permitir()

        async def llamada() -> list[ResultadoReembolso]:
            return await self.pasarela.listar_reembolsos(desde=desde, hasta=hasta)

        return await self._con_reintentos("listar_reembolsos", llamada)

    async def reembolsar(
        self, *, clave_idempotencia: str, referencia_pasarela: str, monto_centimos: int
    ) -> ResultadoReembolso:
        await self.cortacircuitos.permitir()

        async def llamada() -> ResultadoReembolso:
            return await self.pasarela.crear_reembolso(
                clave_idempotencia=clave_idempotencia,
                referencia_pasarela=referencia_pasarela,
                monto_centimos=monto_centimos,
            )

        return await self._con_reintentos("crear_reembolso", llamada)

    async def consultar_reembolso(self, clave_idempotencia: str) -> ResultadoReembolso | None:
        """``None``: la pasarela respondio que no existe un reembolso con esa clave."""
        await self.cortacircuitos.permitir()

        async def llamada() -> ResultadoReembolso | None:
            return await self.pasarela.consultar_reembolso(clave_idempotencia=clave_idempotencia)

        return await self._con_reintentos("consultar_reembolso", llamada)


# --- intentos de pago (E06 §7) ------------------------------------------------------------


async def registrar_intento(
    sesion: AsyncSession,
    *,
    compra_id: UUID,
    clave_idempotencia: UUID,
    medio: str,
    token: str,
    pasarela: str,
    monto_centimos: int,
    ahora: datetime,
) -> repositorio.IntentoPago:
    """``INSERT intento_pago`` en ``en_proceso`` con un ``id`` nuevo, que sera la clave hacia la
    pasarela en este y en todos los reintentos (E09 §5.1).

    Una peticion simultanea con la misma clave → ``IDEMPOTENCIA_EN_CURSO``; otro intento
    ``en_proceso`` de la compra (con otra clave) → ``ESTADO_INVALIDO``.
    """
    intento = repositorio.IntentoPago(
        id=uuid6.uuid7(),
        compra_id=compra_id,
        clave_idempotencia=clave_idempotencia,
        huella_peticion=huella_peticion(medio, token),
        medio=medio,
        pasarela=pasarela,
        estado="en_proceso",
        monto_centimos=monto_centimos,
        referencia_pasarela=None,
        motivo_rechazo=None,
        reintentable=None,
        resuelto_por=None,
        creado_en=ahora,
        resuelto_en=None,
    )
    try:
        await repositorio.insertar(sesion, intento)
    except repositorio.ViolacionUnica as exc:
        if exc.restriccion == repositorio.UQ_CLAVE:
            raise ErrorDeNegocio("IDEMPOTENCIA_EN_CURSO") from exc
        if exc.restriccion == repositorio.UQ_EN_PROCESO:
            raise ErrorDeNegocio("ESTADO_INVALIDO", "Ya hay un pago en proceso.") from exc
        raise
    return intento


def misma_peticion(intento: repositorio.IntentoPago, medio: str, token: str) -> bool:
    """Falso: la clave se reutilizo con otro contenido (``IDEMPOTENCIA_CONFLICTO``)."""
    return hmac.compare_digest(intento.huella_peticion, huella_peticion(medio, token))


PASARELA_CAJA = "caja"  # E06 §7: el efectivo de taquilla no pasa por ninguna pasarela


async def registrar_efectivo(
    sesion: AsyncSession,
    *,
    compra_id: UUID,
    clave_idempotencia: UUID,
    monto_centimos: int,
    monto_recibido: str,
    ahora: datetime,
) -> repositorio.IntentoPago:
    """El intento en efectivo de taquilla, ya ``aprobado`` (E09 §5.3 "Efectivo"), en la
    transaccion de quien cobra. La huella usa el ``monto_recibido``: repetir la clave con otro
    monto es ``IDEMPOTENCIA_CONFLICTO``, como un token distinto."""
    intento = repositorio.IntentoPago(
        id=uuid6.uuid7(),
        compra_id=compra_id,
        clave_idempotencia=clave_idempotencia,
        huella_peticion=huella_peticion("efectivo", monto_recibido),
        medio="efectivo",
        pasarela=PASARELA_CAJA,
        estado="aprobado",
        monto_centimos=monto_centimos,
        referencia_pasarela=None,
        motivo_rechazo=None,
        reintentable=None,
        resuelto_por="caja",
        creado_en=ahora,
        resuelto_en=ahora,
    )
    try:
        await repositorio.insertar(sesion, intento)
    except repositorio.ViolacionUnica as exc:
        if exc.restriccion == repositorio.UQ_CLAVE:
            raise ErrorDeNegocio("IDEMPOTENCIA_EN_CURSO") from exc
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La compra ya tiene un pago.") from exc
    return intento


async def aplicar_resultado(
    sesion: AsyncSession,
    intento_id: UUID,
    resultado: ResultadoCargo,
    origen: repositorio.ResueltoPor,
    ahora: datetime,
) -> bool:
    """Lleva el intento al estado del cargo. Verdadero solo si **este** llamado lo resolvio.

    ``pendiente`` no resuelve nada: solo guarda la referencia del cargo, si llego.
    """
    if resultado.estado == "pendiente":
        if resultado.referencia_pasarela is not None:
            await repositorio.anotar_referencia(sesion, intento_id, resultado.referencia_pasarela)
        return False
    return await repositorio.resolver(
        sesion,
        intento_id,
        estado=resultado.estado,
        referencia_pasarela=resultado.referencia_pasarela,
        motivo_rechazo=resultado.motivo if resultado.estado == "rechazado" else None,
        reintentable=resultado.reintentable if resultado.estado == "rechazado" else None,
        resuelto_por=origen,
        ahora=ahora,
    )
