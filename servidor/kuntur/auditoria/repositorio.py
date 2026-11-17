"""SQL de ``auditoria`` y ``auditoria_ancla``: unico lugar que toca esas tablas."""

import json
from collections.abc import AsyncIterator, Mapping
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

CANDADO_AUDITORIA = 727001  # E09 §12
TAMANO_TRAMO = 1000


async def tomar_candado(sesion: AsyncSession) -> None:
    await sesion.execute(text("SELECT pg_advisory_xact_lock(:c)"), {"c": CANDADO_AUDITORIA})


async def ultimo(sesion: AsyncSession) -> tuple[int, bytes] | None:
    fila = (
        await sesion.execute(text("SELECT seq, hash FROM auditoria ORDER BY seq DESC LIMIT 1"))
    ).one_or_none()
    return None if fila is None else (int(fila.seq), bytes(fila.hash))


async def ultimo_antes(sesion: AsyncSession, limite: datetime) -> tuple[int, bytes] | None:
    """El registro de mayor ``seq`` ocurrido antes de ``limite`` (el cierre de un dia)."""
    fila = (
        await sesion.execute(
            text(
                "SELECT seq, hash FROM auditoria WHERE ocurrido_en < :limite "
                "ORDER BY seq DESC LIMIT 1"
            ),
            {"limite": limite},
        )
    ).one_or_none()
    return None if fila is None else (int(fila.seq), bytes(fila.hash))


async def insertar(
    sesion: AsyncSession,
    *,
    seq: int,
    ocurrido_en: datetime,
    actor_id: UUID | None,
    actor_rol: str,
    sede_id: UUID | None,
    accion: str,
    entidad: str,
    entidad_id: str,
    datos: Mapping[str, Any],
    hash_anterior: bytes,
    hash_: bytes,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO auditoria (seq, ocurrido_en, actor_id, actor_rol, sede_id, accion, "
            "entidad, entidad_id, datos, hash_anterior, hash) VALUES (:seq, :ocurrido_en, "
            ":actor_id, :actor_rol, :sede_id, :accion, :entidad, :entidad_id, "
            "CAST(:datos AS jsonb), :hash_anterior, :hash)"
        ),
        {
            "seq": seq,
            "ocurrido_en": ocurrido_en,
            "actor_id": actor_id,
            "actor_rol": actor_rol,
            "sede_id": sede_id,
            "accion": accion,
            "entidad": entidad,
            "entidad_id": entidad_id,
            "datos": json.dumps(datos, ensure_ascii=False),
            "hash_anterior": hash_anterior,
            "hash": hash_,
        },
    )


async def recorrer(sesion: AsyncSession) -> AsyncIterator[Row[Any]]:
    """Todos los registros por ``seq``, en tramos (sin cargar la tabla entera en memoria)."""
    desde = 0
    while True:
        filas = (
            await sesion.execute(
                text(
                    "SELECT seq, ocurrido_en, actor_id, actor_rol, sede_id, accion, entidad, "
                    "entidad_id, datos, hash_anterior, hash FROM auditoria "
                    "WHERE seq > :desde ORDER BY seq LIMIT :n"
                ),
                {"desde": desde, "n": TAMANO_TRAMO},
            )
        ).all()
        if not filas:
            return
        for fila in filas:
            yield fila
        desde = int(filas[-1].seq)


async def anclas(sesion: AsyncSession) -> list[Row[Any]]:
    return list(
        (
            await sesion.execute(
                text("SELECT fecha, seq_hasta, hash FROM auditoria_ancla ORDER BY seq_hasta")
            )
        ).all()
    )


async def hash_de(sesion: AsyncSession, seq: int) -> bytes | None:
    valor = (
        await sesion.execute(text("SELECT hash FROM auditoria WHERE seq = :s"), {"s": seq})
    ).scalar_one_or_none()
    return None if valor is None else bytes(valor)


async def guardar_ancla(
    sesion: AsyncSession,
    fecha: date,
    seq_hasta: int,
    hash_: bytes,
    publicada_en: datetime | None = None,
) -> bool:
    """Idempotente: si ya hay ancla para esa fecha no se toca (la tabla no admite UPDATE)."""
    resultado = await sesion.execute(
        text(
            "INSERT INTO auditoria_ancla (fecha, seq_hasta, hash, publicada_en) "
            "VALUES (:f, :s, :h, :p) ON CONFLICT (fecha) DO NOTHING RETURNING fecha"
        ),
        {"f": fecha, "s": seq_hasta, "h": hash_, "p": publicada_en},
    )
    return resultado.scalar_one_or_none() is not None


async def contar(sesion: AsyncSession) -> int:
    return int((await sesion.execute(text("SELECT count(*) FROM auditoria"))).scalar_one())


async def consultar(
    sesion: AsyncSession,
    *,
    entidad: str | None,
    accion: str | None,
    actor_id: UUID | None,
    desde: datetime | None,
    hasta: datetime | None,
    antes_de_seq: int | None,
    limite: int,
) -> list[Row[Any]]:
    """Del mas reciente al mas antiguo; ``antes_de_seq`` es el cursor (``seq`` es unico y no
    cambia, asi que paginar por el no repite ni pierde registros)."""
    condiciones = ["TRUE"]
    valores: dict[str, Any] = {"n": limite}
    for campo, valor in (("entidad", entidad), ("accion", accion), ("actor_id", actor_id)):
        if valor is not None:
            condiciones.append(f"{campo} = :{campo}")
            valores[campo] = valor
    if desde is not None:
        condiciones.append("ocurrido_en >= :desde")
        valores["desde"] = desde
    if hasta is not None:
        condiciones.append("ocurrido_en < :hasta")
        valores["hasta"] = hasta
    if antes_de_seq is not None:
        condiciones.append("seq < :antes")
        valores["antes"] = antes_de_seq
    return list(
        (
            await sesion.execute(
                text(
                    "SELECT seq, ocurrido_en, actor_id, actor_rol, sede_id, accion, entidad, "  # noqa: S608
                    f"entidad_id, datos, hash FROM auditoria WHERE {' AND '.join(condiciones)} "
                    "ORDER BY seq DESC LIMIT :n"
                ),
                valores,
            )
        ).all()
    )
