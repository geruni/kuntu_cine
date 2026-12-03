"""Conciliacion diaria y diferencias (RF-FIN-01; E09 §5.7, §5.7.1; E06 §7; E07 §14).

``conciliar_dia`` compara **todos** los cargos y reembolsos de un dia (hora de Lima) en los dos
sentidos:

- De la pasarela al sistema: un cargo aprobado sin ``intento_pago`` es ``pago_sin_compra`` (y se
  devuelve solo, §5.7.1); con intento aprobado por otro monto, ``monto_distinto``; con intento
  ``rechazado``, el dinero entro y no hubo venta: ``pago_sin_compra`` con su ``compra_id`` y sin
  reembolso automatico (lo decide finanzas). Un reembolso de la pasarela que el sistema no
  conoce es ``reembolso_sin_registro``.
- Del sistema a la pasarela: un intento aprobado sin su cargo es ``compra_sin_pago``; un
  reembolso ``completado`` que la pasarela no tiene, ``reembolso_no_ejecutado``.

Para buscar la contraparte se mira una ventana de un dia mas a cada lado (los dos relojes pueden
no coincidir en la frontera), y antes de declarar que falta se consulta por la clave.

**Nunca se llama a la pasarela con una transaccion abierta:** primero se lee lo del sistema y se
confirma, despues se llama, y cada diferencia se registra en su propia transaccion. Es
idempotente: una diferencia ya registrada (abierta o resuelta) del mismo tipo y referencia no se
vuelve a crear, asi que repetir la conciliacion no duplica nada (CB-71).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria import fachada as auditoria
from kuntur.pagos import reembolsos
from kuntur.pagos.puertos import ResultadoCargo, ResultadoReembolso
from kuntur.pagos.servicio import ServicioPagos, SinRespuesta
from kuntur.plataforma import metricas, outbox
from kuntur.plataforma.bd import BaseDatos, al_confirmar
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio, ErrorDeProveedor
from kuntur.plataforma.reloj import ZONA_LIMA, Reloj, en_lima

TIPOS = (
    "pago_sin_compra",
    "compra_sin_pago",
    "monto_distinto",
    "reembolso_sin_registro",
    "reembolso_no_ejecutado",
)  # E06 §7
ESTADOS = ("abierta", "resuelta")
MARGEN = timedelta(days=1)
RESOLUCION_MAX = 1000
LISTA_MAX = 500

_registro = structlog.get_logger("kuntur.pagos")

_COLUMNAS = (
    "id, tipo, pasarela, referencia_pasarela, compra_id, monto_pasarela_centimos, "
    "monto_sistema_centimos, estado, detectada_en, resuelta_por, resolucion, resuelta_en"
)


def limites_del_dia(fecha: date) -> tuple[datetime, datetime]:
    """``[00:00, 24:00)`` de ``fecha`` en Lima."""
    inicio = datetime.combine(fecha, time(0, 0), ZONA_LIMA)
    return inicio, inicio + timedelta(days=1)


@dataclass(frozen=True)
class Diferencia:
    tipo: str
    referencia_pasarela: str
    compra_id: UUID | None = None
    monto_pasarela_centimos: int | None = None
    monto_sistema_centimos: int | None = None


# --- registrar una diferencia -------------------------------------------------------------


async def registrar(
    sesion: AsyncSession, pasarela: str, d: Diferencia, ahora: datetime
) -> UUID | None:
    """Inserta la diferencia ``abierta`` y avisa a finanzas (``conciliacion.diferencia_detectada``,
    E08 §1.2) en la misma transaccion. ``None`` si ya habia una (abierta o resuelta)."""
    ya = (
        await sesion.execute(
            text(
                "SELECT 1 FROM diferencia_conciliacion WHERE tipo = :tipo AND pasarela = :p "
                "AND referencia_pasarela = :ref LIMIT 1"
            ),
            {"tipo": d.tipo, "p": pasarela, "ref": d.referencia_pasarela},
        )
    ).first()
    if ya is not None:
        return None
    diferencia_id = (
        await sesion.execute(
            text(
                "INSERT INTO diferencia_conciliacion (id, tipo, pasarela, referencia_pasarela, "
                "compra_id, monto_pasarela_centimos, monto_sistema_centimos, estado, detectada_en) "
                "VALUES (:id, :tipo, :p, :ref, :compra, :mp, :ms, 'abierta', :ahora) "
                "ON CONFLICT (tipo, pasarela, referencia_pasarela) WHERE estado = 'abierta' "
                "DO NOTHING RETURNING id"
            ),
            {
                "id": uuid6.uuid7(),
                "tipo": d.tipo,
                "p": pasarela,
                "ref": d.referencia_pasarela,
                "compra": d.compra_id,
                "mp": d.monto_pasarela_centimos,
                "ms": d.monto_sistema_centimos,
                "ahora": ahora,
            },
        )
    ).scalar_one_or_none()
    if diferencia_id is None:
        return None
    await outbox.publicar(
        sesion,
        "conciliacion.diferencia_detectada",
        diferencia_id,
        {"diferencia_id": str(diferencia_id), "tipo": d.tipo},
        ahora=ahora,
    )
    tipo_de_diferencia = d.tipo

    async def contar() -> None:
        metricas.m().conciliacion_diferencias.add(1, {"tipo": tipo_de_diferencia})

    al_confirmar(sesion, contar)
    _registro.warning("diferencia_conciliacion", tipo=d.tipo, diferencia_id=str(diferencia_id))
    return UUID(str(diferencia_id))


# --- lo que el sistema registro -------------------------------------------------------------


def _uuid(texto: str | None) -> UUID | None:
    try:
        return None if texto is None else UUID(texto)
    except ValueError:
        return None


async def _intentos(
    sesion: AsyncSession, pasarela: str, ids: Sequence[UUID], referencias: Sequence[str]
) -> list[Row[Any]]:
    return list(
        (
            await sesion.execute(
                text(
                    "SELECT id, compra_id, estado, monto_centimos, referencia_pasarela "
                    "FROM intento_pago WHERE pasarela = :p AND (id = ANY(CAST(:ids AS uuid[])) "
                    "OR referencia_pasarela = ANY(CAST(:refs AS text[])))"
                ),
                {"p": pasarela, "ids": list(ids), "refs": list(referencias)},
            )
        ).all()
    )


async def _intentos_aprobados_entre(
    sesion: AsyncSession, pasarela: str, desde: datetime, hasta: datetime
) -> list[Row[Any]]:
    return list(
        (
            await sesion.execute(
                text(
                    "SELECT id, compra_id, monto_centimos, referencia_pasarela FROM intento_pago "
                    "WHERE pasarela = :p AND estado = 'aprobado' AND resuelto_en >= :d "
                    "AND resuelto_en < :h"
                ),
                {"p": pasarela, "d": desde, "h": hasta},
            )
        ).all()
    )


async def _reembolsos_por_id(sesion: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, compra_id, estado, monto_centimos FROM reembolso "
            "WHERE id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": list(ids)},
    )
    return {f.id: f for f in filas}


async def _reembolsos_completados_entre(
    sesion: AsyncSession, pasarela: str, desde: datetime, hasta: datetime
) -> list[Row[Any]]:
    return list(
        (
            await sesion.execute(
                text(
                    "SELECT id, compra_id, monto_centimos, referencia_pasarela FROM reembolso "
                    "WHERE pasarela = :p AND medio <> 'efectivo' AND estado = 'completado' "
                    "AND completado_en >= :d AND completado_en < :h"
                ),
                {"p": pasarela, "d": desde, "h": hasta},
            )
        ).all()
    )


# --- la conciliacion de un dia ----------------------------------------------------------------


@dataclass
class Resultado:
    fecha: date
    cargos: int = 0
    reembolsos: int = 0
    diferencias_nuevas: int = 0
    pagos_sin_compra: int = 0


async def conciliar_dia(
    bd: BaseDatos, reloj: Reloj, servicio: ServicioPagos, fecha: date
) -> Resultado:
    """Lanza ``SinRespuesta``, ``ErrorDeProveedor`` o ``ErrorDeNegocio('PASARELA_NO_DISPONIBLE')``
    si la pasarela no responde: el trabajo se reintenta en la siguiente revision (E02 §9)."""
    pasarela = servicio.nombre_pasarela
    inicio, fin = limites_del_dia(fecha)
    resultado = Resultado(fecha=fecha)

    # 1. Lo que dice la pasarela (sin ninguna transaccion abierta).
    cargos_dia = [c for c in await servicio.listar_cargos(inicio, fin) if c.estado == "aprobado"]
    cargos_cerca = await servicio.listar_cargos(inicio - MARGEN, fin + MARGEN)
    reembolsos_dia = [
        r for r in await servicio.listar_reembolsos(inicio, fin) if r.estado == "completado"
    ]
    reembolsos_cerca = await servicio.listar_reembolsos(inicio - MARGEN, fin + MARGEN)
    resultado.cargos, resultado.reembolsos = len(cargos_dia), len(reembolsos_dia)

    # 2. Lo que dice el sistema.
    async with bd.transaccion() as sesion:
        intentos = await _intentos(
            sesion,
            pasarela,
            [i for i in (_uuid(c.clave_idempotencia) for c in cargos_dia) if i is not None],
            [c.referencia_pasarela for c in cargos_dia if c.referencia_pasarela],
        )
        aprobados = await _intentos_aprobados_entre(sesion, pasarela, inicio, fin)
        conocidos = await _reembolsos_por_id(
            sesion,
            [i for i in (_uuid(r.clave_idempotencia) for r in reembolsos_dia) if i is not None],
        )
        completados = await _reembolsos_completados_entre(sesion, pasarela, inicio, fin)

    por_id = {f.id: f for f in intentos}
    por_ref = {f.referencia_pasarela: f for f in intentos if f.referencia_pasarela}
    nuevas: list[Diferencia] = []
    sin_compra: list[ResultadoCargo] = []

    # 3. De la pasarela al sistema.
    for cargo in cargos_dia:
        intento = por_id.get(_uuid(cargo.clave_idempotencia)) or por_ref.get(
            cargo.referencia_pasarela or ""
        )
        ref = cargo.referencia_pasarela or cargo.clave_idempotencia
        if intento is None:
            sin_compra.append(cargo)
        elif intento.estado == "rechazado":
            nuevas.append(Diferencia("pago_sin_compra", ref, intento.compra_id,
                                     cargo.monto_centimos, None))  # fmt: skip
        elif intento.estado == "aprobado" and intento.monto_centimos != cargo.monto_centimos:
            nuevas.append(Diferencia("monto_distinto", ref, intento.compra_id,
                                     cargo.monto_centimos, intento.monto_centimos))  # fmt: skip
        # 'en_proceso': lo resuelve conciliar_pagos (E09 §5.7 A y C), no es una diferencia.
    for r in reembolsos_dia:
        propio = conocidos.get(_uuid(r.clave_idempotencia))  # type: ignore[arg-type]
        ref = r.referencia_pasarela or r.clave_idempotencia
        if propio is None:
            nuevas.append(Diferencia("reembolso_sin_registro", ref, None, r.monto_centimos, None))
        elif propio.monto_centimos != r.monto_centimos:
            nuevas.append(Diferencia("monto_distinto", ref, propio.compra_id,
                                     r.monto_centimos, propio.monto_centimos))  # fmt: skip
        # Si el sistema aun no lo tiene 'completado', procesar_reembolsos lo recupera (§5.8).

    # 4. Del sistema a la pasarela.
    claves_cargo = {c.clave_idempotencia: c for c in cargos_cerca}
    refs_cargo = {c.referencia_pasarela: c for c in cargos_cerca if c.referencia_pasarela}
    for intento in aprobados:
        suyo_c: ResultadoCargo | None = claves_cargo.get(str(intento.id)) or refs_cargo.get(
            intento.referencia_pasarela or ""
        )
        if suyo_c is None:
            suyo_c = await servicio.consultar_cargo(intento.id)
        if suyo_c is None or suyo_c.estado != "aprobado":
            nuevas.append(Diferencia("compra_sin_pago",
                                     intento.referencia_pasarela or str(intento.id),
                                     intento.compra_id, None, intento.monto_centimos))  # fmt: skip
    claves_ree = {r.clave_idempotencia: r for r in reembolsos_cerca}
    for propio in completados:
        suyo: ResultadoReembolso | None = claves_ree.get(str(propio.id))
        if suyo is None:
            suyo = await servicio.consultar_reembolso(str(propio.id))
        if suyo is None or suyo.estado != "completado":
            nuevas.append(Diferencia("reembolso_no_ejecutado",
                                     propio.referencia_pasarela or str(propio.id),
                                     propio.compra_id, None, propio.monto_centimos))  # fmt: skip

    # 5. Registrar: una transaccion por hallazgo (la falla de uno no frena a los demas).
    for cargo in sin_compra:
        async with bd.transaccion() as sesion:
            if await reembolsos.registrar_pago_sin_compra(sesion, cargo, pasarela, reloj.ahora()):
                resultado.pagos_sin_compra += 1
                resultado.diferencias_nuevas += 1
    for d in nuevas:
        async with bd.transaccion() as sesion:
            if await registrar(sesion, pasarela, d, reloj.ahora()) is not None:
                resultado.diferencias_nuevas += 1
    _registro.info(
        "conciliacion_diaria",
        fecha=fecha.isoformat(),
        cargos=resultado.cargos,
        reembolsos=resultado.reembolsos,
        diferencias_nuevas=resultado.diferencias_nuevas,
    )
    return resultado


async def conciliar_dia_o_503(
    bd: BaseDatos, reloj: Reloj, servicio: ServicioPagos | None, fecha: date
) -> Resultado:
    """Para la ruta: la pasarela caida es ``PASARELA_NO_DISPONIBLE`` (E02 §11)."""
    if servicio is None:
        raise ErrorDeNegocio("PASARELA_NO_DISPONIBLE")
    try:
        return await conciliar_dia(bd, reloj, servicio, fecha)
    except (SinRespuesta, ErrorDeProveedor):
        raise ErrorDeNegocio("PASARELA_NO_DISPONIBLE") from None


# --- consulta y resolucion (E07 §14) -------------------------------------------------------------


def vista(f: Row[Any]) -> dict[str, Any]:
    """Las columnas de E06 §7, con los montos como texto (duda 95 de la verificadora)."""

    def monto(c: int | None) -> str | None:
        return None if c is None else a_texto(int(c))

    return {
        "id": str(f.id),
        "tipo": f.tipo,
        "pasarela": f.pasarela,
        "referencia_pasarela": f.referencia_pasarela,
        "compra_id": None if f.compra_id is None else str(f.compra_id),
        "monto_pasarela": monto(f.monto_pasarela_centimos),
        "monto_sistema": monto(f.monto_sistema_centimos),
        "estado": f.estado,
        "detectada_en": en_lima(f.detectada_en),
        "resuelta_por": None if f.resuelta_por is None else str(f.resuelta_por),
        "resolucion": f.resolucion,
        "resuelta_en": None if f.resuelta_en is None else en_lima(f.resuelta_en),
    }


async def listar(sesion: AsyncSession, estado: str | None) -> list[dict[str, Any]]:
    if estado is not None and estado not in ESTADOS:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Estado de diferencia desconocido.",
            errores=[{"campo": "estado", "mensaje": "Debe ser abierta o resuelta"}],
        )
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM diferencia_conciliacion "  # noqa: S608
            "WHERE (CAST(:estado AS text) IS NULL OR estado = :estado) "
            "ORDER BY detectada_en DESC, id DESC LIMIT :n"
        ),
        {"estado": estado, "n": LISTA_MAX},
    )
    return [vista(f) for f in filas]


async def resolver(
    sesion: AsyncSession,
    diferencia_id: UUID,
    resolucion: str,
    actor: auditoria.Actor,
    ahora: datetime,
) -> dict[str, Any]:
    """``abierta → resuelta`` (``UPDATE … WHERE estado = 'abierta'``); una ya resuelta →
    ``ESTADO_INVALIDO`` (duda 95). El texto de la resolucion no va a la auditoria: es libre y
    podria traer datos personales (E09 §12)."""
    texto = resolucion.strip()
    if not texto:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Escribe la resolucion.",
            errores=[{"campo": "resolucion", "mensaje": "Obligatoria"}],
        )
    fila = (
        await sesion.execute(
            text(
                "UPDATE diferencia_conciliacion SET estado = 'resuelta', resolucion = :r, "  # noqa: S608
                "resuelta_por = :por, resuelta_en = :ahora WHERE id = :id AND estado = 'abierta' "
                f"RETURNING {_COLUMNAS}"
            ),
            {"id": diferencia_id, "r": texto, "por": actor.id, "ahora": ahora},
        )
    ).first()
    if fila is None:
        existe = (
            await sesion.execute(
                text("SELECT estado FROM diferencia_conciliacion WHERE id = :id"),
                {"id": diferencia_id},
            )
        ).scalar_one_or_none()
        if existe is None:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa diferencia.")
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La diferencia ya esta resuelta.")
    await auditoria.registrar(
        sesion,
        actor,
        "conciliacion.diferencia_resuelta",
        "diferencia_conciliacion",
        str(diferencia_id),
        {
            "tipo": fila.tipo,
            "compra_id": None if fila.compra_id is None else str(fila.compra_id),
            "monto_pasarela_centimos": fila.monto_pasarela_centimos,
            "monto_sistema_centimos": fila.monto_sistema_centimos,
            "antes": {"estado": "abierta"},
            "despues": {"estado": "resuelta"},
        },
        ahora=ahora,
    )
    return vista(fila)
