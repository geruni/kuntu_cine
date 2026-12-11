"""Proceso ``worker``: una tarea ``asyncio`` por trabajo de E02 §9 (E03 §9).

- **Errores aislados:** cada trabajo captura sus errores, los registra y sigue en el siguiente
  ciclo; la falla de uno no detiene a los demas.
- **Trabajos por intervalo:** corren cada ``cada_seg``. Si la funcion devuelve ``True`` (quedo
  trabajo, como un lote lleno de ``despachar_outbox``) se repite sin esperar.
- **Trabajos de hora fija** (hora de ``America/Lima``): en cada revision se calcula la ultima hora
  programada que ya paso; si es posterior a ``ejecucion_trabajo.ultima_ejecucion_en``, el trabajo
  corre y se guarda esa hora programada (no la real). Asi, si el proceso estuvo detenido, el
  trabajo corre al despertar, **una sola vez** aunque se hayan perdido varias horas.
- **Pedidos entre revisiones** (T-049): un trabajo de hora fija puede tener ademas una funcion
  ``atender`` que corre en cada revision, cada ``revision_seg``. ``pronostico_semanal`` la usa para
  resolver las corridas que deja la API, que no entrena (duda 333).
- El reloj de negocio se sincroniza al inicio de cada ciclo (E03 §7.4).

Todos los trabajos son idempotentes: si por error hubiera dos ``worker``, el resultado sigue siendo
correcto (E03 §9 regla 2). Por eso no se toma un bloqueo mientras corre un trabajo: un trabajo de
hora fija puede llamar a un sistema externo y no debe hacerlo con una transaccion abierta.
"""

import asyncio
import contextlib
import signal
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from time import perf_counter
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.antifraude import eventos as eventos_antifraude
from kuntur.antifraude import fachada as antifraude
from kuntur.aprobaciones import fachada as aprobaciones
from kuntur.auditoria import fachada as auditoria
from kuntur.cartelera import fachada as cartelera
from kuntur.catalogo import fachada as catalogo
from kuntur.compras import eventos as eventos_compras
from kuntur.compras import fachada as compras
from kuntur.comprobantes import eventos as eventos_comprobantes
from kuntur.comprobantes import fachada as comprobantes
from kuntur.cortesias import fachada as cortesias
from kuntur.entradas import eventos as eventos_entradas
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.notificaciones import eventos as eventos_notificaciones
from kuntur.notificaciones import fachada as notificaciones
from kuntur.pagos import fachada as pagos
from kuntur.plataforma import metricas, outbox, registros, telemetria, vivo
from kuntur.plataforma import redis as kc_redis
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import Config, obtener_config
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.reloj import Reloj
from kuntur.precios import fachada as precios
from kuntur.pronostico import fachada as pronostico
from kuntur.reclamos import fachada as reclamos
from kuntur.reventa import fachada as reventa

ZONA = ZoneInfo("America/Lima")
REVISION_HORA_FIJA_SEG = 30.0
# E03 §9 fija 5 conexiones para el worker; el desborde deja que los 10 eventos en paralelo de
# despachar_outbox (E03 §7.2) tengan cada uno su conexion sin dejar sin ninguna a otros trabajos.
CONEXIONES = 5
CONEXIONES_DESBORDE = 10

_registro = structlog.get_logger("kuntur.worker")


@dataclass
class ContextoTrabajo:
    bd: BaseDatos
    reloj: Reloj
    fallas: PuntosDeFalla
    redis: Any
    config: Config | None = None
    extras: dict[str, Any] = field(default_factory=dict)


FuncionTrabajo = Callable[[ContextoTrabajo], Awaitable[bool | None]]


@dataclass(frozen=True)
class Diaria:
    hora: time

    def ultima_hasta(self, ahora: datetime) -> datetime:
        """Ultima hora programada ``<= ahora`` (en UTC)."""
        local = ahora.astimezone(ZONA)
        candidata = datetime.combine(local.date(), self.hora, ZONA)
        if candidata > local:
            candidata -= timedelta(days=1)
        return candidata.astimezone(ahora.tzinfo)


