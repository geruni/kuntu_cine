"""SQL de ``intento_pago`` (E06 §7).

Las transiciones son las de E05: ``en_proceso → aprobado | rechazado``, escritas como
``UPDATE … WHERE estado = 'en_proceso'`` para que de dos caminos que llegan a la vez (respuesta,
aviso, conciliacion) solo uno gane.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

EstadoIntento = Literal["en_proceso", "aprobado", "rechazado"]
ResueltoPor = Literal["respuesta", "aviso", "conciliacion", "caja"]

UQ_CLAVE = "intento_pago_compra_clave_uq"
UQ_EN_PROCESO = "intento_pago_en_proceso_uq"

_COLUMNAS = (
    "id, compra_id, clave_idempotencia, huella_peticion, medio, pasarela, estado, "
    "monto_centimos, referencia_pasarela, motivo_rechazo, reintentable, resuelto_por, "
    "creado_en, resuelto_en"
)


@dataclass(frozen=True)
class IntentoPago:
    id: UUID
    compra_id: UUID
    clave_idempotencia: UUID
    huella_peticion: bytes
    medio: str
    pasarela: str
    estado: EstadoIntento
    monto_centimos: int
    referencia_pasarela: str | None
    motivo_rechazo: str | None
    reintentable: bool | None
    resuelto_por: ResueltoPor | None
    creado_en: datetime
    resuelto_en: datetime | None


def _intento(fila: Row[Any]) -> IntentoPago:
    return IntentoPago(**fila._mapping)


class ViolacionUnica(Exception):
    def __init__(self, restriccion: str | None) -> None:
        super().__init__(restriccion)
        self.restriccion = restriccion


def _restriccion(exc: IntegrityError) -> str | None:
    original = exc.orig
    for candidato in (original, getattr(original, "__cause__", None)):
        nombre = getattr(candidato, "constraint_name", None)
        if nombre:
            return str(nombre)
    texto = str(original)
    for nombre in (UQ_CLAVE, UQ_EN_PROCESO):
        if nombre in texto:
            return nombre
    return None


async def insertar(sesion: AsyncSession, intento: IntentoPago) -> None:
    """Lanza ``ViolacionUnica`` con el nombre de la restriccion. El punto de guardado deja la
    transaccion de quien llama usable despues del error."""
    try:
        async with sesion.begin_nested():
            await sesion.execute(
                text(
                    f"INSERT INTO intento_pago ({_COLUMNAS}) VALUES (:id, :compra_id, "  # noqa: S608
                    ":clave_idempotencia, :huella_peticion, :medio, :pasarela, :estado, "
                    ":monto_centimos, :referencia_pasarela, :motivo_rechazo, :reintentable, "
                    ":resuelto_por, :creado_en, :resuelto_en)"
                ),
                intento.__dict__,
            )
    except IntegrityError as exc:
        raise ViolacionUnica(_restriccion(exc)) from exc


async def obtener(
    sesion: AsyncSession, intento_id: UUID, *, para_actualizar: bool = False
) -> IntentoPago | None:
    bloqueo = " FOR UPDATE" if para_actualizar else ""
    fila = (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM intento_pago WHERE id = :id{bloqueo}"),  # noqa: S608
            {"id": intento_id},
        )
    ).first()
    return None if fila is None else _intento(fila)


async def por_clave(sesion: AsyncSession, compra_id: UUID, clave: UUID) -> IntentoPago | None:
    fila = (
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS} FROM intento_pago "  # noqa: S608
                "WHERE compra_id = :c AND clave_idempotencia = :k"
            ),
            {"c": compra_id, "k": clave},
        )
    ).first()
    return None if fila is None else _intento(fila)


async def de_compra(sesion: AsyncSession, compra_id: UUID) -> list[IntentoPago]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM intento_pago WHERE compra_id = :c "  # noqa: S608
            "ORDER BY creado_en, id"
        ),
        {"c": compra_id},
    )
    return [_intento(f) for f in filas]


async def rechazados_de_compras(
    sesion: AsyncSession, compra_ids: list[UUID], desde: datetime
) -> list[Row[Any]]:
    """Huella y hora de los intentos rechazados de esas compras resueltos despues de ``desde``."""
    filas = await sesion.execute(
        text(
            "SELECT huella_peticion, resuelto_en FROM intento_pago "
            "WHERE compra_id = ANY(CAST(:ids AS uuid[])) AND estado = 'rechazado' "
            "AND resuelto_en > :desde ORDER BY resuelto_en"
        ),
        {"ids": compra_ids, "desde": desde},
    )
    return list(filas.all())


async def resolver(
    sesion: AsyncSession,
    intento_id: UUID,
    *,
    estado: Literal["aprobado", "rechazado"],
    referencia_pasarela: str | None,
    motivo_rechazo: str | None,
    reintentable: bool | None,
    resuelto_por: ResueltoPor,
    ahora: datetime,
) -> bool:
    """``en_proceso → estado``. Falso si ya estaba resuelto (lo resolvio otro camino)."""
    resultado = await sesion.execute(
        text(
            "UPDATE intento_pago SET estado = :estado, "
            "referencia_pasarela = COALESCE(:ref, referencia_pasarela), "
            "motivo_rechazo = :motivo, reintentable = :reintentable, resuelto_por = :por, "
            "resuelto_en = :ahora WHERE id = :id AND estado = 'en_proceso'"
        ),
        {
            "id": intento_id,
            "estado": estado,
            "ref": referencia_pasarela,
            "motivo": motivo_rechazo,
            "reintentable": reintentable,
            "por": resuelto_por,
            "ahora": ahora,
        },
    )
    return bool(getattr(resultado, "rowcount", 0))


async def anotar_referencia(sesion: AsyncSession, intento_id: UUID, referencia: str) -> None:
    """Guarda la referencia de un cargo ``pendiente`` sin resolver el intento."""
    await sesion.execute(
        text(
            "UPDATE intento_pago SET referencia_pasarela = :ref "
            "WHERE id = :id AND estado = 'en_proceso' AND referencia_pasarela IS NULL"
        ),
        {"id": intento_id, "ref": referencia},
    )


async def en_proceso_antes_de(
    sesion: AsyncSession, limite_en: datetime, n: int
) -> list[IntentoPago]:
    """Paso A de E09 §5.7 (usa ``intento_pago_pendiente_idx``)."""
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM intento_pago "  # noqa: S608
            "WHERE estado = 'en_proceso' AND creado_en < :t ORDER BY creado_en LIMIT :n"
        ),
        {"t": limite_en, "n": n},
    )
    return [_intento(f) for f in filas]


async def medios_aprobados(sesion: AsyncSession, compra_ids: list[UUID]) -> dict[UUID, str]:
    filas = await sesion.execute(
        text(
            "SELECT compra_id, medio FROM intento_pago WHERE estado = 'aprobado' "
            "AND compra_id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": compra_ids},
    )
    return {f.compra_id: f.medio for f in filas}


async def totales_por_medio(sesion: AsyncSession, compra_ids: list[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT medio, count(*) AS compras, sum(monto_centimos) AS total_centimos "
            "FROM intento_pago WHERE estado = 'aprobado' "
            "AND compra_id = ANY(CAST(:ids AS uuid[])) GROUP BY medio ORDER BY medio"
        ),
        {"ids": compra_ids},
    )
    return list(filas)
