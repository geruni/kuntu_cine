"""Turnos de caja y arqueo (E07 §11; E09 §17.2; RF-TAQ-04, RN-46).

- Un turno abierto por cajero (``turno_caja_abierto_uq``): el segundo es ``ESTADO_INVALIDO``.
- La sede del turno es la del cajero, leida de la base al abrir (``personal.sede_id`` llega en la
  sesion); despues, la sede de un turno se lee siempre del turno (E10 §3 regla 2).
- Los movimientos los registra quien cobra o paga (``compras``), en su misma transaccion.
- Los apartados son de ``inventario`` (mismo nivel, E03 §4): el cierre pregunta por los activos del
  turno con una funcion que registra ``principal`` (E03 §7.3).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria import fachada as auditoria
from kuntur.caja import dominio, repositorio
from kuntur.cuentas.fachada import Usuario, exigir_permiso
from kuntur.plataforma import outbox
from kuntur.plataforma.dinero import a_texto, desde_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

MOTIVO_MAX = 500

ApartadosActivos = Callable[[AsyncSession, UUID], Awaitable[int]]
_apartados_activos: list[ApartadosActivos] = []


def registrar_apartados_activos(fuente: ApartadosActivos) -> None:
    _apartados_activos[:] = [fuente]


@dataclass(frozen=True)
class Turno:
    id: UUID
    cajero_id: UUID
    sede_id: UUID
    estado: str


def _turno(fila: Any) -> Turno:
    return Turno(id=fila.id, cajero_id=fila.cajero_id, sede_id=fila.sede_id, estado=fila.estado)


def _actor(usuario: Usuario) -> auditoria.Actor:
    return auditoria.Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


# --- para otros modulos -----------------------------------------------------------------------


async def turno_abierto(sesion: AsyncSession, cajero_id: UUID) -> Turno | None:
    fila = await repositorio.abierto_de(sesion, cajero_id)
    return None if fila is None else _turno(fila)


async def exigir_turno(sesion: AsyncSession, usuario: Usuario) -> Turno:
    """El turno abierto del cajero, o ``TURNO_CAJA_REQUERIDO`` (E09 §4.1)."""
    turno = await turno_abierto(sesion, usuario.cuenta_id)
    if turno is None:
        raise ErrorDeNegocio("TURNO_CAJA_REQUERIDO")
    return turno


async def turno(sesion: AsyncSession, turno_id: UUID) -> Turno | None:
    fila = await repositorio.obtener(sesion, turno_id)
    return None if fila is None else _turno(fila)


async def registrar_movimiento(
    sesion: AsyncSession,
    turno_id: UUID,
    tipo: dominio.TipoMovimiento,
    medio: str,
    monto_centimos: int,
    ahora: datetime,
    *,
    compra_id: UUID | None = None,
    reembolso_id: UUID | None = None,
    entrada_id: UUID | None = None,
) -> None:
    """En la transaccion de quien llama. ``monto_centimos`` en positivo; el reembolso se guarda
    negativo (sale de la caja)."""
    await repositorio.insertar_movimiento(
        sesion,
        {
            "id": uuid6.uuid7(),
            "turno_caja_id": turno_id,
            "tipo": tipo,
            "medio": medio,
            "monto_centimos": dominio.monto_de(tipo, monto_centimos),
            "compra_id": compra_id,
            "reembolso_id": reembolso_id,
            "entrada_id": entrada_id,
            "creado_en": ahora,
        },
    )


# --- vista (E07 §11) ----------------------------------------------------------------------------


async def _arqueo(sesion: AsyncSession, fila: Any) -> tuple[dominio.Arqueo, list[Any]]:
    movimientos = await repositorio.movimientos(sesion, fila.id)
    arqueo = dominio.arquear(
        fila.fondo_inicial_centimos,
        [dominio.Movimiento(m.tipo, m.medio, m.monto_centimos) for m in movimientos],
    )
    return arqueo, movimientos


async def vista(sesion: AsyncSession, fila: Any) -> dict[str, Any]:
    """El ``turno`` de E07 §11 con el arqueo (parcial si sigue abierto).

    ``movimientos`` no esta en E07 §11: se agrego para que el turno muestre la diferencia de
    tarifa y los reembolsos uno por uno (duda 47 de la verificadora; duda 133).
    """
    arqueo, movimientos = await _arqueo(sesion, fila)
    esperado = (
        arqueo.efectivo_esperado
        if fila.efectivo_esperado_centimos is None
        else fila.efectivo_esperado_centimos
    )
    return {
        "id": str(fila.id),
        "estado": fila.estado,
        "sede_id": str(fila.sede_id),
        "abierto_en": en_lima(fila.abierto_en),
        "cerrado_en": None if fila.cerrado_en is None else en_lima(fila.cerrado_en),
        "fondo_inicial": a_texto(fila.fondo_inicial_centimos),
        "ventas": {medio: a_texto(v) for medio, v in arqueo.ventas.items()},
        "reembolsos_efectivo": a_texto(arqueo.reembolsos_efectivo),
        "efectivo_esperado": a_texto(esperado),
        "efectivo_contado": None
        if fila.efectivo_contado_centimos is None
        else a_texto(fila.efectivo_contado_centimos),
        "diferencia": None
        if fila.diferencia_centimos is None
        else dominio.con_signo(fila.diferencia_centimos),
        "motivo_diferencia": fila.motivo_diferencia,
        "movimientos": [
            {
                "tipo": m.tipo,
                "medio": m.medio,
                "monto": a_texto(abs(m.monto_centimos)),
                "compra_id": None if m.compra_id is None else str(m.compra_id),
                "creado_en": en_lima(m.creado_en),
            }
            for m in movimientos
        ],
    }


# --- rutas ------------------------------------------------------------------------------------


async def abrir(
    sesion: AsyncSession, usuario: Usuario, fondo_inicial: str, ahora: datetime
) -> dict[str, Any]:
    """``POST /taquilla/turnos``. La sede del turno es la del cajero."""
    exigir_permiso(usuario, "caja.operar", usuario.sede_id)
    assert usuario.sede_id is not None  # noqa: S101 (exigir_permiso con alcance de sede)
    fondo = desde_texto(fondo_inicial, "fondo_inicial")
    turno_id = uuid6.uuid7()
    try:
        await repositorio.insertar(
            sesion,
            {
                "id": turno_id,
                "cajero_id": usuario.cuenta_id,
                "sede_id": usuario.sede_id,
                "fondo_inicial_centimos": fondo,
                "abierto_en": ahora,
            },
        )
    except repositorio.TurnoYaAbierto:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Ya tienes un turno de caja abierto.") from None
    await auditoria.registrar(
        sesion,
        _actor(usuario),
        "caja.turno_abierto",
        "turno_caja",
        str(turno_id),
        {"fondo_inicial_centimos": fondo},
        ahora=ahora,
    )
    fila = await repositorio.obtener(sesion, turno_id)
    return await vista(sesion, fila)


async def _propio_abierto(sesion: AsyncSession, usuario: Usuario, *, bloquear: bool) -> Any:
    fila = await repositorio.abierto_de(sesion, usuario.cuenta_id, bloquear=bloquear)
    # Sin turno no hay sede que mirar: basta con el permiso (como en la duda 93).
    exigir_permiso(usuario, "caja.operar", usuario.sede_id if fila is None else fila.sede_id)
    if fila is None:
        raise ErrorDeNegocio("TURNO_CAJA_REQUERIDO")
    return fila


async def actual(sesion: AsyncSession, usuario: Usuario) -> dict[str, Any]:
    """``GET /taquilla/turnos/actual`` con el arqueo parcial."""
    return await vista(sesion, await _propio_abierto(sesion, usuario, bloquear=False))


def _motivo(texto: str | None) -> str | None:
    if texto is None or not texto.strip():
        return None
    return texto.strip()


async def cerrar(
    sesion: AsyncSession,
    usuario: Usuario,
    efectivo_contado: str,
    motivo_diferencia: str | None,
    ahora: datetime,
) -> dict[str, Any]:
    """``POST /taquilla/turnos/actual/cierre`` (E09 §17.2)."""
    fila = await _propio_abierto(sesion, usuario, bloquear=True)
    contado = desde_texto(efectivo_contado, "efectivo_contado")
    if not _apartados_activos:
        raise RuntimeError("caja sin la fuente de apartados activos (principal)")
    if await _apartados_activos[0](sesion, fila.id) > 0:
        raise ErrorDeNegocio(
            "ESTADO_INVALIDO", "Hay asientos apartados en este turno: libéralos o cóbralos."
        )
    arqueo, _ = await _arqueo(sesion, fila)
    diferencia = contado - arqueo.efectivo_esperado
    motivo = _motivo(motivo_diferencia)
    if diferencia != 0 and motivo is None:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Hay diferencia con lo esperado: indica el motivo.",
            errores=[{"campo": "motivo_diferencia", "mensaje": "Requerido si hay diferencia"}],
        )
    if not await repositorio.cerrar(
        sesion,
        fila.id,
        esperado=arqueo.efectivo_esperado,
        contado=contado,
        diferencia=diferencia,
        motivo=motivo,
        ahora=ahora,
    ):
        raise ErrorDeNegocio("TURNO_CAJA_REQUERIDO")  # con el bloqueo tomado no deberia pasar
    await auditoria.registrar(
        sesion,
        _actor(usuario),
        "caja.turno_cerrado",
        "turno_caja",
        str(fila.id),
        {
            "efectivo_esperado_centimos": arqueo.efectivo_esperado,
            "efectivo_contado_centimos": contado,
            "diferencia_centimos": diferencia,
        },
        ahora=ahora,
    )
    if diferencia != 0:
        await outbox.publicar(
            sesion,
            "caja.diferencia_registrada",
            fila.id,
            {
                "turno_caja_id": str(fila.id),
                "sede_id": str(fila.sede_id),
                "diferencia_centimos": diferencia,
            },
            ahora=ahora,
        )
    return await vista(sesion, await repositorio.obtener(sesion, fila.id))
