"""Pronostico: corridas, lecturas de las rutas y ocupacion esperada para precios (E09 §15, E07 §14).

**Quien entrena.** pandas y scikit-learn estan solo en la imagen del ``worker`` (E03 §2). La API
deja la corrida ``pendiente`` (``POST /admin/pronosticos/corridas``, el reinicio de la semilla,
``/api/prueba/trabajos/pronostico_semanal``) y el ``worker`` la resuelve: revisa las pendientes cada
1 s como parte de ``pronostico_semanal`` (duda 333). Un proceso con las dependencias instaladas
(el ``worker``, o las pruebas de caja blanca) puede resolverla el mismo.

**Sin transaccion abierta mientras entrena:** se leen los datos en una transaccion que se cierra,
se entrena en un hilo aparte (``asyncio.to_thread``) y se guarda en otra transaccion.
"""

import asyncio
import importlib.util
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from datetime import time as hora_del_dia
from decimal import Decimal
from functools import cache
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas.fachada import Usuario, exigir_sede
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj, en_lima
from kuntur.pronostico import dominio, repositorio

_registro = structlog.get_logger("kuntur.pronostico")

LIMITE_CORRIDAS = 100  # GET /admin/pronosticos/corridas, de la mas reciente a la mas antigua
CADA_SEG_ESPERA = 0.25

# E03 §7.3: ``precios`` (N3, por encima) da el precio adulto de cada funcion sin pronostico, para la
# variable "precio relativo". Lo registran ``worker`` y ``principal``.
PreciosAdulto = Callable[[AsyncSession, Sequence[Any], datetime], Awaitable[dict[UUID, int]]]
_precios_adulto: PreciosAdulto | None = None


def registrar_precios_adulto(fuente: PreciosAdulto) -> None:
    global _precios_adulto
    _precios_adulto = fuente


@cache
def puede_entrenar() -> bool:
    """Si este proceso tiene el extra ``pronostico`` (el ``worker``; la API no)."""
    return all(importlib.util.find_spec(m) is not None for m in ("pandas", "sklearn"))


# --- vistas --------------------------------------------------------------------------------------


def vista_corrida(fila: Row[Any], *, con_metricas: bool = True) -> dict[str, Any]:
    vista: dict[str, Any] = {
        "id": str(fila.id),
        "semana_inicio": fila.semana_inicio.isoformat(),
        "ejecutada_en": en_lima(fila.ejecutada_en),
        "estado": fila.estado,
        "modelo": fila.modelo,
        "supera_linea_base": fila.supera_linea_base,
    }
    if con_metricas:
        vista["metricas"] = fila.metricas
    return vista


# --- pedir y esperar corridas --------------------------------------------------------------------


async def solicitar(sesion: AsyncSession, semana_inicio: date, ahora: datetime) -> dict[str, Any]:
    """Deja una corrida ``pendiente`` para esa semana. Si ya hay una pendiente para la misma semana,
    devuelve esa: dos pedidos seguidos no entrenan dos veces."""
    fila = await repositorio.pendiente_de_semana(sesion, semana_inicio)
    if fila is None:
        corrida_id = uuid6.uuid7()
        await repositorio.insertar_pendiente(sesion, corrida_id, semana_inicio, ahora)
        fila = await repositorio.corrida(sesion, corrida_id)
        assert fila is not None  # noqa: S101 - recien insertada en esta transaccion
    return vista_corrida(fila, con_metricas=False)


async def esperar(bd: BaseDatos, corrida_id: UUID, limite_seg: float) -> dict[str, Any]:
    """Espera a que la corrida deje de estar ``pendiente`` (cada consulta en su transaccion)."""
    fin = time.monotonic() + limite_seg
    while True:
        async with bd.transaccion() as sesion:
            fila = await repositorio.corrida(sesion, corrida_id)
        if fila is None:
            raise ErrorDeNegocio("NO_ENCONTRADO", "La corrida ya no existe.")
        if fila.estado != "pendiente":
            return vista_corrida(fila)
        if time.monotonic() >= fin:
            raise TimeoutError("la corrida de pronostico sigue pendiente")
        await asyncio.sleep(CADA_SEG_ESPERA)


async def ejecutar_corrida(
    bd: BaseDatos, reloj: Reloj, semana_inicio: date, limite_seg: float
) -> dict[str, Any]:
    """Pide una corrida y espera su resultado: la resuelve este proceso si puede entrenar; si no,
    el ``worker``."""
    ahora = reloj.ahora()
    async with bd.transaccion() as sesion:
        corrida = await solicitar(sesion, semana_inicio, ahora)
    corrida_id = UUID(corrida["id"])
    if puede_entrenar():
        await procesar_pendientes(bd, reloj)
    return await esperar(bd, corrida_id, limite_seg)


async def hay_historial(bd: BaseDatos) -> bool:
    async with bd.transaccion() as sesion:
        return await repositorio.hay_historial(sesion)


# --- resolver las pendientes (worker) ------------------------------------------------------------


