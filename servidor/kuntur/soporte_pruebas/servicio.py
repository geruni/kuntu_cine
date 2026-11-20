"""API de apoyo a pruebas (V03 §2): reinicio, reloj, fallas, trabajos, invariantes.

Solo existe en ``local`` y ``prueba``: ``principal`` no monta el router en ``demo`` (CS-35).
"""

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import uuid6
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from kuntur import worker
from kuntur.auditoria import fachada as auditoria
from kuntur.catalogo import fachada as catalogo
from kuntur.compras import fachada as compras
from kuntur.cuentas import fachada as cuentas
from kuntur.fila import fachada as fila
from kuntur.ingreso import fachada as ingreso
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import Config
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.fallas import CLAVE_FALLAS, NOMBRES, PuntosDeFalla, interpretar_accion
from kuntur.plataforma.reloj import CLAVE_DESFASE, Reloj
from kuntur.pronostico import fachada as pronostico
from kuntur.soporte_pruebas.invariantes import INVARIANTES
from semilla import catalogo as semilla_catalogo
from semilla import cuentas as semilla_cuentas
from semilla import historial as semilla_historial
from semilla import precios as semilla_precios

Escenario = Literal["base", "carga", "vacio"]
ZONA = ZoneInfo("America/Lima")

# Tablas que el reinicio no vacia: el historial de migraciones y los datos de referencia que pone
# una migracion (parametros, que luego se restablecen, y documentos legales).
NO_SE_VACIAN = frozenset({"alembic_version", "parametro", "documento_legal"})
_TABLAS = "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"

# Cada tarea que agregue datos semilla (T-011 y siguientes) registra aqui su sembrador.
Sembrador = Callable[[AsyncSession, datetime, cuentas.Entorno], Awaitable[None]]
# Cada escenario trae sedes, salas, asientos y personal (V03 §3.8: "vacio" tambien).
SEMBRADORES: dict[str, list[Sembrador]] = {
    "base": [
        semilla_catalogo.sembrar_base,
        semilla_precios.sembrar,
        semilla_cuentas.sembrar_clientes,
        semilla_historial.sembrar_escenario,
    ],
    "carga": [semilla_catalogo.sembrar_carga, semilla_precios.sembrar],
    "vacio": [semilla_catalogo.sembrar_vacio, semilla_precios.sembrar],
}

# Acciones extra del reinicio: hoy, reiniciar el simulador (T-008).
AlReiniciar = Callable[[Config], Awaitable[None]]
_SUFIJO_PASARELA = "/pasarela/v1"


async def reiniciar_simulador(config: Config) -> None:
    """``POST /control/reinicio`` del simulador (E08 §5.4): borra cargos, documentos y fallas.

    La raiz del simulador se deduce de ``KC_PASARELA_URL`` (``…/pasarela/v1``), sin variable nueva.
    Sin pasarela simulada configurada (caja blanca) no hay nada que reiniciar. Si el simulador no
    responde, el reinicio falla: una prueba con cargos de la anterior daria resultados falsos.
    """
    url = config.pasarela_url.rstrip("/")
    if config.pasarela != "simulada" or not url:
        return
    if not url.endswith(_SUFIJO_PASARELA):
        raise RuntimeError("KC_PASARELA_URL debe terminar en /pasarela/v1")
    async with httpx.AsyncClient(timeout=10) as cliente:
        respuesta = await cliente.post(f"{url.removesuffix(_SUFIJO_PASARELA)}/control/reinicio")
        respuesta.raise_for_status()


AL_REINICIAR: list[AlReiniciar] = [reiniciar_simulador]


def en_lima(momento: datetime) -> str:
    """E07 §1: el servidor responde fechas en hora de Lima."""
    return momento.astimezone(ZONA).isoformat()


# --- reinicio ------------------------------------------------------------------------------


def _url_privilegiada(config: Config) -> str:
    if config.postgres_clave is None:
        raise RuntimeError("Falta POSTGRES_PASSWORD: el reinicio necesita vaciar la auditoria")
    url = make_url(config.bd_url.get_secret_value()).set(
        username=config.postgres_usuario, password=config.postgres_clave.get_secret_value()
    )
    return url.render_as_string(hide_password=False)


