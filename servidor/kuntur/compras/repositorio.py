"""SQL de ``compra`` y ``compra_item`` (E06 §7).

Las transiciones son las de E05 §2.3 y se escriben como ``UPDATE … WHERE estado = <origen>``:
si dos caminos llegan a la vez, solo uno cambia la fila.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNAS = (
    "id, codigo, canal, origen, cuenta_id, turno_caja_id, funcion_id, apartado_id, "
    "entrada_regularizada_id, oferta_reventa_id, estado, total_centimos, comprobante_tipo, "
    "receptor_doc_tipo, "
    "vence_en, rechazos, motivo_fin, "
    "creado_en, cobrada_en, completada_en, finalizada_en"
)


class CodigoRepetido(Exception):
    pass


class ApartadoConCompra(Exception):
    pass


async def insertar(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    """Lanza ``ApartadoConCompra`` (``compra.apartado_id`` es ``UNIQUE``) o ``CodigoRepetido``. El
    punto de guardado deja usable la transaccion de quien llama."""
    try:
        async with sesion.begin_nested():
            await sesion.execute(
                text(
                    "INSERT INTO compra (id, codigo, canal, origen, cuenta_id, turno_caja_id, "
                    "funcion_id, apartado_id, entrada_regularizada_id, oferta_reventa_id, estado, "
                    "total_centimos, comprobante_tipo, receptor_doc_tipo, receptor_doc_cifrado, "
                    "receptor_nombre, correo_entrega, vence_en, creado_en) VALUES (:id, :codigo, "
                    ":canal, :origen, :cuenta_id, :turno_caja_id, :funcion_id, :apartado_id, "
                    ":entrada_regularizada_id, :oferta_reventa_id, 'iniciada', :total_centimos, "
                    ":comprobante_tipo, "
                    ":receptor_doc_tipo, :receptor_doc_cifrado, :receptor_nombre, "
                    ":correo_entrega, :vence_en, :creado_en)"
                ),
                {
                    "origen": "venta",
                    "turno_caja_id": None,
                    "entrada_regularizada_id": None,
                    "oferta_reventa_id": None,
                    **datos,
                },
            )
    except IntegrityError as exc:
        texto = str(exc.orig)
        if "apartado_id" in texto:
            raise ApartadoConCompra from exc
        if "codigo" in texto:
            raise CodigoRepetido from exc
        raise


async def insertar_items(sesion: AsyncSession, filas: list[dict[str, Any]]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO compra_item (id, compra_id, asiento_id, tipo_entrada, precio_centimos, "
            "precio_adulto_centimos, detalle_precio) VALUES (:id, :compra_id, :asiento_id, "
            ":tipo_entrada, :precio_centimos, :precio_adulto_centimos, "
            "CAST(:detalle_precio AS jsonb))"
        ),
        filas,
    )


async def obtener(
    sesion: AsyncSession, compra_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM compra WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": compra_id},
        )
    ).one_or_none()


async def de_apartado(
    sesion: AsyncSession, apartado_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM compra WHERE apartado_id = :a{sufijo}"),  # noqa: S608
            {"a": apartado_id},
        )
    ).one_or_none()


async def receptor(sesion: AsyncSession, compra_id: UUID) -> Row[Any] | None:
    """El receptor del comprobante (``receptor_doc_cifrado`` sigue cifrado)."""
    return (
        await sesion.execute(
            text(
                "SELECT receptor_doc_tipo, receptor_doc_cifrado, receptor_nombre "
                "FROM compra WHERE id = :id"
            ),
            {"id": compra_id},
        )
    ).one_or_none()


async def items(sesion: AsyncSession, compra_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, asiento_id, tipo_entrada, precio_centimos, precio_adulto_centimos "
            "FROM compra_item WHERE compra_id = :c ORDER BY asiento_id"
        ),
        {"c": compra_id},
    )
    return list(filas)


async def pasar(
    sesion: AsyncSession,
    compra_id: UUID,
    origen: str,
    destino: str,
    ahora: datetime,
    *,
    motivo_fin: str | None = None,
) -> bool:
    """``origen → destino`` con las marcas de E06 §7. Falso si la compra ya no estaba en
    ``origen``."""
    marcas = {
        "cobrada": ", cobrada_en = :ahora",
        "completada": ", completada_en = :ahora, finalizada_en = :ahora",
        "fallida": ", finalizada_en = :ahora",
        "expirada": ", finalizada_en = :ahora",
        "reembolsada": ", finalizada_en = :ahora",
        "reembolsando": "",
    }[destino]
    r = await sesion.execute(
        text(
            "UPDATE compra SET estado = :destino, "  # noqa: S608
            f"motivo_fin = COALESCE(:motivo, motivo_fin){marcas} "
            "WHERE id = :id AND estado = :origen"
        ),
        {
            "id": compra_id,
            "origen": origen,
            "destino": destino,
            "ahora": ahora,
            "motivo": motivo_fin,
        },
    )
    return bool(getattr(r, "rowcount", 0))


async def sumar_rechazo(sesion: AsyncSession, compra_id: UUID) -> int:
    return int(
        (
            await sesion.execute(
                text("UPDATE compra SET rechazos = rechazos + 1 WHERE id = :id RETURNING rechazos"),
                {"id": compra_id},
            )
        ).scalar_one()
    )


async def de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, limite: int, antes_de: tuple[datetime, UUID] | None
) -> list[Row[Any]]:
    condicion = "" if antes_de is None else " AND (creado_en, id) < (:t, :i)"
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM compra WHERE cuenta_id = :c{condicion} "  # noqa: S608
            "ORDER BY creado_en DESC, id DESC LIMIT :n"
        ),
        {
            "c": cuenta_id,
            "n": limite,
            "t": None if antes_de is None else antes_de[0],
            "i": None if antes_de is None else antes_de[1],
        },
    )
    return list(filas)


async def codigos(sesion: AsyncSession, compra_ids: Sequence[UUID]) -> dict[UUID, str]:
    filas = await sesion.execute(
        text("SELECT id, codigo FROM compra WHERE id = ANY(CAST(:ids AS uuid[]))"),
        {"ids": list(compra_ids)},
    )
    return {f.id: f.codigo for f in filas}


async def cobradas_antes_de(sesion: AsyncSession, limite_en: datetime, n: int) -> list[UUID]:
    """Paso B de E09 §5.7: compras ``cobrada`` atascadas (usa ``compra_pendiente_idx``)."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM compra WHERE estado = 'cobrada' AND cobrada_en < :t "
            "ORDER BY cobrada_en LIMIT :n"
        ),
        {"t": limite_en, "n": n},
    )
    return list(filas.scalars())


