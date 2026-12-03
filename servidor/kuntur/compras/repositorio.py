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

from kuntur.plataforma import metricas
from kuntur.plataforma.bd import al_confirmar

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
    etiquetas = {
        "estado": "iniciada",
        "canal": str(datos["canal"]),
        "origen": str(datos.get("origen", "venta")),
    }

    async def contar() -> None:
        metricas.m().compras.add(1, etiquetas)

    al_confirmar(sesion, contar)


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
            "WHERE id = :id AND estado = :origen RETURNING canal, origen AS origen_compra"
        ),
        {
            "id": compra_id,
            "origen": origen,
            "destino": destino,
            "ahora": ahora,
            "motivo": motivo_fin,
        },
    )
    fila = r.one_or_none()
    if fila is None:
        return False
    etiquetas = {"estado": destino, "canal": fila.canal, "origen": fila.origen_compra}

    async def contar() -> None:
        metricas.m().compras.add(1, etiquetas)

    # Despues del COMMIT: una transaccion revertida no cuenta (E11 §6.2).
    al_confirmar(sesion, contar)
    return True


async def atascadas(sesion: AsyncSession, antes_de: datetime) -> dict[str, int]:
    """``kc_compras_atascadas`` (E11 §6.2): ``iniciada`` cuyo apartado vencio y ``cobrada`` sin
    emitir, ambas hace mas de lo que dice ``antes_de``. Usa ``compra_pendiente_idx``."""
    filas = await sesion.execute(
        text(
            "SELECT estado, count(*) AS n FROM compra WHERE "
            "(estado = 'iniciada' AND vence_en < :t) OR (estado = 'cobrada' AND cobrada_en < :t) "
            "GROUP BY estado"
        ),
        {"t": antes_de},
    )
    return {f.estado: int(f.n) for f in filas}


async def sumar_rechazo(sesion: AsyncSession, compra_id: UUID) -> int:
    return int(
        (
            await sesion.execute(
                text("UPDATE compra SET rechazos = rechazos + 1 WHERE id = :id RETURNING rechazos"),
                {"id": compra_id},
            )
        ).scalar_one()
    )


async def con_rechazos_de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, creadas_desde: datetime
) -> list[UUID]:
    filas = await sesion.execute(
        text("SELECT id FROM compra WHERE cuenta_id = :c AND rechazos > 0 AND creado_en > :desde"),
        {"c": cuenta_id, "desde": creadas_desde},
    )
    return list(filas.scalars())


async def completadas_desde(sesion: AsyncSession, cuenta_id: UUID, desde: datetime) -> int:
    """Compras que pasaron a ``completada`` despues de ``desde`` (aunque luego se reembolsaran)."""
    return int(
        (
            await sesion.execute(
                text("SELECT count(*) FROM compra WHERE cuenta_id = :c AND completada_en > :desde"),
                {"c": cuenta_id, "desde": desde},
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


# --- cancelacion de una funcion (E09 §8, T-041) -------------------------------------------

_OPCION = (
    "o.id, o.compra_id, o.funcion_id, o.funcion_sugerida_id, o.estado, o.monto_centimos, "
    "o.entradas, o.funcion_destino_id, o.vence_en, o.resuelta_en"
)


async def contar_completadas(sesion: AsyncSession, compra_ids: Sequence[UUID]) -> int:
    """Las que reciben opcion (E09 §8 (b)): ``completada`` y que no son regularizaciones."""
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM compra WHERE id = ANY(:ids) AND estado = 'completada' "
                    "AND origen <> 'regularizacion'"
                ),
                {"ids": list(compra_ids)},
            )
        ).scalar_one()
    )