@dataclass(frozen=True)
class Semanal:
    dia: int  # 0 = lunes
    hora: time

    def ultima_hasta(self, ahora: datetime) -> datetime:
        local = ahora.astimezone(ZONA)
        dias_atras = (local.weekday() - self.dia) % 7
        candidata = datetime.combine(local.date() - timedelta(days=dias_atras), self.hora, ZONA)
        if candidata > local:
            candidata -= timedelta(days=7)
        return candidata.astimezone(ahora.tzinfo)


Programacion = Diaria | Semanal


@dataclass(frozen=True)
class Trabajo:
    nombre: str
    funcion: FuncionTrabajo
    cada_seg: float | None = None
    programacion: Programacion | None = None
    atender: FuncionTrabajo | None = None  # solo con programacion: corre en cada revision
    revision_seg: float | None = None  # cada cuanto se revisa uno de hora fija

    def __post_init__(self) -> None:
        if (self.cada_seg is None) == (self.programacion is None):
            raise ValueError("un trabajo tiene intervalo o programacion, no ambos")
        if self.programacion is None and (self.atender or self.revision_seg):
            raise ValueError("atender y revision_seg son de los trabajos de hora fija")


async def registrar_ejecucion(
    sesion: AsyncSession, nombre: str, programada: datetime, ahora: datetime
) -> None:
    """Deja constancia de que ya se cubrio la hora ``programada`` (nunca retrocede)."""
    await sesion.execute(
        text(
            "INSERT INTO ejecucion_trabajo "
            "(nombre, ultima_ejecucion_en, ultimo_resultado, actualizado_en) "
            "VALUES (:n, :programada, 'ok', :ahora) "
            "ON CONFLICT (nombre) DO UPDATE SET "
            "  ultima_ejecucion_en = GREATEST(ejecucion_trabajo.ultima_ejecucion_en, "
            "                                 EXCLUDED.ultima_ejecucion_en), "
            "  ultimo_resultado = 'ok', actualizado_en = EXCLUDED.actualizado_en"
        ),
        {"n": nombre, "programada": programada, "ahora": ahora},
    )


async def ejecutar_hora_fija(trabajo: Trabajo, ctx: ContextoTrabajo) -> bool:
    """Corre el trabajo si le toca. Devuelve si corrio."""
    assert trabajo.programacion is not None  # noqa: S101
    ahora = ctx.reloj.ahora()
    programada = trabajo.programacion.ultima_hasta(ahora)
    async with ctx.bd.transaccion() as sesion:
        ultima = (
            await sesion.execute(
                text("SELECT ultima_ejecucion_en FROM ejecucion_trabajo WHERE nombre = :n"),
                {"n": trabajo.nombre},
            )
        ).scalar_one_or_none()
    if ultima is not None and ultima >= programada:
        return False

    try:
        await trabajo.funcion(ctx)
    except Exception:
        metricas.m().trabajo_errores.add(1, {"trabajo": trabajo.nombre})
        _registro.exception("trabajo_fallo", trabajo=trabajo.nombre)
        # No se avanza la hora cubierta: se reintenta en la siguiente revision. Si ya habia fila,
        # se deja constancia del error para la alerta.
        async with ctx.bd.transaccion() as sesion:
            await sesion.execute(
                text(
                    "UPDATE ejecucion_trabajo SET ultimo_resultado = 'error', "
                    "actualizado_en = :ahora WHERE nombre = :n"
                ),
                {"n": trabajo.nombre, "ahora": ctx.reloj.ahora()},
            )
        return True

    async with ctx.bd.transaccion() as sesion:
        await registrar_ejecucion(sesion, trabajo.nombre, programada, ctx.reloj.ahora())
    _registro.info("trabajo_hora_fija_ejecutado", trabajo=trabajo.nombre)
    return True


async def _esperar(detener: asyncio.Event, segundos: float) -> None:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(detener.wait(), timeout=segundos)