INTENTOS_VACIAR = 5


def _es_interbloqueo(exc: DBAPIError) -> bool:
    return getattr(exc.orig, "sqlstate", None) == "40P01" or "deadlock detected" in str(exc)


async def _vaciar_base_con_reintentos(config: Config) -> None:
    """Fuera del alcance de T-040 (duda 88 de la verificadora): ``TRUNCATE`` toma
    ``AccessExclusiveLock`` tabla por tabla, y un trabajo del ``worker`` que ya leyo una tabla y va
    por otra (el despacho de la bandeja, por ejemplo) forma un ciclo con el reinicio. PostgreSQL
    deshace a uno de los dos; si es el reinicio, toda su transaccion ya se revirtio y repetirla es
    seguro. No se detiene el ``worker``: el reinicio no tiene como hacerlo y lo demas que hace
    (con la base vacia) no estorba."""
    for intento in range(INTENTOS_VACIAR):
        try:
            await _vaciar_base(config)
            return
        except DBAPIError as exc:
            if not _es_interbloqueo(exc) or intento == INTENTOS_VACIAR - 1:
                raise
            await asyncio.sleep(0.2 * (intento + 1))


async def _vaciar_base(config: Config) -> None:
    """Vacia todas las tablas, auditoria incluida.

    ``auditoria`` es inmutable para todos (disparador) y ``kuntur_app`` ni siquiera tiene
    ``DELETE``: solo un superusuario con ``session_replication_role = replica`` puede vaciarla. Por
    eso esta conexion aparte, que existe solo en ``local`` y ``prueba``.
    """
    motor = create_async_engine(_url_privilegiada(config), pool_size=1, max_overflow=0)
    try:
        async with motor.begin() as c:
            await c.execute(text("SET LOCAL lock_timeout = '10s'"))
            await c.execute(text("SET LOCAL session_replication_role = replica"))
            tablas = [
                t
                for t in (
                    await c.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                    )
                ).scalars()
                if t not in NO_SE_VACIAN
            ]
            # parametro.actualizado_por referencia a cuenta: TRUNCATE ... CASCADE la vaciaria. Se
            # copia, se vacia junto con las demas y se repone sin autor.
            await c.execute(
                text("CREATE TEMP TABLE parametro_copia ON COMMIT DROP AS SELECT * FROM parametro")
            )
            lista = ", ".join(f'public."{t}"' for t in sorted([*tablas, "parametro"]))
            await c.execute(text(f"TRUNCATE {lista} CASCADE"))
            await c.execute(text("UPDATE parametro_copia SET actualizado_por = NULL"))
            await c.execute(text("INSERT INTO parametro SELECT * FROM parametro_copia"))
    finally:
        await motor.dispose()


async def reiniciar(
    escenario: Escenario,
    *,
    config: Config,
    bd: BaseDatos,
    redis: Any,
    reloj: Reloj,
    entorno: cuentas.Entorno,
) -> dict[str, str]:
    await _vaciar_base_con_reintentos(config)
    # Redis solo guarda estado reconstruible (E03 §1): vaciarlo pone el reloj en desfase 0 y borra
    # las fallas activas, la fila, las caches y los limites.
    await redis.flushdb()
    ingreso.olvidar_llaves()  # el reinicio crea otra llave k1: no verificar con la vieja
    for accion in AL_REINICIAR:
        await accion(config)
    await reloj.sincronizar()
    ahora = reloj.ahora()
    async with bd.transaccion() as sesion:
        await parametros.restablecer(sesion, ahora=ahora)
        for sembrar in SEMBRADORES[escenario]:
            await sembrar(sesion, ahora, entorno)
        if escenario == "base":
            # La corrida de la semilla es la de esta semana: sin esto, el worker veria
            # ejecucion_trabajo vacia y correria otra que pronosticaria tambien los alias.
            await worker.registrar_ejecucion(
                sesion, "pronostico_semanal", worker.HORA_PRONOSTICO.ultima_hasta(ahora), ahora
            )
    # Despues del COMMIT: el estado en Redis de las preventas de la semilla (fn_preventa,
    # fn_preventa_futura, la del escenario carga).
    async with bd.transaccion() as sesion:
        await fila.sembrar_vivas(sesion, redis, ahora)
    if escenario == "base":
        await _corrida_de_la_semilla(bd, reloj, ahora)
    return {"escenario": escenario, "generado_en": en_lima(ahora)}


