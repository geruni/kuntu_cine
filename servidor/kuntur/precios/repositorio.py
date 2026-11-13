"""SQL de ``precios`` (E06 §4). Unico lugar que toca ``tipo_entrada``, ``version_precios``,
``precio_base`` y ``regla_precio``."""

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

# --- tipos de entrada ---------------------------------------------------------------------

_TIPO = (
    "codigo, abreviatura, nombre, descuento_pct, requiere_documento, documento_texto, "
    "revendible, activo"
)


async def tipos(sesion: AsyncSession) -> list[Row[Any]]:
    return list(await sesion.execute(text(f"SELECT {_TIPO} FROM tipo_entrada ORDER BY codigo")))  # noqa: S608


async def tipo(sesion: AsyncSession, codigo: str, *, bloquear: bool = False) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_TIPO} FROM tipo_entrada WHERE codigo = :c{sufijo}"),  # noqa: S608
            {"c": codigo},
        )
    ).one_or_none()


async def tipo_repetido(sesion: AsyncSession, codigo: str, abreviatura: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT codigo, abreviatura FROM tipo_entrada WHERE codigo = :c OR abreviatura = :a"
            ),
            {"c": codigo, "a": abreviatura},
        )
    ).first()


async def insertar_tipo(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            f"INSERT INTO tipo_entrada ({_TIPO}) VALUES (:codigo, :abreviatura, :nombre, "  # noqa: S608
            ":descuento_pct, :requiere_documento, :documento_texto, :revendible, :activo) "
            "ON CONFLICT DO NOTHING"
        ),
        datos,
    )


async def actualizar_tipo(sesion: AsyncSession, codigo: str, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "UPDATE tipo_entrada SET nombre = :nombre, descuento_pct = :descuento_pct, "
            "requiere_documento = :requiere_documento, documento_texto = :documento_texto, "
            "activo = :activo WHERE codigo = :codigo"
        ),
        {**datos, "codigo": codigo},
    )


# --- versiones ----------------------------------------------------------------------------

_VERSION = (
    "id, numero, estado, tope_descuento_pct, vigente_desde, vigente_hasta, basada_en_id, "
    "creado_por, aprobado_por, nota, creado_en"
)


async def version(
    sesion: AsyncSession, version_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_VERSION} FROM version_precios WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": version_id},
        )
    ).one_or_none()


async def version_por_numero(sesion: AsyncSession, numero: int) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_VERSION} FROM version_precios WHERE numero = :n"),  # noqa: S608
            {"n": numero},
        )
    ).one_or_none()


async def versiones(sesion: AsyncSession) -> list[Row[Any]]:
    return list(
        await sesion.execute(text(f"SELECT {_VERSION} FROM version_precios ORDER BY numero DESC"))  # noqa: S608
    )


async def vigente_id(sesion: AsyncSession, momento: datetime) -> UUID | None:
    """E06 §4: la aprobada con mayor ``vigente_desde ≤ t`` y sin fin o con fin posterior a ``t``."""
    valor: UUID | None = (
        await sesion.execute(
            text(
                "SELECT id FROM version_precios WHERE estado = 'aprobada' "
                "AND vigente_desde <= :t AND (vigente_hasta IS NULL OR vigente_hasta > :t) "
                "ORDER BY vigente_desde DESC, numero DESC LIMIT 1"
            ),
            {"t": momento},
        )
    ).scalar_one_or_none()
    return valor