async def _bucle(trabajo: Trabajo, ctx: ContextoTrabajo, detener: asyncio.Event) -> None:
    etiqueta = {"trabajo": trabajo.nombre}
    with structlog.contextvars.bound_contextvars(trabajo=trabajo.nombre):
        while not detener.is_set():
            seguir = False
            inicio = perf_counter()
            try:
                await ctx.reloj.sincronizar()
                if trabajo.programacion is not None:
                    corrio = await ejecutar_hora_fija(trabajo, ctx)
                    if corrio:  # solo cuenta la vez que de verdad corrio (no cada revision)
                        metricas.m().trabajo_duracion.record(perf_counter() - inicio, etiqueta)
                    if trabajo.atender is not None:
                        await trabajo.atender(ctx)
                else:
                    seguir = bool(await trabajo.funcion(ctx))
                    metricas.m().trabajo_duracion.record(perf_counter() - inicio, etiqueta)
            except Exception:
                metricas.m().trabajo_errores.add(1, etiqueta)
                metricas.m().trabajo_duracion.record(perf_counter() - inicio, etiqueta)
                _registro.exception("trabajo_fallo", trabajo=trabajo.nombre)
            if seguir:
                await asyncio.sleep(0)  # cede el bucle a los demas trabajos
            else:
                espera = trabajo.cada_seg or trabajo.revision_seg or REVISION_HORA_FIJA_SEG
                await _esperar(detener, espera)


# --- medidores que leen la base (E11 §6.2) -----------------------------------------------------

MEDIDORES_CADA_SEG = 10.0  # igual que la exportacion: un valor nuevo por cada envio
_ESTADO_CORTACIRCUITOS = {"cerrado": 0, "semiabierto": 1, "abierto": 2}


async def actualizar_medidores(ctx: ContextoTrabajo) -> None:
    """Calcula ``kc_apartados_activos``, ``kc_compras_atascadas``, ``kc_outbox_*``, ``kc_fila_*`` y
    ``kc_cortacircuitos_estado``. Solo lee, con ``:ahora`` del reloj de negocio, y cada modulo lee
    lo suyo por su ``fachada``: correrlo dos veces (o desde dos ``worker``) da lo mismo.

    No es un trabajo de E02 §9 (no tiene nombre canonico ni ``ejecucion_trabajo``): es parte de la
    exportacion de metricas. Una lectura que falla no borra las demas ni el ultimo valor."""
    ahora = ctx.reloj.ahora()
    instrumentos = metricas.m()
    try:
        async with ctx.bd.transaccion() as sesion:
            activos = await inventario.contar_apartados_activos(sesion, ahora)
            atascadas = await compras.medir_atascadas(sesion, ahora)
            pendientes, retraso = await outbox.medidas(sesion, ahora)
            en_fila = await fila.medidas(sesion, ctx.redis, ahora)
        instrumentos.fijar("kc_apartados_activos", [(activos, {})])
        instrumentos.fijar(
            "kc_compras_atascadas", [(n, {"estado": e}) for e, n in atascadas.items()]
        )
        instrumentos.fijar("kc_outbox_pendientes", [(pendientes, {})])
        instrumentos.fijar("kc_outbox_retraso_seg", [(retraso, {})])
        instrumentos.fijar("kc_fila_en_espera", [(v[0], {"ambito": a}) for a, v in en_fila.items()])
        instrumentos.fijar("kc_fila_activos", [(v[1], {"ambito": a}) for a, v in en_fila.items()])
    except Exception:
        _registro.exception("medidores_fallo")
    servicio_pagos: pagos.ServicioPagos | None = ctx.extras.get("pagos")
    if servicio_pagos is not None:
        estado = await servicio_pagos.cortacircuitos.estado()
        instrumentos.fijar(
            "kc_cortacircuitos_estado",
            [(_ESTADO_CORTACIRCUITOS[estado], {"nombre": servicio_pagos.cortacircuitos.nombre})],
        )