ESPERA_CORRIDA_SEG = 50.0  # menos que los 60 s del cliente de las pruebas


async def _corrida_de_la_semilla(bd: BaseDatos, reloj: Reloj, ahora: datetime) -> None:
    """V03 §3.6: "una corrida de pronostico ya calculada", de la semana de cine siguiente (duda 100
    de la verificadora), sin las funciones con alias. La API no entrena: la pide y espera al
    worker, que reutiliza el modelo si el historial no cambio (siempre es el mismo)."""
    semana = pronostico.dominio.semana_siguiente(ahora)
    corrida = await pronostico.ejecutar_corrida(bd, reloj, semana, ESPERA_CORRIDA_SEG)
    if corrida["estado"] != "completada":
        raise RuntimeError("la corrida de pronostico de la semilla fallo")
    async with bd.transaccion() as sesion:
        alias = await semilla_catalogo.alias_de_funciones(sesion)
        await pronostico.quitar_funciones(
            sesion, UUID(corrida["id"]), [UUID(i) for i in alias.values()]
        )


async def semilla(bd: BaseDatos) -> dict[str, Any]:
    """Identificadores por alias (V03 §3.6)."""
    async with bd.transaccion() as sesion:
        return await semilla_catalogo.ids(sesion)


CREADOR_PREVENTAS = "gerente1@prueba.kuntur"  # gerencia_comercial (E10 §4); V03 §3.5


async def creador_de_preventas(sesion: AsyncSession) -> UUID:
    ids = await cuentas.ids_de_cuentas(sesion, [CREADOR_PREVENTAS])
    if CREADOR_PREVENTAS not in ids:
        raise ErrorDeNegocio("NO_ENCONTRADO", "Falta la cuenta de gerencia de la semilla.")
    return ids[CREADOR_PREVENTAS]


async def crear_funcion(
    bd: BaseDatos, redis: Any, reloj: Reloj, pedido: dict[str, Any]
) -> dict[str, Any]:
    """``POST /api/prueba/funciones``: una funcion en el estado pedido, a cualquier hora, que
    respeta RN-02 y RN-03 (V03 §2).

    Con ``preventa``, cada llamada crea una preventa nueva de la pelicula con esa sola funcion,
    ``programada`` para abrir en ``ahora + preventa.inicia_en_seg`` (duda 71 de la verificadora).
    La funcion debe pedirse ``programada`` (si no, ``ESTADO_INVALIDO``, como en E07 §5), y la
    pelicula no puede tener otra preventa viva. La abre el primer script de la fila o
    ``admitir_fila`` (E09 §6.3), que pasa la funcion a ``en_preventa``."""
    datos_preventa = pedido.get("preventa")
    ahora = reloj.ahora()
    async with bd.transaccion() as sesion:
        salas = await catalogo.salas_por_codigo(sesion)
        sala = salas.get(f"{pedido['sede_codigo']}-{pedido['sala_numero']}")
        if sala is None:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa sala.")
        peliculas = (await semilla_catalogo.ids(sesion))["peliculas"]
        pelicula = peliculas.get(pedido["pelicula"], pedido["pelicula"])
        try:
            pelicula_id = UUID(str(pelicula))
        except ValueError:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa pelicula.") from None
        inicia_en = ahora + timedelta(seconds=pedido["inicia_en_seg"])
        estado = pedido.get("estado") or ("programada" if datos_preventa else "en_venta")
        nueva = await catalogo.preparar_funcion(
            sesion,
            pelicula_id=pelicula_id,
            sala=sala,
            inicia_en=inicia_en,
            formato=pedido.get("formato") or ("3D" if sala.tipo == "3d" else "2D"),
            idioma=pedido.get("idioma") or "doblada",
            venta_desde=None if estado == "programada" else min(ahora, inicia_en),
            estado=estado,
        )
        funcion_id = await catalogo.insertar_una(sesion, nueva, ahora)
        asientos = await catalogo.asientos_de_sala(sesion, sala.id)
        preventa = None
        if datos_preventa:
            preventa = await fila.crear_preventa(
                sesion,
                fila.PreventaNueva(
                    pelicula_id=pelicula_id,
                    nombre=f"Preventa de prueba {str(funcion_id)[-6:]}",
                    inicia_en=ahora + timedelta(seconds=datos_preventa["inicia_en_seg"]),
                    ritmo_admision_por_min=datos_preventa["ritmo_admision_por_min"],
                    max_asientos_por_compra=datos_preventa["max_asientos_por_compra"],
                    max_asientos_por_cuenta=datos_preventa["max_asientos_por_cuenta"],
                    funcion_ids=(funcion_id,),
                ),
                await creador_de_preventas(sesion),
                ahora,
            )
    if preventa is not None:
        await fila.sembrar(redis, preventa, ahora)
    return {
        "funcion_id": str(funcion_id),
        "preventa_id": None if preventa is None else str(preventa.id),
        "ambito_fila": "general" if preventa is None else fila.ambito_de_preventa(preventa.id),
        "asientos": asientos,
    }


