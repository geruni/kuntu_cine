"""Reembolsos y diferencias de conciliacion (E06 §7; E09 §5.7.1 y §5.8).

- Todo reembolso lleva una clave de idempotencia **natural** (``reembolso.clave_idempotencia``,
  p. ej. ``sin_compra:<pasarela>:<cargo>``): pedirlo dos veces no crea dos. Hacia la pasarela la
  clave es ``reembolso.id``, que nunca cambia entre reintentos (G01 §4).
- Las transiciones son las de E05 §4, escritas como ``UPDATE … WHERE estado = <origen>``.
- Aqui no se llama a la pasarela: eso lo hace ``procesar_reembolsos``, sin transaccion abierta.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria import fachada as auditoria
from kuntur.pagos.puertos import ResultadoCargo
from kuntur.plataforma import outbox

MOTIVO_SIN_COMPRA = "pago_sin_compra"
RESOLUCION_AUTOMATICA = "reembolsado automáticamente"  # E09 §5.7.1, texto literal
MEDIOS_PASARELA = ("yape", "tarjeta")

_registro = structlog.get_logger("kuntur.pagos")

_COLUMNAS = (
    "id, compra_id, intento_pago_id, pasarela, cargo_referencia, diferencia_conciliacion_id, "
    "motivo, monto_centimos, medio, estado, clave_idempotencia, referencia_pasarela, "
    "solicitado_por, motivo_texto, oferta_reventa_id, intentos, proximo_intento_en, "
    "ultimo_error, creado_en, completado_en"
)


@dataclass(frozen=True)
class Reembolso:
    id: UUID
    compra_id: UUID | None
    intento_pago_id: UUID | None
    pasarela: str
    cargo_referencia: str | None
    diferencia_conciliacion_id: UUID | None
    motivo: str
    monto_centimos: int
    medio: str
    estado: str
    clave_idempotencia: str
    referencia_pasarela: str | None
    solicitado_por: UUID | None
    motivo_texto: str | None
    oferta_reventa_id: UUID | None
    intentos: int
    proximo_intento_en: datetime
    ultimo_error: str | None
    creado_en: datetime
    completado_en: datetime | None


def _reembolso(fila: Row[Any]) -> Reembolso:
    return Reembolso(**fila._mapping)


def clave_sin_compra(pasarela: str, referencia_cargo: str) -> str:
    return f"sin_compra:{pasarela}:{referencia_cargo}"


async def por_clave(sesion: AsyncSession, clave: str) -> Reembolso | None:
    fila = (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM reembolso WHERE clave_idempotencia = :k"),  # noqa: S608
            {"k": clave},
        )
    ).first()
    return None if fila is None else _reembolso(fila)


async def obtener(
    sesion: AsyncSession, reembolso_id: UUID, *, para_actualizar: bool = False
) -> Reembolso | None:
    bloqueo = " FOR UPDATE" if para_actualizar else ""
    fila = (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM reembolso WHERE id = :id{bloqueo}"),  # noqa: S608
            {"id": reembolso_id},
        )
    ).first()
    return None if fila is None else _reembolso(fila)


# --- pago sin compra (E09 §5.7.1) ---------------------------------------------------------


async def registrar_pago_sin_compra(
    sesion: AsyncSession, cargo: ResultadoCargo, pasarela: str, ahora: datetime
) -> UUID | None:
    """Un cargo aprobado sin ``intento_pago``: diferencia ``pago_sin_compra`` y su reembolso por el
    total. Idempotente: devuelve el ``id`` del reembolso solo si **este** llamado lo creo.

    Ademas de ``diferencia_abierta_uq`` se mira primero si el reembolso ya existe: cuando la
    diferencia ya quedo ``resuelta`` el indice parcial no la ve, y la conciliacion (que mira los
    ultimos 15 min) volveria a abrir otra para el mismo cargo (duda 114).
    """
    if cargo.estado != "aprobado" or cargo.referencia_pasarela is None:
        return None
    clave = clave_sin_compra(pasarela, cargo.referencia_pasarela)
    if await por_clave(sesion, clave) is not None:
        return None
    diferencia_id = (
        await sesion.execute(
            text(
                "INSERT INTO diferencia_conciliacion (id, tipo, pasarela, referencia_pasarela, "
                "monto_pasarela_centimos, estado, detectada_en) VALUES (:id, 'pago_sin_compra', "
                ":pasarela, :ref, :monto, 'abierta', :ahora) "
                "ON CONFLICT (tipo, pasarela, referencia_pasarela) WHERE estado = 'abierta' "
                "DO NOTHING RETURNING id"
            ),
            {
                "id": uuid6.uuid7(),
                "pasarela": pasarela,
                "ref": cargo.referencia_pasarela,
                "monto": cargo.monto_centimos,
                "ahora": ahora,
            },
        )
    ).scalar_one_or_none()
    if diferencia_id is None:
        return None
    # El cargo dice su medio; si una pasarela no lo dijera, no es efectivo (que no pasa por ella).
    medio = cargo.medio if cargo.medio in MEDIOS_PASARELA else "tarjeta"
    reembolso_id = (
        await sesion.execute(
            text(
                "INSERT INTO reembolso (id, compra_id, intento_pago_id, pasarela, "
                "cargo_referencia, diferencia_conciliacion_id, motivo, monto_centimos, medio, "
                "estado, clave_idempotencia, proximo_intento_en, creado_en) VALUES (:id, NULL, "
                "NULL, :pasarela, :ref, :dif, 'pago_sin_compra', :monto, :medio, 'pendiente', "
                ":clave, :ahora, :ahora) ON CONFLICT (clave_idempotencia) DO NOTHING RETURNING id"
            ),
            {
                "id": uuid6.uuid7(),
                "pasarela": pasarela,
                "ref": cargo.referencia_pasarela,
                "dif": diferencia_id,
                "monto": cargo.monto_centimos,
                "medio": medio,
                "clave": clave,
                "ahora": ahora,
            },
        )
    ).scalar_one_or_none()
    if reembolso_id is None:
        return None
    await auditoria.registrar(
        sesion,
        auditoria.SISTEMA,
        "reembolso.creado",
        "reembolso",
        str(reembolso_id),
        {
            "motivo": MOTIVO_SIN_COMPRA,
            "monto_centimos": cargo.monto_centimos,
            "diferencia_conciliacion_id": str(diferencia_id),
        },
        ahora=ahora,
    )
    await outbox.publicar(
        sesion,
        "conciliacion.diferencia_detectada",
        diferencia_id,
        {"diferencia_id": str(diferencia_id), "tipo": "pago_sin_compra"},
        ahora=ahora,
    )
    await outbox.publicar(
        sesion,
        "reembolso.solicitado",
        reembolso_id,
        {
            "reembolso_id": str(reembolso_id),
            "compra_id": None,
            "motivo": MOTIVO_SIN_COMPRA,
            "monto_centimos": cargo.monto_centimos,
            "medio": medio,
        },
        ahora=ahora,
    )
    _registro.warning("pago_sin_compra", reembolso_id=str(reembolso_id))
    return UUID(str(reembolso_id))


# --- completar (E09 §5.8) -----------------------------------------------------------------


async def completar(
    sesion: AsyncSession,
    reembolso_id: UUID,
    referencia_pasarela: str | None,
    ahora: datetime,
    *,
    desde: str = "en_proceso",
) -> bool:
    """``<desde> → completado``; en ``pago_sin_compra`` resuelve la diferencia en la misma
    transaccion. Verdadero solo si **este** llamado lo completo (el aviso y el trabajo pueden
    llegar a la vez)."""
    fila = (
        await sesion.execute(
            text(
                "UPDATE reembolso SET estado = 'completado', completado_en = :ahora, "
                "referencia_pasarela = COALESCE(:ref, referencia_pasarela), ultimo_error = NULL "
                "WHERE id = :id AND estado = :desde "
                "RETURNING compra_id, motivo, monto_centimos, diferencia_conciliacion_id"
            ),
            {"id": reembolso_id, "ref": referencia_pasarela, "ahora": ahora, "desde": desde},
        )
    ).first()
    if fila is None:
        return False
    if fila.motivo == MOTIVO_SIN_COMPRA and fila.diferencia_conciliacion_id is not None:
        await sesion.execute(
            text(
                "UPDATE diferencia_conciliacion SET estado = 'resuelta', resolucion = :res, "
                "resuelta_por = NULL, resuelta_en = :ahora WHERE id = :id AND estado = 'abierta'"
            ),
            {"id": fila.diferencia_conciliacion_id, "res": RESOLUCION_AUTOMATICA, "ahora": ahora},
        )
    await outbox.publicar(
        sesion,
        "reembolso.completado",
        reembolso_id,
        {
            "reembolso_id": str(reembolso_id),
            "compra_id": None if fila.compra_id is None else str(fila.compra_id),
            "motivo": fila.motivo,
            "monto_centimos": fila.monto_centimos,
        },
        ahora=ahora,
    )
    return True


async def confirmar_reembolso(
    sesion: AsyncSession, clave_pasarela: str, referencia_pasarela: str | None, ahora: datetime
) -> bool:
    """Aviso ``reembolso.completado`` (E09 §5.5). La clave hacia la pasarela es ``reembolso.id``.

    Solo completa un reembolso ``en_proceso`` (E05 §4): si ya volvio a ``pendiente``, el
    siguiente ``procesar_reembolsos`` lo pide otra vez con la misma clave y la pasarela devuelve
    el que ya existe.
    """
    try:
        reembolso_id = UUID(clave_pasarela)
    except ValueError:
        return False
    return await completar(sesion, reembolso_id, referencia_pasarela, ahora)


async def reembolsado_por_intento(sesion: AsyncSession, intento_ids: list[UUID]) -> dict[UUID, int]:
    """Suma de reembolsos ``completado`` por intento (para el cuadre de V03 §5.2)."""
    filas = await sesion.execute(
        text(
            "SELECT intento_pago_id, sum(monto_centimos) AS total FROM reembolso "
            "WHERE estado = 'completado' AND intento_pago_id = ANY(CAST(:ids AS uuid[])) "
            "GROUP BY intento_pago_id"
        ),
        {"ids": intento_ids},
    )
    return {f.intento_pago_id: int(f.total) for f in filas}


async def sin_compra_de_cargos(sesion: AsyncSession, referencias: list[str]) -> set[str]:
    """Cargos con su diferencia ``pago_sin_compra`` y su reembolso (V03 §5.2 punto 1)."""
    filas = await sesion.execute(
        text(
            "SELECT d.referencia_pasarela FROM diferencia_conciliacion d "
            "JOIN reembolso r ON r.diferencia_conciliacion_id = d.id "
            "WHERE d.tipo = 'pago_sin_compra' AND d.referencia_pasarela = ANY(:refs)"
        ),
        {"refs": referencias},
    )
    return {str(f.referencia_pasarela) for f in filas}