async def medidores(ctx: ContextoTrabajo, detener: asyncio.Event) -> None:
    while not detener.is_set():
        await actualizar_medidores(ctx)
        await _esperar(detener, MEDIDORES_CADA_SEG)


async def correr(trabajos: Sequence[Trabajo], ctx: ContextoTrabajo, detener: asyncio.Event) -> None:
    """Corre todos los trabajos hasta que se pida detener."""
    tareas = [asyncio.create_task(_bucle(t, ctx, detener), name=t.nombre) for t in trabajos]
    await detener.wait()
    for tarea in tareas:
        tarea.cancel()
    await asyncio.gather(*tareas, return_exceptions=True)


# --- Trabajos de E02 §9 que ya existen -------------------------------------------------------


async def despachar_outbox(ctx: ContextoTrabajo) -> bool:
    despachador: outbox.Despachador = ctx.extras["despachador"]
    return await despachador.ciclo()


HORA_ANCLA = Diaria(time(0, 5))  # E02 §9


async def ancla_auditoria(ctx: ContextoTrabajo) -> None:
    """Ancla el dia que cerro (hora de Lima) con su ultimo registro y lo envia por correo a los
    ``admin_ti`` (E09 §12), todo en una transaccion: el correo sale de ``correo_saliente`` y una
    segunda ejecucion del mismo dia no crea otra ancla ni otro correo."""
    ahora = ctx.reloj.ahora()
    programada = HORA_ANCLA.ultima_hasta(ahora).astimezone(ZONA)
    fecha = programada.date() - timedelta(days=1)
    cierre = datetime.combine(programada.date(), time(0, 0), ZONA)
    async with ctx.bd.transaccion() as sesion:
        ancla = await auditoria.anclar(sesion, fecha, cierre, ahora)
        if ancla is None:
            return
        await notificaciones.enviar_correo_a_rol(
            sesion,
            "admin_ti",
            "ancla_auditoria",
            {"fecha": ancla.fecha.isoformat(), "seq_hasta": ancla.seq_hasta,
             "hash": ancla.hash.hex()},
            f"ancla_auditoria:{ancla.fecha.isoformat()}",
            ahora,
        )  # fmt: skip


HORA_CONCILIACION = Diaria(time(3, 0))  # E02 §9


async def conciliacion_diaria(ctx: ContextoTrabajo) -> None:
    """El dia anterior a la ultima hora programada (E09 §5.7). Si la pasarela no responde, el
    error sale y ``ejecutar_hora_fija`` no avanza la hora: se reintenta en la siguiente revision."""
    servicio: pagos.ServicioPagos | None = ctx.extras.get("pagos")
    if servicio is None:
        _registro.warning("conciliacion_diaria_sin_pasarela")
        return
    programada = HORA_CONCILIACION.ultima_hasta(ctx.reloj.ahora()).astimezone(ZONA)
    await pagos.conciliar_dia(ctx.bd, ctx.reloj, servicio, programada.date() - timedelta(days=1))


HORA_RECLAMOS = Diaria(time(8, 0))  # E02 §9
HORA_PRONOSTICO = Semanal(0, time(3, 0))  # E02 §9: lunes 03:00
# La API deja corridas pendientes (duda 333): el reinicio de la semilla espera la suya.
REVISION_PRONOSTICO_SEG = 1.0