# --- sesiones y codigos de acceso ----------------------------------------------------------

MAX_SESIONES = 25_000  # V03 §2


def correos_de_prueba(cantidad: int, prefijo: str) -> list[str]:
    """``carga00001@prueba.kuntur`` … (V03 §3.7)."""
    return [f"{prefijo}{i:05d}@prueba.kuntur" for i in range(1, cantidad + 1)]


async def sesiones(bd: BaseDatos, entorno: cuentas.Entorno, correos: list[str]) -> dict[str, Any]:
    async with bd.transaccion() as sesion:
        return {"items": await cuentas.sesiones_de_clientes(entorno, sesion, correos)}


async def sesion_personal(bd: BaseDatos, entorno: cuentas.Entorno, correo: str) -> dict[str, Any]:
    async with bd.transaccion() as sesion:
        return await cuentas.sesion_de_personal(entorno, sesion, correo)


def _url_mailpit(config: Config) -> str:
    """La interfaz HTTP de Mailpit, en el mismo servidor que su SMTP y en su puerto por omision.

    Sin variable nueva: ``smtp://correo:1025`` → ``http://correo:8025`` (duda 35).
    """
    host = urlsplit(config.correo_smtp_url).hostname
    if not host:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No hay correo SMTP configurado.")
    return f"http://{host}:8025"


async def ultimo_codigo(
    config: Config, correo: str, vigente: Callable[[str], Awaitable[bool]] | None = None
) -> dict[str, str]:
    """El ultimo codigo de acceso enviado a ``correo``, leido de Mailpit.

    En la base solo hay su HMAC (E10 §2.1): el codigo en claro solo existe en el correo enviado.
    Con ``vigente``, un codigo que ya no sirve (usado, vencido o reemplazado) responde
    ``NO_ENCONTRADO``: quien pide uno nuevo y lo lee enseguida no recibe el anterior (duda 64).
    """
    base = _url_mailpit(config)
    async with httpx.AsyncClient(timeout=10) as cliente:
        busqueda = await cliente.get(
            f"{base}/api/v1/search",
            params={"query": f'to:"{correo}" subject:"acceso"', "limit": 1},
        )
        busqueda.raise_for_status()
        mensajes = busqueda.json().get("messages") or []
        if not mensajes:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No hay codigos enviados a ese correo.")
        mensaje = await cliente.get(f"{base}/api/v1/message/{mensajes[0]['ID']}")
        mensaje.raise_for_status()
    hallado = re.search(r"\b(\d{6})\b", mensaje.json().get("Text", ""))
    if hallado is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "El ultimo correo no trae un codigo.")
    if vigente is not None and not await vigente(hallado.group(1)):
        raise ErrorDeNegocio("NO_ENCONTRADO", "El ultimo codigo enviado ya no sirve.")
    return {"correo": correo, "codigo": hallado.group(1), "enviado_en": str(mensajes[0]["Created"])}