async def _leer_datos(sesion: AsyncSession, semana_inicio: date, ahora: datetime) -> dominio.Datos:
    desde = datetime.combine(semana_inicio, hora_del_dia(0), tzinfo=dominio.ZONA)
    filas = await catalogo.funciones_para_pronostico(sesion, desde, desde + timedelta(days=7))
    precios = {} if _precios_adulto is None else await _precios_adulto(sesion, filas, ahora)
    futuras = []
    for f in filas:
        inicio = f.inicia_en.astimezone(dominio.ZONA)
        futuras.append(
            dominio.FuncionFutura(
                id=f.id,
                fecha=inicio.date(),
                hora=inicio.time(),
                sede_id=f.sede_id,
                sala_tipo=f.sala_tipo,
                formato=f.formato,
                genero=f.generos[0] if f.generos else None,
                semanas_desde_estreno=dominio.semanas_desde_estreno(inicio.date(), f.estreno_en),
                popularidad=float(f.popularidad_estimada),
                es_feriado=False,  # sin lista de feriados (duda 315)
                precio_centimos=precios.get(f.id),
                capacidad=f.capacidad,
            )
        )
    sedes = sorted(
        set(await repositorio.sedes_con_dulceria(sesion)) | {f.sede_id for f in futuras}, key=str
    )
    return dominio.Datos(
        historial=await repositorio.historial_funcion(sesion),
        dulceria=await repositorio.historial_dulceria(sesion),
        productos=await repositorio.productos(sesion),
        sedes=sedes,
        futuras=futuras,
        semana_inicio=semana_inicio,
    )


def _entrenar(datos: dominio.Datos) -> dominio.Resultado:
    # Import tardio: solo el proceso con el extra llega aqui (E03 §2).
    from kuntur.pronostico import modelo

    return modelo.entrenar_y_predecir(datos)


async def _procesar(bd: BaseDatos, reloj: Reloj, corrida_id: UUID, semana_inicio: date) -> str:
    inicio = time.perf_counter()
    try:
        async with bd.transaccion() as sesion:
            datos = await _leer_datos(sesion, semana_inicio, reloj.ahora())
        resultado = await asyncio.to_thread(_entrenar, datos)
        async with bd.transaccion() as sesion:
            if await repositorio.terminar(
                sesion, corrida_id, "completada", reloj.ahora(), resultado.metricas,
                resultado.supera_linea_base,
            ):  # fmt: skip
                await repositorio.insertar_pronosticos(
                    sesion, corrida_id, resultado.funciones, resultado.dulceria
                )
    except Exception as exc:
        # E09 §15.3 paso 4: se guarda igual, con supera_linea_base = false. Solo el tipo de error:
        # nada de filas ni de datos en el registro.
        _registro.exception("corrida_pronostico_fallida", corrida_id=str(corrida_id))
        async with bd.transaccion() as sesion:
            await repositorio.terminar(
                sesion, corrida_id, "fallida", reloj.ahora(),
                {"error": type(exc).__name__, "pliegues": []}, False,
            )  # fmt: skip
        return "fallida"
    _registro.info(
        "corrida_pronostico_completada",
        corrida_id=str(corrida_id),
        semana_inicio=semana_inicio.isoformat(),
        supera_linea_base=resultado.supera_linea_base,
        mape_modelo=resultado.metricas.get("mape_modelo"),
        mape_linea_base=resultado.metricas.get("mape_linea_base"),
        reutilizado=resultado.metricas["modelo"]["reutilizado"],
        funciones=len(resultado.funciones),
        duracion_ms=round((time.perf_counter() - inicio) * 1000),
    )
    return "completada"


async def procesar_pendientes(bd: BaseDatos, reloj: Reloj) -> int:
    """Resuelve las corridas pendientes, de la mas antigua a la mas nueva. Devuelve cuantas."""
    hechas = 0
    while True:
        async with bd.transaccion() as sesion:
            fila = await repositorio.siguiente_pendiente(sesion)
        if fila is None:
            return hechas
        await _procesar(bd, reloj, fila.id, fila.semana_inicio)
        hechas += 1


# --- rutas (E07 §14) -----------------------------------------------------------------------------


async def listar_corridas(sesion: AsyncSession) -> dict[str, Any]:
    return {
        "items": [vista_corrida(f) for f in await repositorio.corridas(sesion, LIMITE_CORRIDAS)]
    }


async def pedir_corrida(
    sesion: AsyncSession, semana_inicio: date, ahora: datetime
) -> dict[str, Any]:
    if not dominio.es_jueves(semana_inicio):
        raise ErrorDeNegocio(
            "VALIDACION",
            "La semana de cine empieza un jueves.",
            errores=[{"campo": "semana_inicio", "mensaje": "Debe ser un jueves"}],
        )
    return {"corrida": await solicitar(sesion, semana_inicio, ahora)}


def _alcance(usuario: Usuario, sede_id: UUID | None) -> UUID | None:
    """Operaciones: solo su sede (``SIN_PERMISO`` con otra); gerencia: la pedida o todas."""
    if sede_id is None:
        sede_id = usuario.sede_id
    exigir_sede(usuario, dominio.PERMISO, sede_id)
    return sede_id


