"""Semilla de ``demo`` (T-055, E11 §3): lo minimo para recorrer la web con el simulador.

Diferencias con el escenario ``base`` de V03 §3.6 (todas por la nube gratuita y por seguridad):

- **Personal sin contrasenas conocidas** (ASVS V2.5.4): cada cuenta recibe una contrasena y un
  secreto TOTP aleatorios que no se guardan en ningun lado. Nadie entra al personal de ``demo``
  hasta que se le asigne una credencial (``guiones/demo_acceso_personal.sh``).
- **Sin clientes, sin alias de prueba, sin preventas y sin historial de ventas.** Los clientes se
  crean al ingresar con un correo real (el codigo llega por el proveedor de correo). El historial
  alimenta solo el pronostico, que no se entrena en la nube (duda 343).
- **Dos sedes** (``LOL`` y ``CUS``, con su personal) y dos semanas de cine de cartelera, para caber
  en 1 GB de Neon.

Se corre en cada arranque del contenedor (``python -m semilla.demo``, desde ``arrancar.sh``) y es
idempotente: siembra todo si la base esta vacia y, si ya no quedan funciones en venta (la demo
duerme semanas), agrega una cartelera nueva desde hoy.
"""

import asyncio
import secrets
import sys
from datetime import datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas import fachada as cuentas
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.config import obtener_config
from kuntur.precios import fachada as precios
from kuntur.principal import crear_app
from semilla import catalogo as semilla_catalogo
from semilla import cuentas as semilla_cuentas

SEDES_DEMO = [s for s in semilla_catalogo.SEDES if s.codigo in ("LOL", "CUS")]
ZONA = semilla_catalogo.ZONA
# Un numero fijo cualquiera: dos arranques a la vez (despliegue sin corte) no siembran dos veces.
BLOQUEO_SEMILLA = 552_055

_registro = structlog.get_logger("semilla.demo")


async def _sembrar_personal(
    sesion: AsyncSession, entorno: cuentas.Entorno, sedes: dict[str, UUID]
) -> None:
    for correo, nombre, rol, codigo in semilla_cuentas.PERSONAL:
        if codigo is not None and codigo not in sedes:
            continue
        await cuentas.asegurar_personal(
            entorno,
            sesion,
            correo=correo,
            nombre=nombre,
            rol=rol,
            sede_id=None if codigo is None else sedes[codigo],
            contrasena=secrets.token_urlsafe(32),
            secreto_totp=secrets.token_bytes(20),
        )


async def _contexto_existente(sesion: AsyncSession, ahora: datetime) -> semilla_catalogo._Contexto:
    ids = (await catalogo.ids_semilla(sesion))["peliculas"]
    return semilla_catalogo._Contexto(
        ahora=ahora,
        publicidad=await parametros.valor(sesion, "publicidad_min"),
        limpieza=await parametros.valor(sesion, "limpieza_min"),
        salas=await catalogo.salas_por_codigo(sesion),
        peliculas={p.alias: ids[p.titulo] for p in semilla_catalogo.PELICULAS if p.titulo in ids},
    )


async def _cartelera_nueva(
    sesion: AsyncSession, ahora: datetime, contexto: semilla_catalogo._Contexto
) -> int:
    """Dos semanas de cine desde hoy, como ``sembrar_base`` pero sin funciones con alias."""
    hasta = catalogo.dominio.inicio_semana_de_cine(ahora.astimezone(ZONA).date()) + timedelta(
        days=13
    )
    funciones = semilla_catalogo._cartelera(contexto, SEDES_DEMO, hasta, [])
    await catalogo.crear_funciones(sesion, funciones, ahora)
    return len(funciones)


async def _hay_funciones_en_venta(sesion: AsyncSession, ahora: datetime) -> bool:
    # La semilla no es logica de negocio: lee la tabla directo, con `ahora` del Reloj.
    cuenta = await sesion.scalar(
        text("SELECT count(*) FROM funcion WHERE estado = 'en_venta' AND inicia_en > :ahora"),
        {"ahora": ahora},
    )
    return bool(cuenta)


async def sembrar_demo() -> str:
    config = obtener_config()
    if config.entorno != "demo":
        raise RuntimeError("semilla.demo solo corre con KC_ENTORNO=demo")
    # crear_app registra los ganchos de E03 §7.3 (asientos y aforos de cada funcion nueva).
    app = crear_app(config)
    bd, reloj, entorno = app.state.bd, app.state.reloj, app.state.cuentas
    try:
        ahora = reloj.ahora()
        async with bd.transaccion() as sesion:
            await sesion.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": BLOQUEO_SEMILLA})
            sedes = (await catalogo.ids_semilla(sesion))["sedes"]
            if not sedes:
                ids = await catalogo.sembrar_sedes(sesion, SEDES_DEMO)
                await _sembrar_personal(sesion, entorno, ids)
                contexto = await semilla_catalogo._contexto(sesion, ahora, con_peliculas=True)
                autor = "gerente1@prueba.kuntur"
                autor_id = (await cuentas.ids_de_cuentas(sesion, [autor]))[autor]
                await precios.sembrar(sesion, ahora, autor_id)
                n = await _cartelera_nueva(sesion, ahora, contexto)
                return f"sembrada: {len(ids)} sedes, {n} funciones"
            if not await _hay_funciones_en_venta(sesion, ahora):
                n = await _cartelera_nueva(sesion, ahora, await _contexto_existente(sesion, ahora))
                return f"cartelera renovada: {n} funciones"
            return "sin cambios"
    finally:
        await bd.cerrar()
        await app.state.redis.aclose()


if __name__ == "__main__":
    print(asyncio.run(sembrar_demo()), file=sys.stderr)
