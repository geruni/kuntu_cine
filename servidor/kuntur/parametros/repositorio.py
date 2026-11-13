"""SQL de ``parametro``."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.parametros.dominio import Parametro


def _a_parametro(fila: Row[Any]) -> Parametro:
    return Parametro(
        clave=fila.clave,
        valor=int(fila.valor),
        minimo=fila.minimo,
        maximo=fila.maximo,
        descripcion=fila.descripcion,
    )


async def todos(sesion: AsyncSession) -> list[Parametro]:
    filas = await sesion.execute(
        text("SELECT clave, valor, minimo, maximo, descripcion FROM parametro ORDER BY clave")
    )
    return [_a_parametro(f) for f in filas]


async def bloquear(sesion: AsyncSession, clave: str) -> Parametro | None:
    fila = (
        await sesion.execute(
            text(
                "SELECT clave, valor, minimo, maximo, descripcion FROM parametro "
                "WHERE clave = :c FOR UPDATE"
            ),
            {"c": clave},
        )
    ).one_or_none()
    return None if fila is None else _a_parametro(fila)


async def actualizar(
    sesion: AsyncSession, clave: str, valor: int, actor_id: UUID | None, ahora: datetime
) -> None:
    await sesion.execute(
        text(
            "UPDATE parametro SET valor = CAST(:v AS jsonb), actualizado_por = :a, "
            "actualizado_en = :ahora WHERE clave = :c"
        ),
        {"c": clave, "v": json.dumps(valor), "a": actor_id, "ahora": ahora},
    )