# --- reloj ---------------------------------------------------------------------------------

# Fija o suma el desfase solo si no retrocede. Devuelve {aceptado, desfase_resultante}.
_MOVER_RELOJ = """
local actual = tonumber(redis.call('GET', KEYS[1]) or '0')
local nuevo
if ARGV[1] == 'fijar' then nuevo = tonumber(ARGV[2]) else nuevo = actual + tonumber(ARGV[2]) end
if nuevo < actual then return {0, actual} end
redis.call('SET', KEYS[1], nuevo)
return {1, nuevo}
"""


def estado_reloj(reloj: Reloj) -> dict[str, Any]:
    return {"ahora": en_lima(reloj.ahora()), "desfase_seg": reloj.desfase_seg}


async def mover_reloj(
    redis: Any, reloj: Reloj, *, fijar: int | None, avanzar: int | None
) -> dict[str, Any]:
    modo, valor = ("fijar", fijar) if fijar is not None else ("avanzar", avanzar)
    assert valor is not None  # noqa: S101  (el esquema exige uno de los dos)
    aceptado, resultante = await redis.eval(_MOVER_RELOJ, 1, CLAVE_DESFASE, modo, valor)
    if not int(aceptado):
        raise ErrorDeNegocio(
            "VALIDACION",
            "El reloj de prueba solo avanza dentro de un mismo reinicio.",
            errores=[{"campo": "desfase_seg", "mensaje": f"Debe ser >= {int(resultante)}"}],
        )
    await reloj.sincronizar()
    return estado_reloj(reloj)


# --- fallas --------------------------------------------------------------------------------


async def activar_fallas(redis: Any, puntos: dict[str, str]) -> dict[str, str]:
    errores = []
    for nombre, accion in puntos.items():
        if nombre not in NOMBRES:
            errores.append({"campo": f"puntos.{nombre}", "mensaje": "Punto de falla desconocido"})
            continue
        try:
            interpretar_accion(accion)
        except ValueError:
            errores.append({"campo": f"puntos.{nombre}", "mensaje": "Accion invalida"})
    if errores:
        raise ErrorDeNegocio("VALIDACION", "Puntos de falla invalidos.", errores=errores)
    if puntos:
        await redis.hset(CLAVE_FALLAS, mapping=puntos)
    return await fallas_activas(redis)


async def fallas_activas(redis: Any) -> dict[str, str]:
    crudo = await redis.hgetall(CLAVE_FALLAS)
    return {_decodificar(k): _decodificar(v) for k, v in crudo.items()}


def _decodificar(valor: bytes | str) -> str:
    return valor.decode() if isinstance(valor, bytes) else valor


async def desactivar_fallas(redis: Any) -> dict[str, str]:
    await redis.delete(CLAVE_FALLAS)
    return {}


# --- pases de la fila ----------------------------------------------------------------------


async def otorgar_pases(
    bd: BaseDatos, redis: Any, reloj: Reloj, ambito: str, cuenta_ids: list[UUID]
) -> dict[str, Any]:
    """``POST /pases`` (V03 §2): pase directo por ``pase_duracion_seg`` desde ahora, sin turno
    (para probar la compra sin pasar por la fila)."""
    ahora = reloj.ahora()
    async with bd.transaccion() as sesion:
        duracion = await parametros.valor(sesion, "pase_duracion_seg")
    vence = ahora + timedelta(seconds=duracion)
    await fila.otorgar_pases(redis, ambito, cuenta_ids, vence)
    return {"ambito": ambito, "otorgados": len(cuenta_ids), "vence_en": en_lima(vence)}