async def funciones_de_semana(
    sesion: AsyncSession, usuario: Usuario, semana_inicio: date, sede_id: UUID | None
) -> dict[str, Any]:
    """``{corrida, items}`` de la ultima corrida completada de esa semana (``corrida: null`` si no
    hay). La sede de cada funcion sale de la base (E10 §3)."""
    sede_id = _alcance(usuario, sede_id)
    corrida = await repositorio.ultima_completada(sesion, semana_inicio)
    if corrida is None:
        return {"corrida": None, "items": []}
    filas = await repositorio.filas_funcion(sesion, corrida.id)
    detalle = await catalogo.funciones_para_entradas(sesion, [f.funcion_id for f in filas])
    items = []
    for f in filas:
        d = detalle.get(f.funcion_id)
        if d is None or (sede_id is not None and d.sede_id != sede_id):
            continue
        items.append(
            {
                "funcion_id": str(f.funcion_id),
                "sede_id": str(d.sede_id),
                "pelicula_titulo": d.pelicula_titulo,
                "inicia_en": en_lima(d.inicia_en),
                "capacidad": d.capacidad,
                "entradas_esperadas": str(f.entradas_esperadas),
                "ocupacion_esperada": str(f.ocupacion_esperada),
            }
        )
    items.sort(key=lambda i: (i["inicia_en"], i["funcion_id"]))
    return {"corrida": vista_corrida(corrida, con_metricas=False), "items": items}


async def dulceria_de_semana(
    sesion: AsyncSession, usuario: Usuario, semana_inicio: date, sede_id: UUID | None
) -> dict[str, Any]:
    sede_id = _alcance(usuario, sede_id)
    corrida = await repositorio.ultima_completada(sesion, semana_inicio)
    if corrida is None:
        return {"corrida": None, "items": []}
    filas = await repositorio.filas_dulceria(sesion, corrida.id, sede_id)
    return {
        "corrida": vista_corrida(corrida, con_metricas=False),
        "items": [
            {
                "sede_id": str(f.sede_id),
                "fecha": f.fecha.isoformat(),
                "producto": f.producto,
                "unidades_esperadas": str(f.unidades_esperadas),
            }
            for f in filas
        ],
    }


# --- para otros modulos ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Esperado:
    ocupacion: Decimal
    entradas: Decimal


async def esperados(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> dict[UUID, Esperado]:
    """Ocupacion y entradas esperadas de la ultima corrida disponible (las que precios usa)."""
    return {
        f.funcion_id: Esperado(f.ocupacion_esperada, f.entradas_esperadas)
        for f in await repositorio.esperados(sesion, funcion_ids)
    }


async def ocupaciones_esperadas(
    sesion: AsyncSession, funcion_ids: Sequence[UUID]
) -> dict[UUID, Decimal]:
    return {k: v.ocupacion for k, v in (await esperados(sesion, funcion_ids)).items()}


async def ocupacion_esperada(sesion: AsyncSession, funcion_id: UUID) -> Decimal | None:
    """E03 §5."""
    return (await ocupaciones_esperadas(sesion, [funcion_id])).get(funcion_id)


async def cargar_historial(
    sesion: AsyncSession,
    *,
    productos: Sequence[tuple[UUID, str, str]],
    funciones: Sequence[tuple[Any, ...]],
    dulceria: Sequence[tuple[Any, ...]],
) -> None:
    """La semilla (V03 §3.6): productos de dulceria e historial sintetico, con ``COPY``."""
    await repositorio.cargar_historial(sesion, productos, funciones, dulceria)


async def quitar_funciones(
    sesion: AsyncSession, corrida_id: UUID, funcion_ids: Sequence[UUID]
) -> None:
    """La semilla: las funciones con alias no tienen pronostico (V03 §3.6)."""
    await repositorio.quitar_funciones(sesion, corrida_id, funcion_ids)


@dataclass(frozen=True)
class PronosticoPanel:
    """Para el panel: por funcion, lo esperado y el ``id`` de su corrida; y las corridas usadas
    (``vista_corrida`` sin metricas), por ``id``."""

    por_funcion: dict[UUID, tuple[Esperado, str]]
    corridas: dict[str, dict[str, Any]]


async def para_panel(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> PronosticoPanel:
    """Para ``pronostico_vs_real`` del panel (RF-GER-12; E09 §15.3 paso 4: el panel muestra una
    corrida que no supera la linea base). Por funcion, la ultima corrida completada de su semana,
    como ``GET /admin/pronosticos/funciones``; no la que usan los precios (duda 339)."""
    por_funcion: dict[UUID, tuple[Esperado, str]] = {}
    corridas: dict[str, dict[str, Any]] = {}
    for f in await repositorio.ultimas_de_su_semana(sesion, funcion_ids):
        corrida = corridas.setdefault(str(f.id), vista_corrida(f, con_metricas=False))
        por_funcion[f.funcion_id] = (
            Esperado(f.ocupacion_esperada, f.entradas_esperadas),
            corrida["id"],
        )
    return PronosticoPanel(por_funcion, corridas)