async def aprobadas_desde(sesion: AsyncSession, momento: datetime) -> list[UUID]:
    """Aprobadas que rigen en ``momento`` o despues."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM version_precios WHERE estado = 'aprobada' "
            "AND (vigente_hasta IS NULL OR vigente_hasta > :t)"
        ),
        {"t": momento},
    )
    return list(filas.scalars())


async def siguiente_numero(sesion: AsyncSession) -> int:
    # El candado serializa la numeracion (numero es UNIQUE): dura hasta el fin de la transaccion.
    await sesion.execute(text("SELECT pg_advisory_xact_lock(hashtext('version_precios.numero'))"))
    valor = (
        await sesion.execute(text("SELECT coalesce(max(numero), 0) + 1 FROM version_precios"))
    ).scalar_one()
    return int(valor)


async def insertar_version(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO version_precios (id, numero, estado, tope_descuento_pct, vigente_desde, "
            "vigente_hasta, basada_en_id, creado_por, aprobado_por, nota, creado_en) VALUES "
            "(:id, :numero, :estado, :tope_descuento_pct, :vigente_desde, :vigente_hasta, "
            ":basada_en_id, :creado_por, :aprobado_por, :nota, :creado_en)"
        ),
        datos,
    )


async def guardar_cabecera(
    sesion: AsyncSession, version_id: UUID, *, nota: str, tope_descuento_pct: Any
) -> bool:
    """Solo un borrador o una rechazada se editan; una rechazada vuelve a borrador (E05 §3)."""
    r = await sesion.execute(
        text(
            "UPDATE version_precios SET nota = :nota, tope_descuento_pct = :tope, "
            "estado = 'borrador', vigente_desde = NULL, vigente_hasta = NULL "
            "WHERE id = :id AND estado IN ('borrador','rechazada')"
        ),
        {"id": version_id, "nota": nota, "tope": tope_descuento_pct},
    )
    return bool(getattr(r, "rowcount", 0))


async def cambiar_estado(
    sesion: AsyncSession,
    version_id: UUID,
    *,
    origen: str,
    destino: str,
    vigente_desde: datetime | None,
    vigente_hasta: datetime | None,
    aprobado_por: UUID | None = None,
) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE version_precios SET estado = :destino, vigente_desde = :desde, "
            "vigente_hasta = :hasta, aprobado_por = :apr "
            "WHERE id = :id AND estado = :origen"
        ),
        {
            "id": version_id,
            "origen": origen,
            "destino": destino,
            "desde": vigente_desde,
            "hasta": vigente_hasta,
            "apr": aprobado_por,
        },
    )
    return bool(getattr(r, "rowcount", 0))


async def precios_base(sesion: AsyncSession, version_ids: Sequence[UUID]) -> list[Row[Any]]:
    return list(
        await sesion.execute(
            text(
                "SELECT version_id, sede_id, formato, clase_precio, monto_centimos, "
                "piso_centimos, techo_centimos FROM precio_base WHERE version_id = ANY(:ids) "
                "ORDER BY sede_id, formato, clase_precio"
            ),
            {"ids": list(version_ids)},
        )
    )


async def reglas(sesion: AsyncSession, version_ids: Sequence[UUID]) -> list[Row[Any]]:
    return list(
        await sesion.execute(
            text(
                "SELECT version_id, id, nombre, prioridad, ajuste_pct, condiciones, activa "
                "FROM regla_precio WHERE version_id = ANY(:ids) ORDER BY prioridad, id"
            ),
            {"ids": list(version_ids)},
        )
    )


async def reemplazar_contenido(
    sesion: AsyncSession,
    version_id: UUID,
    precios: Sequence[dict[str, Any]],
    reglas_: Sequence[dict[str, Any]],
) -> None:
    await sesion.execute(text("DELETE FROM precio_base WHERE version_id = :v"), {"v": version_id})
    await sesion.execute(text("DELETE FROM regla_precio WHERE version_id = :v"), {"v": version_id})
    if precios:
        await sesion.execute(
            text(
                "INSERT INTO precio_base (version_id, sede_id, formato, clase_precio, "
                "monto_centimos, piso_centimos, techo_centimos) VALUES (:version_id, :sede_id, "
                ":formato, :clase_precio, :monto_centimos, :piso_centimos, :techo_centimos)"
            ),
            [{**p, "version_id": version_id} for p in precios],
        )
    if reglas_:
        await sesion.execute(
            text(
                "INSERT INTO regla_precio (id, version_id, nombre, prioridad, ajuste_pct, "
                "condiciones, activa) VALUES (:id, :version_id, :nombre, :prioridad, :ajuste_pct, "
                "CAST(:condiciones AS jsonb), :activa)"
            ),
            [
                {**r, "version_id": version_id, "condiciones": json.dumps(r["condiciones"])}
                for r in reglas_
            ],
        )