async def fila_interna(bd: BaseDatos, redis: Any, reloj: Reloj, ambito: str) -> dict[str, Any]:
    """``GET /fila/{ambito}`` (V03 §2): ``{estado, en_espera, activos, previa, fichas,
    admitidos_hasta, seq}``, todas cantidades (``activos``: pases vigentes)."""
    async with bd.transaccion() as sesion:
        return await fila.interno(sesion, redis, ambito, reloj.ahora())


# --- trabajos ------------------------------------------------------------------------------


async def ejecutar_trabajo(nombre: str, ctx: worker.ContextoTrabajo) -> dict[str, float]:
    """Corre el trabajo una vez, ya, en este proceso, y espera a que termine.

    Un trabajo de hora fija se ejecuta sin mirar su programacion: la prueba pide "ahora".
    """
    trabajos = {t.nombre: t for t in worker.trabajos_del_sistema()}
    trabajo = trabajos.get(nombre)
    if trabajo is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "Ese trabajo no existe (o aun no se implementa).")
    await ctx.reloj.sincronizar()
    inicio = time.perf_counter()
    if trabajo.cada_seg is not None:
        # Como el worker: si el trabajo dice que quedo pendiente (un lote lleno), sigue.
        while await trabajo.funcion(ctx):
            pass
        if nombre == "despachar_outbox":
            await _despachar_en_cascada(ctx)
    else:
        await trabajo.funcion(ctx)
    return {"duracion_ms": round((time.perf_counter() - inicio) * 1000, 1)}


CASCADA_MAXIMA = 10


async def _despachar_en_cascada(ctx: worker.ContextoTrabajo) -> None:
    """Un suscriptor puede publicar otro evento (``compra.completada`` → alerta antifraude →
    ``antifraude.alerta_creada``, T-043; duda 283). "Espera a que termine" (V03 §2) incluye
    entregarlos: se repite mientras un ciclo encuentre eventos, con tope por si alguno falla y se
    reprograma."""
    despachador: outbox.Despachador = ctx.extras["despachador"]
    for _ in range(CASCADA_MAXIMA):
        if despachador.ultimo_lote == 0:
            return
        while await despachador.ciclo():
            pass


def contexto_trabajos(
    bd: BaseDatos,
    reloj: Reloj,
    fallas: PuntosDeFalla,
    redis: Any,
    config: Config,
    compras_entorno: compras.Entorno | None = None,
    comprobantes: Any = None,
    correo: Any = None,
) -> worker.ContextoTrabajo:
    ctx = worker.ContextoTrabajo(bd=bd, reloj=reloj, fallas=fallas, redis=redis, config=config)
    ctx.extras["despachador"] = outbox.Despachador(bd, reloj, fallas)
    if compras_entorno is not None:
        # Los mismos servicios que usa la API: pasarela, cifradores y avisos en vivo.
        ctx.extras.update(
            pagos=compras_entorno.pagos,
            cifrador_entradas=compras_entorno.cifrador_entradas,
            cifrador_datos=compras_entorno.cifrador_datos,
            vivo=compras_entorno.vivo,
        )
    # El mismo proveedor de comprobantes de la API (emitir_comprobantes).
    ctx.extras["comprobantes"] = comprobantes
    ctx.extras["correo"] = correo  # enviar_correos usa el mismo ServicioCorreo
    return ctx


# --- compras (V03 §2, §5.2) ----------------------------------------------------------------


def _raiz_simulador(config: Config) -> str:
    url = config.pasarela_url.rstrip("/")
    if config.pasarela != "simulada" or not url.endswith(_SUFIJO_PASARELA):
        raise ErrorDeNegocio("VALIDACION", "Solo con la pasarela simulada (KC_PASARELA_URL).")
    return url.removesuffix(_SUFIJO_PASARELA)