def trabajos_del_sistema() -> list[Trabajo]:
    # Los demas trabajos de E02 §9 se suman en la tarea que los implementa.
    return [
        Trabajo("despachar_outbox", despachar_outbox, cada_seg=1.0),
        Trabajo("ancla_auditoria", ancla_auditoria, programacion=HORA_ANCLA),
        Trabajo("conciliacion_diaria", conciliacion_diaria, programacion=HORA_CONCILIACION),
        Trabajo("vigilar_reclamos", reclamos.vigilar_reclamos, programacion=HORA_RECLAMOS),
        Trabajo(
            "pronostico_semanal",
            pronostico.pronostico_semanal,
            programacion=HORA_PRONOSTICO,
            atender=pronostico.atender_corridas,
            revision_seg=REVISION_PRONOSTICO_SEG,
        ),
        Trabajo("actualizar_estados_funcion", catalogo.actualizar_estados_funcion, cada_seg=60.0),
        Trabajo("expirar_apartados", compras.expirar_apartados, cada_seg=5.0),
        Trabajo("conciliar_pagos", compras.conciliar_pagos, cada_seg=60.0),
        Trabajo("procesar_reembolsos", pagos.procesar_reembolsos, cada_seg=30.0),
        Trabajo("emitir_comprobantes", comprobantes.emitir_comprobantes, cada_seg=2.0),
        Trabajo("enviar_correos", notificaciones.enviar_correos, cada_seg=2.0),
        Trabajo("vencer_entradas", entradas.vencer_entradas, cada_seg=300.0),
        Trabajo("admitir_fila", fila.admitir_fila, cada_seg=1.0),
        Trabajo("expirar_ofertas_reventa", reventa.expirar_ofertas_reventa, cada_seg=60.0),
        Trabajo(
            "resolver_opciones_cancelacion", compras.resolver_opciones_cancelacion, cada_seg=600.0
        ),
    ]


async def _entradas_vivas(sesion: AsyncSession, cuenta_id: UUID, funcion_id: UUID) -> int:
    return await entradas.vivas_de_cuenta(sesion, cuenta_id, [funcion_id])


def crear_contexto(config: Config) -> ContextoTrabajo:
    bd = BaseDatos(
        config.bd_url.get_secret_value(), tamano=CONEXIONES, desborde=CONEXIONES_DESBORDE
    )
    cliente_redis = kc_redis.crear_cliente(config.redis_url)
    reloj = Reloj(con_desfase=config.es_entorno_de_prueba, lector=cliente_redis)
    fallas = PuntosDeFalla(
        habilitado=config.es_entorno_de_prueba, variable=config.fallas, almacen=cliente_redis
    )
    ctx = ContextoTrabajo(bd=bd, reloj=reloj, fallas=fallas, redis=cliente_redis, config=config)
    telemetria.instrumentar_motor(bd.motor)
    metricas.m().fuente(
        "kc_bd_conexiones_en_uso",
        lambda: [(bd.motor.pool.checkedout(), {"proceso": "worker"})],  # type: ignore[attr-defined]
    )
    ctx.extras["despachador"] = outbox.Despachador(bd, reloj, fallas)
    eventos_compras.registrar()
    eventos_entradas.registrar()
    # La conciliacion cobra, consulta y emite como la API: la misma pasarela y los mismos
    # cifradores (las entradas se firman con la llave de entradas).
    ctx.extras["pagos"] = pagos.crear_servicio_pagos(config, cliente_redis, reloj)
    ctx.extras["cifrador_entradas"] = entradas.crear_cifrador(config)
    cifrador_datos = Cifrador(config.llave_datos())
    ctx.extras["cifrador_datos"] = cifrador_datos
    ctx.extras["comprobantes"] = comprobantes.crear_proveedor(config)
    comprobantes.configurar(
        cifrador_datos, compras.datos_para_comprobante(cifrador_datos), compras.cuenta_de_compra
    )
    eventos_comprobantes.registrar()
    ctx.extras["vivo"] = vivo.Vivo(cliente_redis)
    ctx.extras["correo"] = notificaciones.crear_servicio_correo(config)
    notificaciones.configurar(
        cifrador_datos,
        ctx.extras["vivo"],
        config.url_publica,
        compras.cuenta_de_compra,
        {
            "compra": compras.contexto_correo,
            "comprobante": comprobantes.contexto_correo,
            "oferta": reventa.contexto_correo,
            "opcion": compras.contexto_correo_opcion,
            "cortesia": cortesias.contexto_correo(reloj),
            "reclamo": reclamos.contexto_correo,
        },
        correo_de_compra=compras.correo_de_compra,
        reclamante=reclamos.reclamante_de,
    )
    eventos_notificaciones.registrar()
    # T-042 (E03 §7.3): el resolutor de cortesia_masiva tambien aqui, como el de precios; el
    # correo cortesia_emitida lo arma este proceso (enviar_correos) con la llave de entradas.
    cortesias.configurar(ctx.extras["cifrador_entradas"], ctx.extras["vivo"])
    aprobaciones.registrar_resolutor(cortesias.TIPO_SOLICITUD, cortesias.resolver_masiva)
    # Registros de E03 §7.3 que la vista de la compra y de la entrada necesitan tambien aqui.
    entradas.registrar_resumen_funciones(cartelera.resumenes)
    entradas.registrar_codigos_compra(compras.codigos_de)
    compras.registrar_resumen_funciones(cartelera.resumenes)
    # Reventa (E03 §7.3): el paso B de conciliar_pagos vuelve a emitir compras de reventa.
    compras.registrar_finalizador(reventa.ORIGEN, reventa.finalizar)
    entradas.registrar_ofertas_de_entradas(reventa.ofertas_de_entradas)
    reventa.registrar_resumen_funciones(cartelera.resumenes)
    # T-041: la cancelacion (suscriptor de funcion.cancelada) tambien corre aqui.
    compras.registrar_retiro_reventa(reventa.retirar_de_funcion)
    # T-043: los suscriptores de antifraude (R2 a R6) corren aqui; leen con las mismas fuentes.
    antifraude.configurar(antifraude.crear_entorno(bd, cliente_redis, reloj, config.llave_indice()))
    antifraude.registrar_fuentes(
        rechazos_pago=compras.rechazos_de_cuenta,
        compras_completadas=compras.completadas_desde,
        entradas_vivas=_entradas_vivas,
        ofertas_publicadas=reventa.ofertas_publicadas_desde,
    )
    eventos_antifraude.registrar()
    # T-049 (E03 §7.3): la variable "precio relativo" del pronostico sale del motor de precios.
    pronostico.registrar_precios_adulto(precios.adultos_sin_pronostico)
    compras.configurar_cancelacion(
        compras.Entorno(
            bd=bd,
            reloj=reloj,
            fallas=fallas,
            redis=cliente_redis,
            pagos=ctx.extras["pagos"],
            cifrador_entradas=ctx.extras["cifrador_entradas"],
            cifrador_datos=cifrador_datos,
            vivo=ctx.extras["vivo"],
        )
    )
    return ctx