async def iniciadas_sin_apartado_de_funcion(sesion: AsyncSession, funcion_id: UUID) -> list[UUID]:
    """Regularizaciones y compras de reventa ``iniciada`` de la funcion (las de venta tienen
    apartado y se tratan con el)."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM compra WHERE funcion_id = :f AND estado = 'iniciada' "
            "AND apartado_id IS NULL ORDER BY id"
        ),
        {"f": funcion_id},
    )
    return list(filas.scalars())


async def regularizaciones_completadas(
    sesion: AsyncSession, entrada_ids: Sequence[UUID]
) -> list[UUID]:
    """E09 §8 (c): las regularizaciones ``completada`` de esas entradas."""
    if not entrada_ids:
        return []
    filas = await sesion.execute(
        text(
            "SELECT id FROM compra WHERE origen = 'regularizacion' AND estado = 'completada' "
            "AND entrada_regularizada_id = ANY(:ids) ORDER BY id"
        ),
        {"ids": list(entrada_ids)},
    )
    return list(filas.scalars())


async def insertar_opcion(sesion: AsyncSession, datos: dict[str, Any]) -> bool:
    """``UNIQUE (compra_id, funcion_id)``: la segunda entrega del evento no crea otra (CB-61)."""
    fila = (
        await sesion.execute(
            text(
                "INSERT INTO opcion_cancelacion (id, compra_id, funcion_id, funcion_sugerida_id, "
                "estado, monto_centimos, entradas, vence_en) VALUES (:id, :compra_id, "
                ":funcion_id, :funcion_sugerida_id, 'pendiente', :monto_centimos, "
                "CAST(:entradas AS uuid[]), :vence_en) "
                "ON CONFLICT (compra_id, funcion_id) DO NOTHING RETURNING id"
            ),
            datos,
        )
    ).one_or_none()
    return fila is not None


async def opcion(
    sesion: AsyncSession, opcion_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_OPCION} FROM opcion_cancelacion o WHERE o.id = :id{sufijo}"),  # noqa: S608
            {"id": opcion_id},
        )
    ).one_or_none()


async def opcion_de(sesion: AsyncSession, compra_id: UUID, funcion_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_OPCION} FROM opcion_cancelacion o "  # noqa: S608
                "WHERE o.compra_id = :c AND o.funcion_id = :f"
            ),
            {"c": compra_id, "f": funcion_id},
        )
    ).one_or_none()


async def opciones_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_OPCION}, c.codigo AS compra_codigo FROM opcion_cancelacion o "  # noqa: S608
            "JOIN compra c ON c.id = o.compra_id WHERE c.cuenta_id = :c "
            "ORDER BY o.vence_en DESC, o.id DESC"
        ),
        {"c": cuenta_id},
    )
    return list(filas)


async def pasar_opcion(
    sesion: AsyncSession,
    opcion_id: UUID,
    destino: str,
    ahora: datetime,
    *,
    funcion_destino_id: UUID | None = None,
) -> bool:
    """``pendiente → destino``. Falso si ya no estaba ``pendiente`` (otra eleccion o el trabajo)."""
    r = await sesion.execute(
        text(
            "UPDATE opcion_cancelacion SET estado = :destino, resuelta_en = :ahora, "
            "funcion_destino_id = :fd WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": opcion_id, "destino": destino, "ahora": ahora, "fd": funcion_destino_id},
    )
    return bool(getattr(r, "rowcount", 0))


async def opciones_vencidas(sesion: AsyncSession, ahora: datetime, n: int) -> list[UUID]:
    """Usa ``opcion_cancelacion_vence_idx``."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM opcion_cancelacion WHERE estado = 'pendiente' AND vence_en <= :ahora "
            "ORDER BY vence_en, id LIMIT :n"
        ),
        {"ahora": ahora, "n": n},
    )
    return list(filas.scalars())


async def funciones_con_opcion_pendiente(
    sesion: AsyncSession, cuenta_id: UUID, ahora: datetime
) -> list[UUID]:
    """Las funciones canceladas en que la cuenta todavia puede elegir (pendiente y en plazo)."""
    filas = await sesion.execute(
        text(
            "SELECT DISTINCT o.funcion_id FROM opcion_cancelacion o JOIN compra c "
            "ON c.id = o.compra_id WHERE c.cuenta_id = :c AND o.estado = 'pendiente' "
            "AND o.vence_en > :ahora"
        ),
        {"c": cuenta_id, "ahora": ahora},
    )
    return list(filas.scalars())


async def ventas_entre(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None
) -> list[Row[Any]]:
    """Compras que llegaron a ``completada`` con ``completada_en`` en ``[desde, hasta)`` (aunque
    despues se reembolsaran: el reembolso va en su propio reporte), con su cantidad de items."""
    filas = await sesion.execute(
        text(
            "SELECT c.id, c.codigo, c.canal, c.origen, c.estado, c.funcion_id, c.total_centimos, "
            "c.comprobante_tipo, c.receptor_nombre, c.completada_en, "
            "(SELECT count(*) FROM compra_item i WHERE i.compra_id = c.id) AS items "
            "FROM compra c WHERE c.completada_en IS NOT NULL "
            "AND (CAST(:desde AS timestamptz) IS NULL OR c.completada_en >= :desde) "
            "AND (CAST(:hasta AS timestamptz) IS NULL OR c.completada_en < :hasta) "
            "ORDER BY c.completada_en, c.id"
        ),
        {"desde": desde, "hasta": hasta},
    )
    return list(filas)


# --- panel de gerencia (T-050, E07 §14) -----------------------------------------------------

# Las ventas del panel son las mismas que las de ``ventas.csv``: compras que llegaron a
# ``completada`` con ``completada_en`` en ``[desde, hasta)``, aunque despues se reembolsaran.
_VENTAS_PANEL = (
    "FROM compra c WHERE c.completada_en IS NOT NULL "
    "AND (CAST(:desde AS timestamptz) IS NULL OR c.completada_en >= :desde) "
    "AND (CAST(:hasta AS timestamptz) IS NULL OR c.completada_en < :hasta) "
    "AND (CAST(:fids AS uuid[]) IS NULL OR c.funcion_id = ANY(CAST(:fids AS uuid[])))"
)