async def _tokenizar(config: Config, medio: str) -> str:
    """Lo que haria el navegador (E08 §5.1): un token aprobado del simulador."""
    if medio == "yape":
        cuerpo: dict[str, Any] = {"medio": "yape", "celular": "987654321", "codigo": "123456"}
    else:
        cuerpo = {
            "medio": "tarjeta", "numero": "4111111111111111", "vencimiento": "12/30",
            "cvv": "123", "titular": "PERSONA DE PRUEBA",
        }  # fmt: skip
    async with httpx.AsyncClient(timeout=10) as cliente:
        r = await cliente.post(
            f"{_raiz_simulador(config)}/pasarela/v1/tokens",
            json=cuerpo,
            headers={"Authorization": f"Bearer {config.pasarela_clave_publica}"},
        )
        r.raise_for_status()
        return str(r.json()["token"])


async def compra_completada(
    config: Config,
    redis: Any,
    entorno: compras.Entorno,
    pedido: dict[str, Any],
) -> dict[str, Any]:
    """``POST /compras-completadas``: el flujo real con un pase directo y un token aprobado.

    ``efectivo`` es de taquilla, que aun no tiene turnos de caja: ``VALIDACION`` (duda 100).
    """
    medio = pedido.get("medio") or "yape"
    if medio == "efectivo":
        raise ErrorDeNegocio("VALIDACION", "Efectivo llega con la taquilla.")
    etiquetas: list[str] = pedido["etiquetas"]
    tipos: list[str] = pedido.get("tipos") or ["adulto"] * len(etiquetas)
    if len(tipos) != len(etiquetas):
        raise ErrorDeNegocio("VALIDACION", "tipos y etiquetas deben tener el mismo largo.")
    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        funcion = await catalogo.obtener_funcion(sesion, pedido["funcion_id"])
        if funcion is None:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
        por_etiqueta = {
            a.etiqueta: a.id for a in await catalogo.plano_de_sala(sesion, funcion.sala_id)
        }
        duracion = await parametros.valor(sesion, "pase_duracion_seg")
        ambito = await fila.ambito_de(sesion, funcion.preventa_id)
    faltan = [e for e in etiquetas if e not in por_etiqueta]
    if faltan:
        raise ErrorDeNegocio("VALIDACION", f"Etiquetas desconocidas: {faltan}")
    cuenta_id: UUID = pedido["cuenta_id"]
    await fila.otorgar_pases(redis, ambito, [cuenta_id], ahora + timedelta(seconds=duracion))
    usuario = cuentas.Usuario(
        cuenta_id=cuenta_id, sesion_id=uuid6.uuid7(), tipo="cliente", rol="cliente",
        sede_id=None, mfa_verificado_en=None, debe_cambiar_contrasena=False,
    )  # fmt: skip
    return await compras.completar_compra(
        entorno,
        usuario,
        funcion.id,
        [por_etiqueta[e] for e in etiquetas],
        tipos,
        medio,
        await _tokenizar(config, medio),
        uuid6.uuid7(),
    )