async def para_cuadre(sesion: AsyncSession, intento_ids: Sequence[UUID]) -> dict[UUID, Row[Any]]:
    """Por intento de pago: el estado de su compra, cuantos items tiene, cuantas entradas vivas
    (emitidas y no anuladas) y cuantas anuladas por reembolso, cancelacion o reventa (V03 §5.2
    punto 2: la de un vendedor se anula al venderse y su pago es un reembolso parcial)."""
    filas = await sesion.execute(
        text(
            "SELECT i.id AS intento_id, c.id AS compra_id, c.estado, c.total_centimos, "
            "(SELECT count(*) FROM compra_item ci WHERE ci.compra_id = c.id) AS items, "
            "(SELECT count(*) FROM entrada e WHERE e.compra_id = c.id "
            " AND e.estado IN ('vigente','en_reventa','usada','vencida')) AS vivas, "
            "(SELECT count(*) FROM entrada e WHERE e.compra_id = c.id AND e.estado = 'anulada' "
            " AND e.motivo_anulacion IN ('reembolso','funcion_cancelada','revendida')) AS anuladas "
            "FROM intento_pago i JOIN compra c ON c.id = i.compra_id "
            "WHERE i.id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": list(intento_ids)},
    )
    return {f.intento_id: f for f in filas}


async def por_codigo(sesion: AsyncSession, codigo: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM compra WHERE codigo = :c"),  # noqa: S608
            {"c": codigo},
        )
    ).one_or_none()


async def item(sesion: AsyncSession, item_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT id, compra_id, asiento_id, tipo_entrada, precio_centimos, "
                "precio_adulto_centimos FROM compra_item WHERE id = :id"
            ),
            {"id": item_id},
        )
    ).one_or_none()


async def correo_entrega(sesion: AsyncSession, compra_id: UUID) -> str | None:
    """Solo para encolar el correo de una compra de taquilla (E08 §2 regla 1). Nunca se registra."""
    valor = (
        await sesion.execute(
            text("SELECT correo_entrega FROM compra WHERE id = :id"), {"id": compra_id}
        )
    ).scalar_one_or_none()
    return None if valor is None else str(valor)


async def regularizacion_abierta(sesion: AsyncSession, entrada_id: UUID) -> bool:
    """Ya hay una regularizacion de esa entrada en curso (``iniciada`` o ``cobrada``)."""
    return (
        await sesion.execute(
            text(
                "SELECT 1 FROM compra WHERE entrada_regularizada_id = :e "
                "AND estado IN ('iniciada','cobrada') LIMIT 1"
            ),
            {"e": entrada_id},
        )
    ).first() is not None


async def sin_apartado_vencidas(sesion: AsyncSession, ahora: datetime, n: int) -> list[UUID]:
    """E09 §4.3: las compras de regularizacion o de reventa ``iniciada`` con ``vence_en <= ahora``
    (no tienen apartado que las expire)."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM compra WHERE origen IN ('regularizacion','reventa') "
            "AND estado = 'iniciada' "
            "AND vence_en <= :ahora ORDER BY vence_en LIMIT :n"
        ),
        {"ahora": ahora, "n": n},
    )
    return list(filas.scalars())


async def candado_cuenta_pelicula(sesion: AsyncSession, cuenta_id: UUID, pelicula_id: UUID) -> None:
    """Candado de transaccion por (cuenta, pelicula): limite por cuenta en preventa (E09 §3)."""
    await sesion.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:c))"),
        {"c": f"preventa_cuenta:{cuenta_id}:{pelicula_id}"},
    )
