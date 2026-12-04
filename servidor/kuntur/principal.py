"""Crea la aplicacion FastAPI y conecta los routers de cada modulo (E04 §1)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import structlog
from fastapi import Depends, FastAPI
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import ASGIApp, Receive, Scope, Send

from kuntur.antifraude import eventos as eventos_antifraude
from kuntur.antifraude import fachada as antifraude
from kuntur.antifraude.router import router as router_antifraude
from kuntur.aprobaciones import fachada as aprobaciones
from kuntur.aprobaciones.router import router as router_aprobaciones
from kuntur.caja import fachada as caja
from kuntur.caja.router import router as router_caja
from kuntur.cartelera import fachada as cartelera
from kuntur.cartelera.mapa import autorizador_funcion
from kuntur.cartelera.router import router as router_cartelera
from kuntur.catalogo import fachada as catalogo
from kuntur.catalogo.router import router as router_catalogo
from kuntur.compras import eventos as eventos_compras
from kuntur.compras import fachada as compras
from kuntur.compras.router import router as router_compras
from kuntur.comprobantes import eventos as eventos_comprobantes
from kuntur.comprobantes import fachada as comprobantes
from kuntur.comprobantes.router import router as router_comprobantes
from kuntur.cortesias import fachada as cortesias
from kuntur.cortesias.router import router as router_cortesias
from kuntur.cuentas import fachada as cuentas
from kuntur.cuentas.router import router as router_cuentas
from kuntur.entradas import eventos as eventos_entradas
from kuntur.entradas import fachada as entradas
from kuntur.entradas.router import router as router_entradas
from kuntur.fila.router import router as router_fila
from kuntur.ingreso import fachada as ingreso
from kuntur.ingreso.router import router as router_ingreso
from kuntur.inventario import fachada as inventario
from kuntur.inventario.router import router as router_inventario
from kuntur.notificaciones import eventos as eventos_notificaciones
from kuntur.notificaciones import fachada as notificaciones
from kuntur.notificaciones.router import router as router_notificaciones
from kuntur.pagos import fachada as pagos
from kuntur.pagos.router import router as router_pagos
from kuntur.parametros.router import router as router_parametros
from kuntur.plataforma import errores, metricas, registros, salud, telemetria, vivo
from kuntur.plataforma import redis as kc_redis
from kuntur.plataforma.bd import BaseDatos, grupo_por_proceso
from kuntur.plataforma.config import Config, obtener_config
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.descarte import MiddlewareDescarte
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.limites import MiddlewareLimiteCuerpo
from kuntur.plataforma.reloj import Reloj
from kuntur.precios import fachada as precios
from kuntur.precios.router import router as router_precios
from kuntur.pronostico import fachada as pronostico
from kuntur.pronostico.router import router as router_pronostico
from kuntur.reclamos import fachada as reclamos
from kuntur.reclamos.router import router as router_reclamos
from kuntur.reportes.router import router as router_reportes
from kuntur.reventa import fachada as reventa
from kuntur.reventa.router import router as router_reventa
from kuntur.worker import ejecutar as ejecutar_worker

PREFIJO_API = "/api/v1"  # E07 §1

_registro = structlog.get_logger("kuntur.principal")


class MiddlewareReloj:
    """Refresca el desfase del reloj de prueba al empezar cada peticion (E03 §7.4)."""

    def __init__(self, app: ASGIApp, reloj: Reloj) -> None:
        self.app = app
        self.reloj = reloj

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            try:
                await self.reloj.sincronizar()
            except Exception:
                # Sin Redis se sigue con el ultimo desfase conocido; /salud/listo ya avisa la caida.
                _registro.warning("reloj_sin_sincronizar")
        await self.app(scope, receive, send)


def _registrar_reventa() -> None:
    """E03 §7.3: reventa (N7) termina las compras de su origen (compras, N6), da la oferta de una
    entrada (entradas, N5) y usa el ``funcion_resumen`` de cartelera (hermana en N7). Lo llaman
    la API y el ``worker`` (el paso B de ``conciliar_pagos`` tambien emite)."""
    compras.registrar_finalizador(reventa.ORIGEN, reventa.finalizar)
    entradas.registrar_ofertas_de_entradas(reventa.ofertas_de_entradas)
    reventa.registrar_resumen_funciones(cartelera.resumenes)
    # T-041 (duda 248): la cancelacion de una funcion retira las ofertas de cada compra en su
    # transaccion, antes de anular sus entradas (E05 §2.2, CB-06).
    compras.registrar_retiro_reventa(reventa.retirar_de_funcion)


def _registrar_antifraude(config: Config, bd: BaseDatos, redis: Any, reloj: Reloj) -> None:
    """T-043 (E03 §7.3): antifraude (N2) lee los hechos de R2 a R6 de los modulos de encima, y
    cuentas (N1) le pide R1 y los limites por cuenta y por correo sin importarlo."""
    antifraude.configurar(antifraude.crear_entorno(bd, redis, reloj, config.llave_indice()))
    antifraude.registrar_fuentes(
        rechazos_pago=compras.rechazos_de_cuenta,
        compras_completadas=compras.completadas_desde,
        entradas_vivas=_entradas_vivas,
        ofertas_publicadas=reventa.ofertas_publicadas_desde,
    )
    eventos_antifraude.registrar()
    cuentas.registrar_vigilancia(antifraude.VigilanciaAntifraude())


async def _entradas_vivas(sesion: AsyncSession, cuenta_id: UUID, funcion_id: UUID) -> int:
    return await entradas.vivas_de_cuenta(sesion, cuenta_id, [funcion_id])


def _registrar_titular(
    entorno_compras: compras.Entorno, cifrador_entradas: Cifrador, entorno_reclamos: Any
) -> None:
    """T-048 (E03 §7.3, E10 §7.2): ``GET /yo/datos`` y ``DELETE /yo`` viven en cuentas (N1), pero
    las compras, las entradas, los reembolsos, los reclamos y la bandeja estan encima."""
    cuentas.registrar_parte_datos("compras", compras.parte_datos_titular(entorno_compras))
    cuentas.registrar_parte_datos("entradas", entradas.parte_datos(cifrador_entradas))
    cuentas.registrar_parte_datos("reclamos", reclamos.parte_datos(entorno_reclamos))
    cuentas.registrar_impedimento_borrado("entradas", entradas.impide_borrar)
    cuentas.registrar_impedimento_borrado("compras", compras.impide_borrar_cuenta)
    cuentas.registrar_limpieza_borrado("compras", compras.limpiar_cuenta_borrada)
    cuentas.registrar_limpieza_borrado("notificaciones", notificaciones.borrar_de_cuenta)


def crear_app(config: Config | None = None) -> FastAPI:
    config = config or obtener_config()
    registros.configurar(proceso=config.proceso, entorno=config.entorno)
    telemetria.configurar(
        config.otel_endpoint,
        servicio="kuntur-api",
        proceso="api",
        compras_siempre=config.entorno != "demo",
    )

    # Crear el motor y el cliente no abre conexiones: eso ocurre en la primera consulta.
    tamano, desborde = grupo_por_proceso(config.procesos_api)
    bd = BaseDatos(config.bd_url.get_secret_value(), tamano=tamano, desborde=desborde)
    cliente_redis = kc_redis.crear_cliente(config.redis_url)
    reloj = Reloj(con_desfase=config.es_entorno_de_prueba, lector=cliente_redis)
    fallas = PuntosDeFalla(
        habilitado=config.es_entorno_de_prueba, variable=config.fallas, almacen=cliente_redis
    )

    canal_vivo = vivo.Vivo(cliente_redis)
    servicio_pagos = pagos.crear_servicio_pagos(config, cliente_redis, reloj)

    # cuentas (N1) envia el codigo de acceso con el ServicioCorreo de notificaciones (N2): se lo
    # pasa principal, que si puede ver a ambos (E03 §4, §7.3).
    servicio_correo = notificaciones.crear_servicio_correo(config)
    enviador = (
        None if servicio_correo is None else notificaciones.enviador_de_codigos(servicio_correo)
    )
    entorno_cuentas = cuentas.crear_entorno(config, bd, cliente_redis, reloj, enviador)
    # Al crear funciones, catalogo (N2) crea asiento_funcion y aforo_funcion por medio de sus
    # modulos duenos, que estan por encima (E06 §3, E03 §7.3; duda 50).
    catalogo.registrar_al_crear_funciones(inventario.crear_asientos_de_funciones)
    catalogo.registrar_al_crear_funciones(ingreso.crear_aforos)
    # S-43: una sede sin precios base vigentes no crea funciones (precios esta sobre catalogo).
    catalogo.registrar_al_validar_funcion(precios.exigir_precio_base)
    # compras_afectadas de la cancelacion (E07 §12): las compras estan sobre catalogo.
    catalogo.registrar_contador_afectadas(compras.contar_afectadas)
    # La ocupacion de E09 §2.1 es de inventario, que esta sobre precios (simulacion, RF-GER-05).
    precios.registrar_fuente_ocupacion(inventario.ocupaciones)
    # T-049: la variable "precio relativo" del pronostico sale de precios, que esta encima.
    # La API solo entrena si tiene el extra pronostico (desarrollo); el worker, siempre.
    pronostico.registrar_precios_adulto(precios.adultos_sin_pronostico)
    caja.registrar_apartados_activos(inventario.apartados_activos_de_turno)
    aprobaciones.registrar_resolutor(precios.TIPO_SOLICITUD, precios.resolver_cambio_precio)
    # La vista de una entrada (E07 §7) lleva el funcion_resumen de la cartelera y el codigo de la
    # compra, que estan encima (duda 90); la compra tambien lleva el funcion_resumen.
    entradas.registrar_resumen_funciones(cartelera.resumenes)
    entradas.registrar_codigos_compra(compras.codigos_de)
    compras.registrar_resumen_funciones(cartelera.resumenes)
    _registrar_reventa()
    _registrar_antifraude(config, bd, cliente_redis, reloj)
    canal_vivo.configurar_acceso(
        cuentas.identificar_vivo,
        {
            "cuenta": cuentas.autorizar_canal_cuenta,
            "funcion": autorizador_funcion(bd, cliente_redis, reloj),
            "compra": compras.autorizador_compra(bd),
            "aforo": ingreso.autorizar_canal_aforo,
        },
    )
    cifrador_entradas = entradas.crear_cifrador(config)
    cifrador_datos = Cifrador(config.llave_datos())
    entorno_compras = compras.Entorno(
        bd=bd,
        reloj=reloj,
        fallas=fallas,
        redis=cliente_redis,
        pagos=servicio_pagos,
        cifrador_entradas=cifrador_entradas,
        cifrador_datos=cifrador_datos,
        vivo=canal_vivo,
    )
    # El aviso de la pasarela (pagos, N5) aplica el resultado con compras (N6), igual que la
    # respuesta y la conciliacion (E03 §7.3, E09 §5.5).
    pagos.registrar_receptor(compras.receptor_de_pagos(entorno_compras))
    # comprobantes (N4) arma la boleta con los datos de la compra (N6) y su dueno (E03 §7.3).
    proveedor_comprobantes = comprobantes.crear_proveedor(config)
    comprobantes.configurar(
        cifrador_datos, compras.datos_para_comprobante(cifrador_datos), compras.cuenta_de_compra
    )
    # La API tambien despacha la bandeja en pruebas (/api/prueba/trabajos/despachar_outbox).
    eventos_compras.registrar()
    eventos_entradas.registrar()
    # El suscriptor de funcion.cancelada abre sus transacciones (una por compra, E09 §8).
    compras.configurar_cancelacion(entorno_compras)
    eventos_comprobantes.registrar()
    # notificaciones (N2) arma los correos con lo que aportan compras y comprobantes (encima).
    notificaciones.configurar(
        cifrador_datos,
        canal_vivo,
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
    # T-042 (E03 §7.3): el efecto de aprobar o rechazar una cortesia masiva, en la transaccion de
    # la resolucion; firma entradas y avisa en vivo como la API.
    cortesias.configurar(cifrador_entradas, canal_vivo)
    aprobaciones.registrar_resolutor(cortesias.TIPO_SOLICITUD, cortesias.resolver_masiva)

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        await canal_vivo.repartidor.iniciar()
        # KC_PROCESO=todo (nube gratuita, E11 §3): Render no ofrece procesos de fondo gratuitos, asi
        # que el worker corre como una tarea de este mismo proceso. Los trabajos son idempotentes
        # (E03 §9 regla 2): si hubiera mas de un proceso, el resultado seguiria siendo correcto.
        detener_worker = asyncio.Event()
        tarea_worker = (
            asyncio.create_task(ejecutar_worker(config, detener_worker), name="worker")
            if config.proceso == "todo"
            else None
        )
        yield
        if tarea_worker is not None:
            detener_worker.set()
            await asyncio.gather(tarea_worker, return_exceptions=True)
        # Cierra las conexiones SSE: los clientes reconectan a otra replica (E08 §3.4).
        await canal_vivo.repartidor.detener()
        if servicio_pagos is not None:
            await servicio_pagos.cerrar()
        if proveedor_comprobantes is not None:
            await proveedor_comprobantes.cerrar()
        await bd.cerrar()
        await cliente_redis.aclose()

    # T-054: el esquema y la pagina de documentacion son rutas publicas que E07 no declara (E10
    # §1, negar por defecto); fuera de local y prueba no existen. `make openapi`, las pruebas y la
    # web usan docs/api/openapi.json, generado con app.openapi(), que no necesita la ruta.
    con_documentacion = config.es_entorno_de_prueba
    app = FastAPI(
        title="Kuntur Cines",
        version="0.1.0",
        openapi_url=f"{PREFIJO_API}/openapi.json" if con_documentacion else None,
        docs_url=f"{PREFIJO_API}/docs" if con_documentacion else None,
        redoc_url=None,
        lifespan=ciclo_de_vida,
    )
    app.state.config = config
    app.state.bd = bd
    app.state.redis = cliente_redis
    app.state.reloj = reloj
    app.state.fallas = fallas
    app.state.vivo = canal_vivo
    app.state.cuentas = entorno_cuentas
    app.state.pagos = servicio_pagos
    app.state.cifrador_entradas = cifrador_entradas
    app.state.compras = entorno_compras
    app.state.ingreso = ingreso.Entorno(bd=bd, reloj=reloj, vivo=canal_vivo)
    app.state.comprobantes = proveedor_comprobantes
    app.state.correo = servicio_correo
    app.state.reclamos = reclamos.Entorno(
        cifrador=cifrador_datos, firmador=entorno_cuentas.firmador
    )
    _registrar_titular(entorno_compras, cifrador_entradas, app.state.reclamos)

    errores.instalar(app)
    # El ultimo agregado es el mas externo: la traza envuelve todo, incluso al reloj. El limite
    # de cuerpo queda dentro de la traza para que su 422 lleve traza_id y quede registrado.
    app.add_middleware(MiddlewareLimiteCuerpo)
    if config.es_entorno_de_prueba:
        app.add_middleware(MiddlewareReloj, reloj=reloj)
    # Dentro de la traza (el 503 lleva traza_id y cuenta en kc_http_*) y fuera del reloj, para que
    # una peticion descartada no cueste ni una ida a Redis (T-053, duda 400).
    app.add_middleware(MiddlewareDescarte)
    app.add_middleware(telemetria.MiddlewareTraza)
    # Despues de todos los middleware: la instrumentacion de FastAPI debe ser la mas externa.
    telemetria.instrumentar_app(app)
    telemetria.instrumentar_motor(bd.motor)
    metricas.m().fuente(
        "kc_vivo_conexiones", lambda: [(canal_vivo.repartidor.conexiones, {"proceso": "api"})]
    )
    metricas.m().fuente(
        "kc_bd_conexiones_en_uso",
        lambda: [(bd.motor.pool.checkedout(), {"proceso": "api"})],  # type: ignore[attr-defined]
    )

    app.include_router(salud.router, prefix=PREFIJO_API)
    app.include_router(vivo.router, prefix=PREFIJO_API)
    app.include_router(router_cuentas, prefix=PREFIJO_API)
    app.include_router(router_catalogo, prefix=PREFIJO_API)
    app.include_router(router_cartelera, prefix=PREFIJO_API)
    app.include_router(router_precios, prefix=PREFIJO_API)
    app.include_router(router_compras, prefix=PREFIJO_API)
    app.include_router(router_caja, prefix=PREFIJO_API)
    app.include_router(router_ingreso, prefix=PREFIJO_API)
    app.include_router(router_fila, prefix=PREFIJO_API)
    app.include_router(router_entradas, prefix=PREFIJO_API)
    app.include_router(router_comprobantes, prefix=PREFIJO_API)
    app.include_router(router_notificaciones, prefix=PREFIJO_API)
    app.include_router(router_aprobaciones, prefix=PREFIJO_API)
    app.include_router(router_pagos, prefix=PREFIJO_API)
    app.include_router(router_reventa, prefix=PREFIJO_API)
    app.include_router(router_inventario, prefix=PREFIJO_API)
    app.include_router(router_cortesias, prefix=PREFIJO_API)
    app.include_router(router_antifraude, prefix=PREFIJO_API)
    app.include_router(router_reportes, prefix=PREFIJO_API)
    app.include_router(router_reclamos, prefix=PREFIJO_API)
    app.include_router(router_pronostico, prefix=PREFIJO_API)
    # parametros esta por debajo de cuentas (E03 §4): el permiso se lo pone principal (duda 17).
    app.include_router(
        router_parametros,
        prefix=PREFIJO_API,
        dependencies=[Depends(cuentas.requiere("parametro.administrar"))],
    )
    if config.es_entorno_de_prueba:
        # V03 §2, CS-35: en demo estas rutas no existen (responden 404).
        from kuntur.soporte_pruebas.router import router as router_pruebas

        app.include_router(router_pruebas)
    # x-kc-acceso en cada operacion de openapi.json (E10 §3 regla 4).
    cuentas.anotar_rutas(app)
    return app
