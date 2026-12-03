"""Reembolsos y diferencias de conciliacion (E06 §7; E09 §5.7.1 y §5.8).

- Todo reembolso lleva una clave de idempotencia **natural** (``reembolso.clave_idempotencia``,
  p. ej. ``sin_compra:<pasarela>:<cargo>``): pedirlo dos veces no crea dos. Hacia la pasarela la
  clave es ``reembolso.id``, que nunca cambia entre reintentos (G01 §4).
- Las transiciones son las de E05 §4, escritas como ``UPDATE … WHERE estado = <origen>``.
- Aqui no se llama a la pasarela: eso lo hace ``procesar_reembolsos``, sin transaccion abierta.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria import fachada as auditoria
from kuntur.notificaciones import fachada as notificaciones
from kuntur.pagos import repositorio as repositorio_intentos
from kuntur.pagos.puertos import ResultadoCargo
from kuntur.plataforma import metricas, outbox
from kuntur.plataforma.bd import al_confirmar
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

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
    _contar(sesion, "pendiente", MOTIVO_SIN_COMPRA)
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


def _contar(sesion: AsyncSession, estado: str, motivo: str) -> None:
    """``kc_reembolsos_total`` despues del ``COMMIT`` (un ``ROLLBACK`` no cuenta)."""
    etiquetas = {"estado": estado, "motivo": motivo}

    async def contar() -> None:
        metricas.m().reembolsos.add(1, etiquetas)

    al_confirmar(sesion, contar)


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
    _contar(sesion, "completado", fila.motivo)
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


async def pagar_en_taquilla(
    sesion: AsyncSession, reembolso_id: UUID, actor: auditoria.Actor, ahora: datetime
) -> Reembolso:
    """``pendiente_en_taquilla → completado`` (RN-27, CB-30): el cajero entrega el efectivo.

    Una sola vez: la segunda llamada encuentra el reembolso ``completado`` y responde
    ``ESTADO_INVALIDO``. ``completar`` publica ``reembolso.completado`` (la compra pasa a
    ``reembolsada`` y se pide la nota de credito, como con cualquier reembolso).
    """
    r = await obtener(sesion, reembolso_id, para_actualizar=True)
    if r is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese reembolso.")
    if r.estado != "pendiente_en_taquilla" or r.medio != "efectivo":
        raise ErrorDeNegocio("ESTADO_INVALIDO", f"El reembolso esta {r.estado}.")
    if not await completar(sesion, r.id, None, ahora, desde="pendiente_en_taquilla"):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "El reembolso ya no esta pendiente en taquilla.")
    await auditoria.registrar(
        sesion,
        actor,
        "reembolso.pagado_en_taquilla",
        "reembolso",
        str(r.id),
        {"compra_id": None if r.compra_id is None else str(r.compra_id),
         "monto_centimos": r.monto_centimos},
        ahora=ahora,
    )  # fmt: skip
    hecho = await obtener(sesion, r.id)
    assert hecho is not None  # noqa: S101
    return hecho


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


# --- solicitar (E09 §5.8) -----------------------------------------------------------------


class ReembolsoExcedido(Exception):
    """INV-07: la suma de reembolsos superaria el monto del intento."""


async def solicitar_reembolso(
    sesion: AsyncSession,
    intento_pago_id: UUID,
    monto_centimos: int,
    motivo: str,
    entrada_ids: list[UUID],
    clave: str,
    ahora: datetime,
    *,
    solicitado_por: UUID | None = None,
    oferta_reventa_id: UUID | None = None,
    motivo_texto: str | None = None,
    actor: auditoria.Actor = auditoria.SISTEMA,
) -> UUID:
    """Crea el reembolso ``pendiente`` en la transaccion de quien llama (que la envia
    ``procesar_reembolsos``). Idempotente por ``clave``: la segunda vez devuelve el mismo ``id``.

    ``actor``: quien lo pide en la auditoria (``reembolso.creado``); el sistema, salvo el
    reembolso manual de finanzas (E09 §5.8, CA-RF-FIN-02-1). ``motivo_texto`` no va a la
    auditoria: es texto libre.

    Bloquea el intento (despues de ``compra``, ``apartado``, ``asiento_funcion`` y ``entrada``,
    que quien llama ya tomo) y verifica INV-07 antes de insertar.
    """
    existente = await por_clave(sesion, clave)
    if existente is not None:
        return existente.id
    intento = await repositorio_intentos.obtener(sesion, intento_pago_id, para_actualizar=True)
    if intento is None or intento.estado != "aprobado":
        raise ValueError("solo se reembolsa un intento aprobado")
    previos = (
        await sesion.execute(
            text(
                "SELECT COALESCE(sum(monto_centimos), 0) FROM reembolso WHERE intento_pago_id = :i"
            ),
            {"i": intento.id},
        )
    ).scalar_one()
    if int(previos) + monto_centimos > intento.monto_centimos:
        raise ReembolsoExcedido(str(intento.id))
    reembolso_id = (
        await sesion.execute(
            text(
                "INSERT INTO reembolso (id, compra_id, intento_pago_id, pasarela, "
                "cargo_referencia, motivo, monto_centimos, medio, estado, clave_idempotencia, "
                "solicitado_por, oferta_reventa_id, motivo_texto, proximo_intento_en, creado_en) "
                "VALUES (:id, :compra, :intento, :pasarela, :ref, :motivo, :monto, :medio, "
                "'pendiente', :clave, :por, :oferta, :texto, :ahora, :ahora) "
                "ON CONFLICT (clave_idempotencia) DO NOTHING RETURNING id"
            ),
            {
                "id": uuid6.uuid7(),
                "compra": intento.compra_id,
                "intento": intento.id,
                "pasarela": intento.pasarela,
                "ref": intento.referencia_pasarela,
                "motivo": motivo,
                "monto": monto_centimos,
                "medio": intento.medio,
                "clave": clave,
                "por": solicitado_por,
                "oferta": oferta_reventa_id,
                "texto": motivo_texto,
                "ahora": ahora,
            },
        )
    ).scalar_one_or_none()
    if reembolso_id is None:  # otra transaccion lo creo a la vez
        otro = await por_clave(sesion, clave)
        assert otro is not None  # noqa: S101
        return otro.id
    nuevo = UUID(str(reembolso_id))
    _contar(sesion, "pendiente", motivo)
    if entrada_ids:
        await sesion.execute(
            text(
                "INSERT INTO reembolso_entrada (reembolso_id, entrada_id) "
                "SELECT :r, e FROM unnest(CAST(:es AS uuid[])) AS e ON CONFLICT DO NOTHING"
            ),
            {"r": nuevo, "es": list(entrada_ids)},
        )
    await auditoria.registrar(
        sesion,
        actor,
        "reembolso.creado",
        "reembolso",
        str(nuevo),
        {
            "motivo": motivo,
            "monto_centimos": monto_centimos,
            "compra_id": str(intento.compra_id),
            "entrada_ids": [str(e) for e in entrada_ids],
        },
        ahora=ahora,
    )
    await outbox.publicar(
        sesion,
        "reembolso.solicitado",
        nuevo,
        {
            "reembolso_id": str(nuevo),
            "compra_id": str(intento.compra_id),
            "motivo": motivo,
            "monto_centimos": monto_centimos,
            "medio": intento.medio,
        },
        ahora=ahora,
    )
    return nuevo


# --- vistas ---------------------------------------------------------------------------------


async def de_compra(sesion: AsyncSession, compra_id: UUID) -> list[Reembolso]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM reembolso WHERE compra_id = :c "  # noqa: S608
            "ORDER BY creado_en, id"
        ),
        {"c": compra_id},
    )
    return [_reembolso(f) for f in filas]


async def hay_sin_completar(sesion: AsyncSession, compra_ids: Sequence[UUID]) -> bool:
    """Algun reembolso de esas compras que aun no esta ``completado`` (S-37): ``pendiente``,
    ``en_proceso``, ``pendiente_en_taquilla`` o ``requiere_revision``."""
    if not compra_ids:
        return False
    return bool(
        (
            await sesion.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM reembolso "
                    "WHERE compra_id = ANY(CAST(:c AS uuid[])) AND estado <> 'completado')"
                ),
                {"c": list(compra_ids)},
            )
        ).scalar_one()
    )


def vista(r: Reembolso) -> dict[str, Any]:
    """``reembolsos[]`` de la compra (E07 §6.2)."""
    return {
        "id": str(r.id),
        "motivo": r.motivo,
        "monto": a_texto(r.monto_centimos),
        "medio": r.medio,
        "estado": r.estado,
        "creado_en": en_lima(r.creado_en),
        "completado_en": None if r.completado_en is None else en_lima(r.completado_en),
    }


# --- para procesar_reembolsos --------------------------------------------------------------


async def pendientes(sesion: AsyncSession, ahora: datetime, n: int) -> list[Reembolso]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM reembolso WHERE estado = 'pendiente' "  # noqa: S608
            "AND proximo_intento_en <= :ahora ORDER BY proximo_intento_en LIMIT :n"
        ),
        {"ahora": ahora, "n": n},
    )
    return [_reembolso(f) for f in filas]


async def en_proceso_antes_de(sesion: AsyncSession, limite: datetime, n: int) -> list[Reembolso]:
    """En ``en_proceso``, ``proximo_intento_en`` guarda cuando se envio (ver ``tomar``)."""
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM reembolso WHERE estado = 'en_proceso' "  # noqa: S608
            "AND proximo_intento_en < :t ORDER BY proximo_intento_en LIMIT :n"
        ),
        {"t": limite, "n": n},
    )
    return [_reembolso(f) for f in filas]


async def a_taquilla(sesion: AsyncSession, reembolso_id: UUID) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE reembolso SET estado = 'pendiente_en_taquilla' "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": reembolso_id},
    )
    return bool(getattr(r, "rowcount", 0))


async def tomar(sesion: AsyncSession, reembolso_id: UUID, ahora: datetime) -> int | None:
    """``pendiente → en_proceso`` e ``intentos += 1``. Devuelve los intentos, o ``None`` si otro
    ``worker`` ya lo tomo."""
    return (
        await sesion.execute(
            text(
                "UPDATE reembolso SET estado = 'en_proceso', intentos = intentos + 1, "
                "proximo_intento_en = :ahora WHERE id = :id AND estado = 'pendiente' "
                "RETURNING intentos"
            ),
            {"id": reembolso_id, "ahora": ahora},
        )
    ).scalar_one_or_none()


async def devolver(
    sesion: AsyncSession, reembolso_id: UUID, proximo: datetime, error: str | None
) -> bool:
    """``en_proceso → pendiente`` (falla reintentable o el proceso cayo sin reembolsar)."""
    r = await sesion.execute(
        text(
            "UPDATE reembolso SET estado = 'pendiente', proximo_intento_en = :p, "
            "ultimo_error = COALESCE(:e, ultimo_error) WHERE id = :id AND estado = 'en_proceso'"
        ),
        {"id": reembolso_id, "p": proximo, "e": error},
    )
    return bool(getattr(r, "rowcount", 0))


async def a_revision(sesion: AsyncSession, reembolso_id: UUID, error: str, ahora: datetime) -> bool:
    """``en_proceso → requiere_revision`` (E05 §4) y aviso a finanzas en la misma transaccion
    (E09 §5.8: lo revisa una persona)."""
    r = await sesion.execute(
        text(
            "UPDATE reembolso SET estado = 'requiere_revision', ultimo_error = :e "
            "WHERE id = :id AND estado = 'en_proceso' RETURNING motivo"
        ),
        {"id": reembolso_id, "e": error},
    )
    revisado = r.first()
    paso = revisado is not None
    if revisado is not None:
        _contar(sesion, "requiere_revision", revisado.motivo)
    if paso:
        await notificaciones.avisar_finanzas(
            sesion,
            "reembolso.requiere_revision",
            {"reembolso_id": str(reembolso_id)},
            f"reembolso.requiere_revision:{reembolso_id}",
            ahora,
        )
    return paso


async def compras_con_reembolso_atascado(sesion: AsyncSession, antes_de: datetime) -> int:
    """Compras con un reembolso que sigue sin completarse desde antes de ``antes_de``
    (``kc_compras_atascadas{estado="reembolsando"}``). ``pendiente_en_taquilla`` espera a una
    persona y no es una falla del sistema."""
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(DISTINCT compra_id) FROM reembolso "
                    "WHERE compra_id IS NOT NULL AND creado_en < :t "
                    "AND estado IN ('pendiente','en_proceso','requiere_revision')"
                ),
                {"t": antes_de},
            )
        ).scalar_one()
    )


async def entradas_de(sesion: AsyncSession, reembolso_id: UUID) -> set[UUID]:
    filas = await sesion.execute(
        text("SELECT entrada_id FROM reembolso_entrada WHERE reembolso_id = :r"),
        {"r": reembolso_id},
    )
    return {f.entrada_id for f in filas}


LISTA_MAX = 500
ESTADOS = ("pendiente", "en_proceso", "completado", "pendiente_en_taquilla", "requiere_revision")


async def listar(
    sesion: AsyncSession, estado: str | None, desde: datetime | None, hasta: datetime | None
) -> list[Reembolso]:
    """``GET /admin/reembolsos`` (E07 §14): por ``creado_en`` en ``[desde, hasta)``, del mas
    reciente al mas antiguo."""
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM reembolso "  # noqa: S608
            "WHERE (CAST(:estado AS text) IS NULL OR estado = :estado) "
            "AND (CAST(:desde AS timestamptz) IS NULL OR creado_en >= :desde) "
            "AND (CAST(:hasta AS timestamptz) IS NULL OR creado_en < :hasta) "
            "ORDER BY creado_en DESC, id DESC LIMIT :n"
        ),
        {"estado": estado, "desde": desde, "hasta": hasta, "n": LISTA_MAX},
    )
    return [_reembolso(f) for f in filas]


def vista_finanzas(r: Reembolso) -> dict[str, Any]:
    """La de ``compra.reembolsos`` (E07 §6.2) y lo que finanzas necesita para seguirlo."""
    return {
        **vista(r),
        "compra_id": None if r.compra_id is None else str(r.compra_id),
        "motivo_texto": r.motivo_texto,
        "solicitado_por": None if r.solicitado_por is None else str(r.solicitado_por),
        "intentos": r.intentos,
    }