async def cuadre_dinero(config: Config, bd: BaseDatos) -> dict[str, Any]:
    """V03 §5.2: cada cargo aprobado del simulador tiene destino en el sistema.

    Un cargo tiene destino si (punto 2) el simulador lo reembolso entero; o su compra esta
    ``completada`` con todas sus entradas emitidas y sin reembolsos; o esta ``completada``, cada
    item tiene su entrada viva o anulada por reembolso, y lo que el simulador reembolso es lo que
    el sistema registro como ``completado`` para ese intento. Un cargo sin intento (punto 1) debe
    tener su diferencia ``pago_sin_compra`` con su reembolso, y no tiene destino mientras ese
    reembolso no se complete. Los reembolsos en marcha no cuentan: el cuadre se mira cuando todo
    termino.
    """
    raiz = _raiz_simulador(config)
    async with httpx.AsyncClient(timeout=10) as cliente:
        cargos = (await cliente.get(f"{raiz}/control/cargos")).json()["items"]
        reembolsos = (await cliente.get(f"{raiz}/control/reembolsos")).json()["items"]
    reembolsado: dict[str, int] = {}
    for r in reembolsos:
        reembolsado[r["cargo_id"]] = reembolsado.get(r["cargo_id"], 0) + int(r["monto_centimos"])
    aprobados = [c for c in cargos if c.get("estado") == "aprobado"]
    clave_de: dict[str, UUID] = {}
    for c in aprobados:
        try:
            clave_de[c["id"]] = UUID(str(c["clave_idempotencia"]))
        except ValueError:
            continue  # clave que el sistema nunca genero (cargo externo)
    async with bd.transaccion() as sesion:
        destinos = await compras.compras_para_cuadre(sesion, list(clave_de.values()))
        en_sistema = await pagos.reembolsos.reembolsado_por_intento(sesion, list(clave_de.values()))
        sin_compra = await pagos.reembolsos.sin_compra_de_cargos(
            sesion, [str(c["id"]) for c in aprobados]
        )
    sin_destino = []
    for c in aprobados:
        monto = int(c["monto_centimos"])
        total_reembolsado = reembolsado.get(c["id"], 0)
        clave = clave_de.get(c["id"])
        d = None if clave is None else destinos.get(clave)
        if clave is None or d is None:
            # Punto 1: sin intento, solo vale la diferencia pago_sin_compra ya reembolsada.
            ok = c["id"] in sin_compra and total_reembolsado == monto
        elif total_reembolsado == monto:
            ok = True
        elif d.estado == "completada":
            ok = (total_reembolsado == 0 and d.vivas == d.items) or (
                d.vivas + d.anuladas == d.items and total_reembolsado == en_sistema.get(clave, 0)
            )
        else:
            ok = False
        if not ok:
            sin_destino.append(
                {
                    "cargo_id": c["id"],
                    "clave_idempotencia": c["clave_idempotencia"],
                    "monto_centimos": c["monto_centimos"],
                    "reembolsado_centimos": total_reembolsado,
                    "compra_estado": None if d is None else d.estado,
                }
            )
    vistas: dict[str, int] = {}
    for c in cargos:
        vistas[str(c["clave_idempotencia"])] = vistas.get(str(c["clave_idempotencia"]), 0) + 1
    duplicados = [{"clave_idempotencia": k, "cargos": n} for k, n in vistas.items() if n > 1]
    claves_ree: dict[str, int] = {}
    for r in reembolsos:
        claves_ree[r["clave_idempotencia"]] = claves_ree.get(r["clave_idempotencia"], 0) + 1
    reembolsos_dup = [
        {"clave_idempotencia": k, "reembolsos": n} for k, n in claves_ree.items() if n > 1
    ]
    return {
        "ok": not sin_destino and not duplicados and not reembolsos_dup,
        "cobros_sin_destino": sin_destino,
        "cargos_duplicados": duplicados,
        "reembolsos_duplicados": reembolsos_dup,
    }


# --- invariantes y bandeja de salida -------------------------------------------------------


async def invariantes(bd: BaseDatos, reloj: Reloj) -> dict[str, Any]:
    violaciones: list[dict[str, Any]] = []
    async with bd.transaccion() as sesion:
        existentes = set(
            (
                await sesion.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            ).scalars()
        )
        for inv in INVARIANTES:
            if not set(inv.tablas) <= existentes:
                continue
            parametros_sql = {"ahora": reloj.ahora()} if ":ahora" in inv.sql else {}
            filas = (await sesion.execute(text(inv.sql), parametros_sql)).all()
            if filas:
                violaciones.append(
                    {"id": inv.id, "filas": [[_texto(v) for v in fila] for fila in filas[:20]]}
                )
        if {"auditoria", "auditoria_ancla"} <= existentes:
            seq = await auditoria.verificar_cadena(sesion)
            if seq is not None:
                violaciones.append({"id": "INV-17", "filas": [[str(seq)]]})
    if violaciones:
        return {"ok": False, "violaciones": violaciones}
    return {"ok": True}


def _texto(valor: object) -> str | None:
    return None if valor is None else str(valor)


async def resumen_outbox(bd: BaseDatos) -> dict[str, int]:
    async with bd.transaccion() as sesion:
        return await outbox.resumen(sesion)