async def ejecutar(config: Config, detener: asyncio.Event) -> None:
    """Crea el contexto y corre los trabajos hasta que ``detener`` se active.

    Lo usan el proceso ``worker`` (``principal``) y la API en modo ``todo`` (nube gratuita, E11 §3),
    donde el ``worker`` es una tarea dentro del proceso de la API.
    """
    ctx = crear_contexto(config)
    _registro.info("worker_iniciado")
    tarea_medidores = asyncio.create_task(medidores(ctx, detener), name="medidores")
    try:
        await correr(trabajos_del_sistema(), ctx, detener)
    finally:
        tarea_medidores.cancel()
        await asyncio.gather(tarea_medidores, return_exceptions=True)
        servicio_pagos = ctx.extras.get("pagos")
        if servicio_pagos is not None:
            await servicio_pagos.cerrar()
        proveedor = ctx.extras.get("comprobantes")
        if proveedor is not None:
            await proveedor.cerrar()
        await ctx.bd.cerrar()
        await ctx.redis.aclose()
        _registro.info("worker_detenido")


async def principal() -> None:
    config = obtener_config()
    registros.configurar(proceso="worker", entorno=config.entorno)
    telemetria.configurar(
        config.otel_endpoint,
        servicio="kuntur-worker",
        proceso="worker",
        compras_siempre=config.entorno != "demo",
    )
    detener = asyncio.Event()
    bucle = asyncio.get_running_loop()
    for senal in (signal.SIGTERM, signal.SIGINT):
        bucle.add_signal_handler(senal, detener.set)
    await ejecutar(config, detener)


if __name__ == "__main__":
    asyncio.run(principal())