def _filtro_panel(
    desde: datetime | None, hasta: datetime | None, funcion_ids: Sequence[UUID] | None
) -> dict[str, Any]:
    return {
        "desde": desde,
        "hasta": hasta,
        "fids": None if funcion_ids is None else list(funcion_ids),
    }


async def ventas_por_dia(
    sesion: AsyncSession,
    desde: datetime | None,
    hasta: datetime | None,
    funcion_ids: Sequence[UUID] | None,
    zona: str,
) -> list[Row[Any]]:
    """Por dia de ``zona`` de ``completada_en``: compras, entradas y total (centimos)."""
    filas = await sesion.execute(
        text(
            "SELECT v.fecha, count(*) AS compras, sum(v.items) AS entradas, "  # noqa: S608
            "sum(v.total_centimos) AS total_centimos FROM ("
            "SELECT (c.completada_en AT TIME ZONE :zona)::date AS fecha, c.total_centimos, "
            "(SELECT count(*) FROM compra_item i WHERE i.compra_id = c.id) AS items "
            f"{_VENTAS_PANEL}) v GROUP BY v.fecha ORDER BY v.fecha"
        ),
        {**_filtro_panel(desde, hasta, funcion_ids), "zona": zona},
    )
    return list(filas)


async def ventas_por_tipo(
    sesion: AsyncSession,
    desde: datetime | None,
    hasta: datetime | None,
    funcion_ids: Sequence[UUID] | None,
) -> list[Row[Any]]:
    """Por ``tipo_entrada`` de los items vendidos: entradas y total (centimos)."""
    filas = await sesion.execute(
        text(
            "SELECT i.tipo_entrada, count(*) AS entradas, sum(i.precio_centimos) AS total_centimos "  # noqa: S608
            f"FROM compra_item i WHERE i.compra_id IN (SELECT c.id {_VENTAS_PANEL}) "
            "GROUP BY i.tipo_entrada ORDER BY i.tipo_entrada"
        ),
        _filtro_panel(desde, hasta, funcion_ids),
    )
    return list(filas)


async def ids_de_ventas(
    sesion: AsyncSession,
    desde: datetime | None,
    hasta: datetime | None,
    funcion_ids: Sequence[UUID] | None,
) -> list[UUID]:
    filas = await sesion.execute(
        text(f"SELECT c.id {_VENTAS_PANEL}"),
        _filtro_panel(desde, hasta, funcion_ids),
    )
    return [f.id for f in filas]


async def codigos_y_funciones(
    sesion: AsyncSession, compra_ids: Sequence[UUID]
) -> dict[UUID, Row[Any]]:
    filas = await sesion.execute(
        text("SELECT id, codigo, funcion_id FROM compra WHERE id = ANY(CAST(:ids AS uuid[]))"),
        {"ids": list(compra_ids)},
    )
    return {f.id: f for f in filas}


# --- derechos del titular (T-048, E10 §7.2) ----------------------------------------------


async def todas_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    """Todas las compras de la cuenta, con sus datos personales (``GET /yo/datos``)."""
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS}, receptor_doc_cifrado, receptor_nombre, "  # noqa: S608
            "correo_entrega::text AS correo_entrega FROM compra WHERE cuenta_id = :c "
            "ORDER BY creado_en, id"
        ),
        {"c": cuenta_id},
    )
    return list(filas)


async def ids_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[UUID]:
    filas = await sesion.execute(
        text("SELECT id FROM compra WHERE cuenta_id = :c ORDER BY id"), {"c": cuenta_id}
    )
    return list(filas.scalars())


async def en_curso_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> bool:
    """Una compra que todavia puede cobrarse, emitir entradas o devolver dinero."""
    return bool(
        (
            await sesion.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM compra WHERE cuenta_id = :c "
                    "AND estado IN ('iniciada','cobrada','reembolsando'))"
                ),
                {"c": cuenta_id},
            )
        ).scalar_one()
    )


async def opcion_pendiente_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> bool:
    return bool(
        (
            await sesion.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM opcion_cancelacion o "
                    "JOIN compra c ON c.id = o.compra_id "
                    "WHERE c.cuenta_id = :c AND o.estado = 'pendiente')"
                ),
                {"c": cuenta_id},
            )
        ).scalar_one()
    )


async def limpiar_personales_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> int:
    """E10 §7.2: la compra se conserva sin el documento, el nombre del receptor ni el correo.
    Bloquea las compras en orden de ``id`` (primero del orden de CLAUDE.md)."""
    r = await sesion.execute(
        text(
            "WITH objetivo AS (SELECT id FROM compra WHERE cuenta_id = :c "
            "  AND (receptor_doc_cifrado IS NOT NULL OR receptor_nombre IS NOT NULL "
            "       OR correo_entrega IS NOT NULL) ORDER BY id FOR UPDATE) "
            "UPDATE compra SET receptor_doc_cifrado = NULL, receptor_nombre = NULL, "
            "correo_entrega = NULL FROM objetivo WHERE compra.id = objetivo.id"
        ),
        {"c": cuenta_id},
    )
    return int(getattr(r, "rowcount", 0) or 0)
