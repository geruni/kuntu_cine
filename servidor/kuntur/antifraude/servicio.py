"""Antifraude: limites de peticiones, bloqueos y alertas (E09 §13; RF-ADM-04, RNF-SEG-09).

Solo R1 y R2 bloquean (``bloqueo``); R3 a R6 solo crean ``alerta_antifraude`` y avisan a
``admin_ti`` con ``antifraude.alerta_creada`` por la bandeja de salida.

Los datos de R2 a R6 (pagos rechazados, compras completadas, entradas vivas, ofertas publicadas)
son de modulos de nivel superior: se piden con las **fuentes** que registra ``principal``
(E03 §7.3).
Contar desde PostgreSQL hace las reglas idempotentes: el mismo evento entregado dos veces encuentra
los mismos hechos y el mismo bloqueo o alerta ya creados.

Identificacion sin datos personales (E10 §7.3): el sujeto de R1 y de los limites por correo y por
origen es el indice ciego (``plataforma.cripto.IndiceCiego``) en hexadecimal; el de lo demas, la
cuenta.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.antifraude import dominio, repositorio
from kuntur.antifraude.dominio import RAFAGA_CUENTA, VENTANAS, Cubeta
from kuntur.antifraude.limites import ContadorRedis, Limitador
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import metricas, outbox
from kuntur.plataforma.bd import BaseDatos, al_confirmar
from kuntur.plataforma.cripto import IndiceCiego
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj, en_lima

_registro = structlog.get_logger("kuntur.antifraude")


@dataclass(frozen=True)
class Rechazo:
    """Un ``intento_pago`` rechazado de la cuenta: ``huella`` = SHA-256(medio || token)."""

    huella: bytes
    resuelto_en: datetime


# (sesion, cuenta, desde) → rechazos con resuelto_en > desde
FuenteRechazos = Callable[[AsyncSession, UUID, datetime], Awaitable[Sequence[Rechazo]]]
# (sesion, cuenta, desde) → cuantos hechos desde ``desde``
FuenteConteo = Callable[[AsyncSession, UUID, datetime], Awaitable[int]]
# (sesion, cuenta, funcion) → entradas vivas
FuenteVivas = Callable[[AsyncSession, UUID, UUID], Awaitable[int]]


@dataclass
class Fuentes:
    rechazos_pago: FuenteRechazos | None = None
    compras_completadas: FuenteConteo | None = None
    entradas_vivas: FuenteVivas | None = None
    ofertas_publicadas: FuenteConteo | None = None


_fuentes = Fuentes()


def registrar_fuentes(
    *,
    rechazos_pago: FuenteRechazos,
    compras_completadas: FuenteConteo,
    entradas_vivas: FuenteVivas,
    ofertas_publicadas: FuenteConteo,
) -> None:
    """E03 §7.3. Lo llaman ``principal`` y el ``worker`` (los suscriptores corren en ambos)."""
    _fuentes.rechazos_pago = rechazos_pago
    _fuentes.compras_completadas = compras_completadas
    _fuentes.entradas_vivas = entradas_vivas
    _fuentes.ofertas_publicadas = ofertas_publicadas


@dataclass
class Entorno:
    bd: BaseDatos
    reloj: Reloj
    limitador: Limitador
    indice: IndiceCiego


_entorno: Entorno | None = None


def configurar(entorno: Entorno | None) -> None:
    global _entorno
    _entorno = entorno


def crear_entorno(bd: BaseDatos, redis: Any, reloj: Reloj, llave_indice: bytes) -> Entorno:
    return Entorno(bd, reloj, Limitador(ContadorRedis(redis)), IndiceCiego(llave_indice))


def _sujeto_ciego(entorno: Entorno, valor: str) -> str:
    return entorno.indice.calcular(dominio.normalizar_correo(valor)).hex()


# --- limites de peticiones -------------------------------------------------------------------


async def verificar_limite(
    alcance: str, sujeto: str | UUID, *, sesion: AsyncSession | None = None
) -> None:
    """``LIMITE_DE_PETICIONES`` (429 con ``Retry-After``) si ``sujeto`` paso el limite de
    ``alcance`` (E09 §13). ``codigo_correo`` y ``codigo_origen`` reciben el correo o el origen en
    claro y guardan solo su indice ciego. Sin antifraude configurado (caja blanca), no limita."""
    if alcance not in dominio.ALCANCES:
        raise ValueError(f"alcance fuera de E09 §13: {alcance}")
    entorno = _entorno
    if entorno is None:
        return
    texto = str(sujeto)
    if alcance in ("codigo_correo", "codigo_origen"):
        texto = _sujeto_ciego(entorno, texto)
    if alcance == "cuenta":
        ritmo = 5 if sesion is None else await parametros.valor(sesion, "limite_cuenta_por_seg")
        decision = await entorno.limitador.cubeta(alcance, texto, Cubeta(ritmo, RAFAGA_CUENTA))
    else:
        decision = await entorno.limitador.ventana(alcance, texto, VENTANAS[alcance])
    if not decision.permitida:
        _registro.info("limite_alcanzado", alcance=alcance)
        raise ErrorDeNegocio(
            "LIMITE_DE_PETICIONES",
            "Demasiadas peticiones seguidas. Espere un momento.",
            cabeceras={"Retry-After": str(decision.reintentar_seg)},
        )


# --- bloqueos (R1 y R2) ----------------------------------------------------------------------


async def esta_bloqueado(
    sesion: AsyncSession, tipo: str, sujeto: str | UUID, ahora: datetime
) -> datetime | None:
    """Hasta cuando esta bloqueado (``None``: no lo esta). ``acceso`` recibe el correo. Sin
    antifraude configurado (caja blanca de otros modulos), nadie lo esta."""
    if _entorno is None:
        return None
    texto = str(sujeto)
    if tipo == "acceso":
        texto = _sujeto_ciego(_entorno, texto)
    fila = await repositorio.bloqueo_vigente(sesion, tipo, texto, ahora)
    return None if fila is None else fila.hasta


async def exigir_pagos_libres(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    """E09 §5.1: ``PAGOS_BLOQUEADOS`` (423) antes de crear el intento."""
    if await esta_bloqueado(sesion, "pago", cuenta_id, ahora) is not None:
        raise ErrorDeNegocio("PAGOS_BLOQUEADOS")


async def _bloquear(
    sesion: AsyncSession, tipo: str, sujeto: str, regla: str, minutos: int, ahora: datetime
) -> datetime | None:
    """Crea el bloqueo si no hay uno vigente. Devuelve su ``hasta`` si lo creo."""
    if await repositorio.bloqueo_vigente(sesion, tipo, sujeto, ahora) is not None:
        return None
    hasta = ahora + timedelta(minutes=minutos)
    await repositorio.insertar_bloqueo(
        sesion,
        bloqueo_id=uuid6.uuid7(),
        tipo=tipo,
        sujeto=sujeto,
        motivo=regla,
        hasta=hasta,
        ahora=ahora,
    )

    async def contar() -> None:
        metricas.m().bloqueos.add(1, {"tipo": tipo})  # CS-37; tipo: acceso, pago, ...

    al_confirmar(sesion, contar)
    # El sujeto de un bloqueo de acceso es un indice ciego: no se registra (E10 §7.3).
    _registro.warning("bloqueo_creado", tipo=tipo, regla=regla, minutos=minutos)
    return hasta


async def registrar_fallo(
    tipo: str,
    sujeto: str | UUID,
    *,
    sesion: AsyncSession | None = None,
    ahora: datetime | None = None,
) -> None:
    """Un fallo que cuenta para R1 (``acceso``, sujeto = correo) o R2 (``pago``, sujeto = cuenta).

    - ``acceso``: en su propia transaccion (la de la peticion se revierte con ``CODIGO_INVALIDO``).
      El contador es de Redis; si no responde, no se cuenta (falla abierta) y se registra.
    - ``pago``: dentro de la transaccion del resultado del pago (E09 §5.2, ``sesion`` y ``ahora``
      obligatorios). Evalua R2 y R5 con los rechazos guardados.
    """
    if tipo == "acceso":
        await _fallo_de_acceso(str(sujeto))
        return
    if tipo != "pago" or sesion is None or ahora is None:
        raise ValueError("registrar_fallo('pago') necesita sesion y ahora")
    if _entorno is None:
        return
    cuenta_id = UUID(str(sujeto))
    await evaluar_pagos_rechazados(sesion, cuenta_id, ahora)
    await _evaluar_medios_rechazados(sesion, cuenta_id, None, ahora)


async def _fallo_de_acceso(correo: str) -> None:
    entorno = _entorno
    if entorno is None:
        return
    sujeto = _sujeto_ciego(entorno, correo)
    ventana = int(dominio.VENTANA_ACCESO.total_seconds())
    fallos = await entorno.limitador.sumar("acceso_fallido", sujeto, ventana)
    if fallos is None:
        return
    async with entorno.bd.transaccion() as sesion:
        maximo = await parametros.valor(sesion, "acceso_max_intentos")
        if not dominio.r1_bloquea(fallos, maximo):
            return
        await repositorio.candado(sesion, f"acceso:{sujeto}")
        minutos = await parametros.valor(sesion, "acceso_bloqueo_min")
        await _bloquear(sesion, "acceso", sujeto, "acceso_fallido", minutos, entorno.reloj.ahora())
    # Ya bloqueado: los fallos que llevaron al bloqueo no cuentan para el siguiente.
    await entorno.limitador.borrar("acceso_fallido", sujeto)


async def evaluar_pagos_rechazados(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    """R2. Cuenta los rechazos de la cuenta en 30 min, pero solo los posteriores al ultimo bloqueo:
    si ``pago_bloqueo_min`` fuera menor que la ventana, los rechazos que ya bloquearon una vez no
    vuelven a bloquear al vencer."""
    fuente = _fuentes.rechazos_pago
    if fuente is None or _entorno is None:
        return
    sujeto = str(cuenta_id)
    await repositorio.candado(sesion, f"pago:{sujeto}")
    if await repositorio.bloqueo_vigente(sesion, "pago", sujeto, ahora) is not None:
        return
    desde = ahora - dominio.VENTANA_RECHAZOS
    ultimo = await repositorio.ultimo_bloqueo_creado(sesion, "pago", sujeto)
    if ultimo is not None and ultimo > desde:
        desde = ultimo
    rechazos = await fuente(sesion, cuenta_id, desde)
    if dominio.r2_bloquea(
        len(rechazos), await parametros.valor(sesion, "pago_rechazos_para_bloqueo")
    ):
        minutos = await parametros.valor(sesion, "pago_bloqueo_min")
        await _bloquear(sesion, "pago", sujeto, "pagos_rechazados", minutos, ahora)


# --- alertas (R3 a R6) -----------------------------------------------------------------------


async def _alertar(
    sesion: AsyncSession,
    regla: str,
    cuenta_id: UUID,
    compra_id: UUID | None,
    detalle: dict[str, Any],
    ahora: datetime,
) -> UUID | None:
    """Crea la alerta y su evento, salvo que la misma condicion ya tenga una (duda 278)."""
    await repositorio.candado(sesion, f"alerta:{regla}:{cuenta_id}")
    durante = dominio.DEDUPLICAR_DURANTE[regla]
    if await repositorio.alerta_reciente(
        sesion,
        regla=regla,
        cuenta_id=cuenta_id,
        desde=None if durante is None else ahora - durante,
        funcion_id=detalle.get("funcion_id") if regla == "acaparamiento" else None,
    ):
        return None
    alerta_id = uuid6.uuid7()
    await repositorio.insertar_alerta(
        sesion,
        alerta_id=alerta_id,
        regla=regla,
        cuenta_id=cuenta_id,
        compra_id=compra_id,
        detalle=detalle,
        ahora=ahora,
    )
    await outbox.publicar(
        sesion,
        "antifraude.alerta_creada",
        alerta_id,
        {"alerta_id": str(alerta_id), "regla": regla},
        ahora=ahora,
    )
    _registro.warning("alerta_antifraude", regla=regla, cuenta_id=str(cuenta_id))
    return alerta_id


async def _evaluar_medios_rechazados(
    sesion: AsyncSession, cuenta_id: UUID, compra_id: UUID | None, ahora: datetime
) -> None:
    """R5. El servidor solo ve tokens de un uso: cada token rechazado distinto cuenta como un medio
    distinto (duda 82 de la verificadora, duda 280)."""
    fuente = _fuentes.rechazos_pago
    if fuente is None:
        return
    rechazos = await fuente(sesion, cuenta_id, ahora - dominio.VENTANA_MEDIOS)
    medios = len({r.huella for r in rechazos})
    if dominio.r5_alerta(medios):
        detalle = {"medios_rechazados": medios, "ventana_min": 60}
        await _alertar(sesion, "tarjetas_distintas", cuenta_id, compra_id, detalle, ahora)


async def evaluar_compra(sesion: AsyncSession, datos: dict[str, Any], ahora: datetime) -> None:
    """``compra.completada`` (E08 §1.2): R3, R4 y R5. Sin cuenta (taquilla anonima), nada."""
    if datos.get("cuenta_id") is None or _entorno is None:
        return
    cuenta_id = UUID(str(datos["cuenta_id"]))
    compra_id = None if datos.get("compra_id") is None else UUID(str(datos["compra_id"]))
    if _fuentes.compras_completadas is not None:
        completadas = await _fuentes.compras_completadas(
            sesion, cuenta_id, ahora - dominio.VENTANA_COMPRAS
        )
        maximo = await parametros.valor(sesion, "antifraude_max_compras_hora")
        if dominio.r3_alerta(completadas, maximo):
            detalle: dict[str, Any] = {
                "compras_completadas": completadas,
                "maximo": maximo,
                "ventana_min": 60,
            }
            await _alertar(sesion, "velocidad_compras", cuenta_id, compra_id, detalle, ahora)
    if _fuentes.entradas_vivas is not None and datos.get("funcion_id") is not None:
        funcion_id = UUID(str(datos["funcion_id"]))
        vivas = await _fuentes.entradas_vivas(sesion, cuenta_id, funcion_id)
        if dominio.r4_alerta(vivas):
            detalle = {"funcion_id": str(funcion_id), "entradas_vivas": vivas}
            await _alertar(sesion, "acaparamiento", cuenta_id, compra_id, detalle, ahora)
    await _evaluar_medios_rechazados(sesion, cuenta_id, compra_id, ahora)


async def evaluar_reventa(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    """R6, con ``oferta.publicada`` (duda 281)."""
    if _fuentes.ofertas_publicadas is None or _entorno is None:
        return
    ofertas = await _fuentes.ofertas_publicadas(sesion, cuenta_id, ahora - dominio.VENTANA_OFERTAS)
    if dominio.r6_alerta(ofertas):
        detalle = {"ofertas_publicadas": ofertas, "ventana_dias": 7}
        await _alertar(sesion, "reventa_intensiva", cuenta_id, None, detalle, ahora)


# --- vistas y revision (E07 §14) -------------------------------------------------------------


def vista(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "regla": f.regla,
        "cuenta_id": None if f.cuenta_id is None else str(f.cuenta_id),
        "compra_id": None if f.compra_id is None else str(f.compra_id),
        "detalle": f.detalle,
        "estado": f.estado,
        "creado_en": en_lima(f.creado_en),
    }


async def listar(
    sesion: AsyncSession, estado: str | None, limite: int, cursor: tuple[datetime, UUID] | None
) -> tuple[dict[str, Any], tuple[datetime, UUID] | None]:
    filas = await repositorio.listar_alertas(sesion, estado, limite + 1, cursor)
    siguiente = None
    if len(filas) > limite:
        ultima = filas[limite - 1]
        siguiente = (ultima.creado_en, ultima.id)
    return {"items": [vista(f) for f in filas[:limite]]}, siguiente


async def revisar(sesion: AsyncSession, alerta_id: UUID) -> dict[str, Any]:
    """Idempotente: revisar una alerta ya revisada responde lo mismo."""
    await repositorio.revisar_alerta(sesion, alerta_id)
    fila = await repositorio.alerta(sesion, alerta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa alerta.")
    return vista(fila)


# --- lo que ``cuentas`` (N1) usa sin importar este modulo (E03 §7.3) ------------------------


class VigilanciaAntifraude:
    """Implementa ``cuentas.Vigilancia``: R1 y los limites de ``POST /autenticacion/codigos`` y
    por cuenta, que cuentas aplica en sus rutas."""

    async def limitar(self, sesion: AsyncSession | None, alcance: str, sujeto: str) -> None:
        await verificar_limite(alcance, sujeto, sesion=sesion)

    async def acceso_bloqueado(self, sesion: AsyncSession, correo: str, ahora: datetime) -> bool:
        return await esta_bloqueado(sesion, "acceso", correo, ahora) is not None

    async def acceso_fallido(self, correo: str) -> None:
        await registrar_fallo("acceso", correo)
