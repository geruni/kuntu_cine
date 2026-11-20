"""SQL de ``entradas``: ``llave_firma`` y ``entrada`` (E06 §8). Solo tablas propias: lo que hace
falta de la funcion se pide a la fachada de ``catalogo``."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

# --- llave_firma ------------------------------------------------------------------------


async def llave_activa(sesion: AsyncSession) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT kid, clave_publica, clave_privada_cifrada FROM llave_firma "
                "WHERE estado = 'activa'"
            )
        )
    ).one_or_none()


async def llave(sesion: AsyncSession, kid: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT kid, estado, clave_publica, clave_privada_cifrada FROM llave_firma "
                "WHERE kid = :kid"
            ),
            {"kid": kid},
        )
    ).one_or_none()


async def llaves_publicas(sesion: AsyncSession) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT kid, algoritmo, clave_publica FROM llave_firma "
            "WHERE estado IN ('activa','solo_verificacion') ORDER BY creada_en, kid"
        )
    )
    return list(filas)


async def kids(sesion: AsyncSession) -> list[str]:
    return list((await sesion.execute(text("SELECT kid FROM llave_firma"))).scalars())


async def insertar_llave_si_no_hay_activa(
    sesion: AsyncSession, kid: str, publica: bytes, privada_cifrada: bytes, ahora: datetime
) -> bool:
    """Falso si otra transaccion ya creo la llave activa (o ese ``kid``): gana la primera."""
    resultado = await sesion.execute(
        text(
            "INSERT INTO llave_firma (kid, clave_publica, clave_privada_cifrada, estado, "
            "creada_en) VALUES (:kid, :pub, :priv, 'activa', :ahora) ON CONFLICT DO NOTHING"
        ),
        {"kid": kid, "pub": publica, "priv": privada_cifrada, "ahora": ahora},
    )
    return bool(getattr(resultado, "rowcount", 0))


# --- entrada ----------------------------------------------------------------------------

_COLUMNAS = (
    "id, compra_id, compra_item_id, cortesia_id, funcion_id, asiento_id, asiento_etiqueta, "
    "cuenta_id, tipo_entrada, es_cortesia, precio_centimos, estado, requiere_documento, "
    "entrada_origen_id, motivo_anulacion, fuera, kid, emitida_en, usada_en, anulada_en"
)


async def insertar(sesion: AsyncSession, filas: Sequence[dict[str, Any]]) -> None:
    """Protegido por ``entrada_viva_uq`` (INV-01): un asiento vivo dos veces es un error."""
    await sesion.execute(
        text(
            "INSERT INTO entrada (id, compra_id, compra_item_id, cortesia_id, funcion_id, "
            "asiento_id, asiento_etiqueta, cuenta_id, tipo_entrada, es_cortesia, "
            "precio_centimos, estado, requiere_documento, entrada_origen_id, kid, emitida_en) "
            "VALUES (:id, :compra_id, :compra_item_id, :cortesia_id, :funcion_id, :asiento_id, "
            ":asiento_etiqueta, :cuenta_id, :tipo_entrada, :es_cortesia, :precio_centimos, "
            "'vigente', :requiere_documento, :entrada_origen_id, :kid, :emitida_en)"
        ),
        list(filas),
    )


async def por_ids(sesion: AsyncSession, ids: Sequence[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(f"SELECT {_COLUMNAS} FROM entrada WHERE id = ANY(:ids) ORDER BY id"),  # noqa: S608
        {"ids": list(ids)},
    )
    return list(filas)


async def obtener(
    sesion: AsyncSession, entrada_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM entrada WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": entrada_id},
        )
    ).one_or_none()


async def regularizar(sesion: AsyncSession, entrada_id: UUID) -> bool:
    """RN-17: pasa a ``adulto`` sin documento. El precio no cambia (E09 §17.3)."""
    r = await sesion.execute(
        text(
            "UPDATE entrada SET tipo_entrada = 'adulto', requiere_documento = false "
            "WHERE id = :id AND estado = 'vigente' AND tipo_entrada <> 'adulto' "
            "AND NOT es_cortesia"
        ),
        {"id": entrada_id},
    )
    return bool(getattr(r, "rowcount", 0))


async def de_cuenta(sesion: AsyncSession, cuenta_id: UUID, estado: str | None) -> list[Row[Any]]:
    filtro = "" if estado is None else " AND estado = :estado"
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM entrada WHERE cuenta_id = :c{filtro} "  # noqa: S608
            "ORDER BY emitida_en, asiento_etiqueta, id"
        ),
        {"c": cuenta_id, "estado": estado},
    )
    return list(filas)


async def de_compra(sesion: AsyncSession, compra_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM entrada WHERE compra_id = :c "  # noqa: S608
            "ORDER BY asiento_etiqueta, id"
        ),
        {"c": compra_id},
    )
    return list(filas)


async def anular(
    sesion: AsyncSession, ids: Sequence[UUID], origenes: Sequence[str], motivo: str, ahora: datetime
) -> list[Row[Any]]:
    """``<origen> → anulada`` en orden de ``id`` (orden de bloqueo fijo). Devuelve las que cambio:
    las que ya no estaban en un estado de origen no se tocan."""
    filas = await sesion.execute(
        text(
            "WITH objetivo AS (SELECT id FROM entrada WHERE id = ANY(:ids) "
            "AND estado = ANY(:origenes) ORDER BY id FOR UPDATE) "
            "UPDATE entrada e SET estado = 'anulada', motivo_anulacion = :motivo, "
            "anulada_en = :ahora FROM objetivo o WHERE e.id = o.id "
            "AND e.estado = ANY(:origenes) RETURNING e.id, e.funcion_id"
        ),
        {"ids": list(ids), "origenes": list(origenes), "motivo": motivo, "ahora": ahora},
    )
    return list(filas)


async def pasar(sesion: AsyncSession, entrada_id: UUID, origen: str, destino: str) -> bool:
    """``origen → destino`` sin mas efectos (``vigente ⇄ en_reventa``, E05 §2.2)."""
    r = await sesion.execute(
        text("UPDATE entrada SET estado = :destino WHERE id = :id AND estado = :origen"),
        {"id": entrada_id, "origen": origen, "destino": destino},
    )
    return bool(getattr(r, "rowcount", 0))


# --- ingreso (E09 §10.1) y vencimiento (E05 §2.2) ------------------------------------------


async def marcar_usada(sesion: AsyncSession, entrada_id: UUID, ahora: datetime) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE entrada SET estado = 'usada', usada_en = :ahora "
            "WHERE id = :id AND estado = 'vigente'"
        ),
        {"id": entrada_id, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def cambiar_fuera(sesion: AsyncSession, entrada_id: UUID, fuera: bool) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE entrada SET fuera = :fuera "
            "WHERE id = :id AND estado = 'usada' AND fuera = NOT :fuera"
        ),
        {"id": entrada_id, "fuera": fuera},
    )
    return bool(getattr(r, "rowcount", 0))


async def de_funciones(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, funcion_id, asiento_etiqueta, estado, tipo_entrada, requiere_documento, "
            "fuera FROM entrada WHERE funcion_id = ANY(:f) "
            "ORDER BY funcion_id, asiento_etiqueta, id"
        ),
        {"f": list(funcion_ids)},
    )
    return list(filas)


async def funciones_con_vigentes(sesion: AsyncSession) -> list[UUID]:
    """Funciones con alguna entrada ``vigente``. Recorre el indice parcial ``entrada_vigente_idx``
    (0015) saltando de funcion en funcion: un ``DISTINCT`` leeria todas sus filas."""
    filas = await sesion.execute(
        text(
            "WITH RECURSIVE f(id) AS ("
            "(SELECT funcion_id FROM entrada WHERE estado = 'vigente' "
            "ORDER BY funcion_id LIMIT 1) "
            "UNION ALL "
            "SELECT (SELECT e.funcion_id FROM entrada e WHERE e.estado = 'vigente' "
            "AND e.funcion_id > f.id ORDER BY e.funcion_id LIMIT 1) FROM f WHERE f.id IS NOT NULL"
            ") SELECT id FROM f WHERE id IS NOT NULL"
        )
    )
    return list(filas.scalars())


async def candidatas_a_vencer(
    sesion: AsyncSession, funcion_ids: Sequence[UUID], limite: int
) -> list[Row[Any]]:
    """Hasta ``limite`` entradas ``vigente`` de esas funciones, **sin bloquear**: primero se
    bloquean sus asientos (orden ``asiento_funcion`` → ``entrada``)."""
    filas = await sesion.execute(
        text(
            "SELECT id, funcion_id, asiento_id FROM entrada WHERE funcion_id = ANY(:f) "
            "AND estado = 'vigente' ORDER BY id LIMIT :limite"
        ),
        {"f": list(funcion_ids), "limite": limite},
    )
    return list(filas)


async def vencer(sesion: AsyncSession, entrada_ids: Sequence[UUID]) -> list[UUID]:
    """``vigente → vencida``. ``SKIP LOCKED``: una entrada que una puerta esta validando ahora no
    se espera; la toma el siguiente ciclo si sigue vigente."""
    filas = await sesion.execute(
        text(
            "WITH objetivo AS (SELECT id FROM entrada WHERE id = ANY(CAST(:e AS uuid[])) "
            "AND estado = 'vigente' ORDER BY id FOR UPDATE SKIP LOCKED) "
            "UPDATE entrada e SET estado = 'vencida' FROM objetivo o "
            "WHERE e.id = o.id AND e.estado = 'vigente' RETURNING e.id"
        ),
        {"e": list(entrada_ids)},
    )
    return list(filas.scalars())


async def vivas_de_cuenta(sesion: AsyncSession, cuenta_id: UUID, funcion_ids: list[UUID]) -> int:
    resultado = await sesion.execute(
        text(
            "SELECT count(*) FROM entrada WHERE cuenta_id = :c "
            "AND funcion_id = ANY(CAST(:ids AS uuid[])) "
            "AND estado IN ('vigente','en_reventa','usada')"
        ),
        {"c": cuenta_id, "ids": funcion_ids},
    )
    return int(resultado.scalar_one())


async def compras_con_vivas(
    sesion: AsyncSession, funcion_id: UUID, despues_de: UUID | None, limite: int
) -> list[UUID]:
    filas = await sesion.execute(
        text(
            "SELECT DISTINCT compra_id FROM entrada WHERE funcion_id = :f "
            "AND estado IN ('vigente','en_reventa') AND compra_id IS NOT NULL "
            "AND (CAST(:desde AS uuid) IS NULL OR compra_id > :desde) "
            "ORDER BY compra_id LIMIT :limite"
        ),
        {"f": funcion_id, "desde": despues_de, "limite": limite},
    )
    return list(filas.scalars())


async def ids_de_funcion(sesion: AsyncSession, funcion_id: UUID) -> list[UUID]:
    filas = await sesion.execute(
        text("SELECT id FROM entrada WHERE funcion_id = :f ORDER BY id"), {"f": funcion_id}
    )
    return list(filas.scalars())


async def de_cortesias(sesion: AsyncSession, cortesia_ids: Sequence[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM entrada "  # noqa: S608
            "WHERE cortesia_id = ANY(CAST(:c AS uuid[])) ORDER BY funcion_id, asiento_etiqueta, id"
        ),
        {"c": list(cortesia_ids)},
    )
    return list(filas)


async def cortesias_vigentes(sesion: AsyncSession, funcion_id: UUID) -> list[UUID]:
    filas = await sesion.execute(
        text(
            "SELECT id FROM entrada WHERE funcion_id = :f AND es_cortesia "
            "AND estado = 'vigente' ORDER BY id"
        ),
        {"f": funcion_id},
    )
    return list(filas.scalars())


async def funciones_con_vivas_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[UUID]:
    """Funciones donde la cuenta tiene entradas ``vigente`` o ``en_reventa`` (E10 §7.2)."""
    filas = await sesion.execute(
        text(
            "SELECT DISTINCT funcion_id FROM entrada WHERE cuenta_id = :c "
            "AND estado IN ('vigente','en_reventa') ORDER BY funcion_id"
        ),
        {"c": cuenta_id},
    )
    return list(filas.scalars())
