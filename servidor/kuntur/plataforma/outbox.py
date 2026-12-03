"""Bandeja de salida (E03 §7.2, E06 §11).

``publicar`` inserta en ``outbox_evento`` **dentro de la transaccion del cambio de estado**: si esta
se revierte, el evento no existe. ``Despachador`` entrega los eventos a sus suscriptores.

Como se entrega cada evento:

1. Se leen hasta 100 ids pendientes y disponibles (``disponible_en <= :ahora``), sin bloquear.
2. Hasta 10 a la vez, cada uno en **su propia transaccion y conexion**: se reclama la fila con
   ``FOR UPDATE SKIP LOCKED`` (si otro proceso ya la tiene, se salta), se ejecutan todos sus
   suscriptores con esa misma sesion y se marca ``procesado_en``. Todo en un solo ``COMMIT``.
3. Si un suscriptor falla, la transaccion se revierte entera y, en otra transaccion, se anota el
   intento con espera exponencial (2, 4, 8... s, maximo 5 min). Tras 10 intentos el evento queda
   con ``ultimo_error`` y se alerta.

Marcar al final (y no antes de ejecutar) es lo que da "al menos una vez": si el proceso muere a la
mitad, el evento sigue pendiente y se vuelve a entregar. Por eso los suscriptores son idempotentes
(usan ``evento.id`` o una clave natural) y **no llaman a sistemas externos**: dejan el trabajo en
su tabla con estado ``pendiente`` para un trabajo del ``worker``.

El bloqueo se toma por evento y no sobre el lote: un lote bloqueado en una transaccion impediria
procesar sus eventos en otras conexiones.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.plataforma import registros, telemetria
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.reloj import Reloj

# E02 §8. Un tipo fuera de la lista es un error de programacion.
TIPOS: frozenset[str] = frozenset(
    {
        "apartado.creado",
        "apartado.liberado",
        "compra.cobrada",
        "compra.completada",
        "compra.fallida",
        "compra.expirada",
        "compra.reembolsando",
        "compra.reembolsada",
        "reembolso.solicitado",
        "reembolso.completado",
        "entrada.emitida",
        "entrada.anulada",
        "funcion.cancelada",
        "oferta.publicada",
        "oferta.vendida",
        "oferta.retirada",
        "oferta.expirada",
        "comprobante.emitido",
        "aforo.umbral_alcanzado",
        "aprobacion.solicitada",
        "aprobacion.resuelta",
        "conciliacion.diferencia_detectada",
        "caja.diferencia_registrada",
        "preventa.agotada",
        "reclamo.registrado",
        "cuenta.eliminada",
        "antifraude.alerta_creada",
    }
)

TAMANO_LOTE = 100
EN_PARALELO = 10
MAX_INTENTOS = 10
ESPERA_MAXIMA_SEG = 300
LARGO_MAX_ERROR = 500

_registro = structlog.get_logger("kuntur.outbox")


@dataclass(frozen=True)
class Evento:
    id: UUID
    tipo: str
    agregado_id: str
    datos: Mapping[str, Any]
    traza_id: str | None
    creado_en: datetime
    intentos: int


Suscriptor = Callable[[AsyncSession, Evento], Awaitable[None]]


class RegistroSuscriptores:
    """Quien escucha cada tipo. Se llena al arrancar (``eventos.py`` de cada modulo)."""

    def __init__(self) -> None:
        self._por_tipo: dict[str, list[Suscriptor]] = {}

    def suscribir(self, tipo: str, suscriptor: Suscriptor) -> None:
        if tipo not in TIPOS:
            raise ValueError(f"evento fuera de E02 §8: {tipo}")
        self._por_tipo.setdefault(tipo, []).append(suscriptor)

    def de(self, tipo: str) -> list[Suscriptor]:
        return list(self._por_tipo.get(tipo, ()))


# Registro del proceso. Las pruebas usan uno propio.
suscriptores = RegistroSuscriptores()


async def publicar(
    sesion: AsyncSession,
    tipo: str,
    agregado_id: str | UUID,
    datos: Mapping[str, Any],
    *,
    ahora: datetime,
) -> UUID:
    """Registra el evento en la transaccion de ``sesion``. ``ahora`` viene de ``Reloj.ahora()``."""
    if tipo not in TIPOS:
        raise ValueError(f"evento fuera de E02 §8: {tipo}")
    evento_id = uuid6.uuid7()
    await sesion.execute(
        text(
            "INSERT INTO outbox_evento "
            "(id, tipo, agregado_id, datos, traza_id, creado_en, disponible_en) "
            "VALUES (:id, :tipo, :agregado_id, CAST(:datos AS jsonb), :traza_id, :ahora, :ahora)"
        ),
        {
            "id": evento_id,
            "tipo": tipo,
            "agregado_id": str(agregado_id),
            "datos": json.dumps(datos, default=str),
            "traza_id": telemetria.traza_actual(),
            "ahora": ahora,
        },
    )
    return evento_id


async def resumen(sesion: AsyncSession) -> dict[str, int]:
    """Pendientes (sin procesar) y, de ellos, los que tienen error."""
    fila = (
        await sesion.execute(
            text(
                "SELECT count(*) AS pendientes, "
                "count(*) FILTER (WHERE ultimo_error IS NOT NULL) AS con_error "
                "FROM outbox_evento WHERE procesado_en IS NULL"
            )
        )
    ).one()
    return {"pendientes": int(fila.pendientes), "con_error": int(fila.con_error)}


async def medidas(sesion: AsyncSession, ahora: datetime) -> tuple[int, float]:
    """``kc_outbox_pendientes`` y ``kc_outbox_retraso_seg`` (E11 §6.2): cuantos eventos esperan y
    cuanto lleva esperando el mas antiguo. Un evento agotado (10 intentos) sigue pendiente y su
    retraso crece: asi ``OutboxRetrasado`` avisa de un suscriptor roto. Lee con ``:ahora`` del reloj
    de negocio, como todo plazo."""
    fila = (
        await sesion.execute(
            text(
                "SELECT count(*) AS pendientes, "
                "COALESCE(EXTRACT(EPOCH FROM (CAST(:ahora AS timestamptz) - min(creado_en))), 0) "
                "AS retraso FROM outbox_evento WHERE procesado_en IS NULL"
            ),
            {"ahora": ahora},
        )
    ).one()
    return int(fila.pendientes), max(0.0, float(fila.retraso))


def _texto_error(exc: BaseException) -> str:
    # El mensaje de una excepcion puede traer datos personales: pasa por la misma red que los
    # registros (E10 §7.3).
    return registros.limpiar_texto(f"{type(exc).__name__}: {exc}")[:LARGO_MAX_ERROR]


class Despachador:
    def __init__(
        self,
        bd: BaseDatos,
        reloj: Reloj,
        fallas: PuntosDeFalla,
        registro: RegistroSuscriptores | None = None,
        *,
        tamano_lote: int = TAMANO_LOTE,
        en_paralelo: int = EN_PARALELO,
        max_intentos: int = MAX_INTENTOS,
    ) -> None:
        self._bd = bd
        self._reloj = reloj
        self._fallas = fallas
        self._registro = registro or suscriptores
        self._lote = tamano_lote
        self._semaforo = asyncio.Semaphore(en_paralelo)
        self._max_intentos = max_intentos
        self.ultimo_lote = 0  # cuantos eventos tomo el ultimo ciclo (lo mira soporte_pruebas)

    async def ciclo(self) -> bool:
        """Procesa un lote. Devuelve ``True`` si vino lleno: hay que leer otro sin esperar."""
        async with self._bd.transaccion() as sesion:
            ids = list(
                (
                    await sesion.execute(
                        text(
                            "SELECT id FROM outbox_evento "
                            "WHERE procesado_en IS NULL AND disponible_en <= :ahora "
                            "AND intentos < :max_intentos "
                            "ORDER BY disponible_en LIMIT :lote"
                        ),
                        {
                            "ahora": self._reloj.ahora(),
                            "max_intentos": self._max_intentos,
                            "lote": self._lote,
                        },
                    )
                ).scalars()
            )
        self.ultimo_lote = len(ids)
        if ids:
            await asyncio.gather(*(self._con_turno(i) for i in ids))
        return len(ids) == self._lote

    async def _con_turno(self, evento_id: UUID) -> None:
        async with self._semaforo:
            try:
                await self._entregar(evento_id)
            except Exception as exc:
                await self._anotar_falla(evento_id, exc)

    async def _entregar(self, evento_id: UUID) -> None:
        async with self._bd.transaccion() as sesion:
            fila = (
                await sesion.execute(
                    text(
                        "SELECT id, tipo, agregado_id, datos, traza_id, creado_en, intentos "
                        "FROM outbox_evento WHERE id = :id AND procesado_en IS NULL "
                        "FOR UPDATE SKIP LOCKED"
                    ),
                    {"id": evento_id},
                )
            ).one_or_none()
            if fila is None:
                return  # ya procesado o en manos de otro proceso
            evento = Evento(
                id=fila.id,
                tipo=fila.tipo,
                agregado_id=fila.agregado_id,
                datos=fila.datos,
                traza_id=fila.traza_id,
                creado_en=fila.creado_en,
                intentos=fila.intentos,
            )
            # Une los registros y la traza del worker con los de la peticion que publico el evento
            # (E11 §6.1): el tramo cuelga de esa traza, no abre otra.
            with (
                structlog.contextvars.bound_contextvars(
                    traza_id=evento.traza_id, evento_id=str(evento.id)
                ),
                telemetria.continuar_traza(
                    evento.traza_id, "outbox.despachar", evento.tipo, tipo=evento.tipo
                ),
            ):
                for suscriptor in self._registro.de(evento.tipo):
                    await suscriptor(sesion, evento)
                await self._fallas.punto("outbox_antes_de_marcar")
            await sesion.execute(
                text("UPDATE outbox_evento SET procesado_en = :ahora WHERE id = :id"),
                {"id": evento_id, "ahora": self._reloj.ahora()},
            )

    async def _anotar_falla(self, evento_id: UUID, exc: Exception) -> None:
        try:
            async with self._bd.transaccion() as sesion:
                intentos = (
                    await sesion.execute(
                        text(
                            "UPDATE outbox_evento SET intentos = intentos + 1, "
                            "ultimo_error = :error, "
                            "disponible_en = CAST(:ahora AS timestamptz) "
                            "  + make_interval(secs => least(power(2, intentos + 1), :maximo)) "
                            "WHERE id = :id AND procesado_en IS NULL RETURNING intentos"
                        ),
                        {
                            "id": evento_id,
                            "error": _texto_error(exc),
                            "ahora": self._reloj.ahora(),
                            "maximo": ESPERA_MAXIMA_SEG,
                        },
                    )
                ).scalar_one_or_none()
        except Exception:
            _registro.exception("outbox_no_pudo_anotar_falla", evento_id=str(evento_id))
            return
        if intentos is not None and intentos >= self._max_intentos:
            _registro.error(
                "outbox_evento_agotado", evento_id=str(evento_id), tipo=type(exc).__name__
            )
        else:
            _registro.warning(
                "outbox_suscriptor_fallo", evento_id=str(evento_id), tipo=type(exc).__name__
            )
