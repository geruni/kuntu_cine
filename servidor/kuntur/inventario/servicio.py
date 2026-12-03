"""Apartar, liberar y expirar asientos; el mapa de una funcion (E09 §3–4; E07 §4.2, §6.1).

Lo que no puede venderse dos veces se decide aqui, en PostgreSQL: ``FOR UPDATE SKIP LOCKED``
sobre ``asiento_funcion`` y ``UPDATE … WHERE estado = 'libre'`` (RNF-FIA-01). El pase de la fila y
el canal en vivo los pone quien llama (``compras``, ``cartelera``): son modulos superiores (E03 §4).
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

import uuid6
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.inventario import dominio, repositorio, sugerencia
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima
from kuntur.precios import fachada as precios

Canal = Literal["web", "taquilla", "interno"]
MotivoLiberacion = Literal["vencido", "cancelado", "fallido"]
LOTE_EXPIRAR = 200  # E09 §4.3


@dataclass(frozen=True)
class Titular:
    canal: Canal
    cuenta_id: UUID | None = None
    turno_caja_id: UUID | None = None


@dataclass(frozen=True)
class LimitesPreventa:
    """E09 §3 reglas 1 y 2 en una preventa: el maximo por compra de la preventa y, si hay
    cuenta, cuantos asientos ya tiene en las funciones de la pelicula con preventa (``ya``)."""

    max_por_compra: int
    max_por_cuenta: int | None = None
    ya: int = 0


@dataclass(frozen=True)
class Cambio:
    """Un cambio de estado para ``asientos.cambiados`` (E08 §2)."""

    asiento_id: UUID
    estado: str
    version: int

    def a_json(self) -> dict[str, Any]:
        return {"asiento_id": str(self.asiento_id), "estado": self.estado, "version": self.version}


@dataclass(frozen=True)
class Resultado:
    apartado: dict[str, Any]
    funcion_id: UUID
    cambios: list[Cambio]
    vence_en: datetime


def _plano(filas: Sequence[Any]) -> dict[UUID, dominio.Asiento]:
    return {
        f.id: dominio.Asiento(
            f.id,
            f.fila,
            f.numero,
            f.etiqueta,
            f.tipo,
            f.clase_precio,
            f.columna,
            f.pareja_asiento_id,
        )
        for f in filas
    }


def _jsonb(crudo: Any) -> Any:
    return json.loads(crudo) if isinstance(crudo, str) else crudo


def _ocupacion(estados: Sequence[Any]) -> Decimal:
    ocupados = sum(1 for e in estados if e.estado in ("apartado", "vendido"))
    bloqueados = sum(1 for e in estados if e.estado == "bloqueado")
    return precios.dominio.ocupacion_actual(ocupados, 0, len(estados), bloqueados)


# --- vistas ------------------------------------------------------------------------------


async def vista_apartado(
    sesion: AsyncSession, ap: Any, plano: dict[UUID, dominio.Asiento] | None = None
) -> dict[str, Any]:
    """``apartado`` de E07 §6.1."""
    if plano is None:
        funcion = await catalogo.obtener_funcion(sesion, ap.funcion_id)
        plano = _plano(await catalogo.plano_de_sala(sesion, funcion.sala_id))
    asientos = []
    for fila in await repositorio.asientos_de_apartado(sesion, ap.id):
        a = plano.get(fila.asiento_id)
        precios_tipo: dict[str, int] = _jsonb(fila.precios_por_tipo)
        tipo = a.tipo if a else "regular"
        asientos.append(
            {
                "asiento_id": str(fila.asiento_id),
                "etiqueta": a.etiqueta if a else None,
                "tipo": tipo,
                "precios_por_tipo": {t: a_texto(c) for t, c in precios_tipo.items()},
                "tipos_permitidos": dominio.tipos_permitidos(tipo, list(precios_tipo)),
            }
        )
    asientos.sort(key=lambda x: (x["etiqueta"] or "", x["asiento_id"]))
    return {
        "id": str(ap.id),
        "funcion_id": str(ap.funcion_id),
        "estado": ap.estado,
        "creado_en": en_lima(ap.creado_en),
        "vence_en": en_lima(ap.vence_en),
        "asientos": asientos,
    }


# --- apartar (E09 §3, §4.1) ----------------------------------------------------------------


def _no_disponibles(ids: Sequence[UUID]) -> ErrorDeNegocio:
    return ErrorDeNegocio(
        "ASIENTO_NO_DISPONIBLE",
        "Uno o mas asientos ya no estan disponibles.",
        asiento_ids=[str(i) for i in ids],
    )


async def apartar(
    sesion: AsyncSession,
    funcion: Any,
    asiento_ids: Sequence[UUID],
    titular: Titular,
    ambito_fila: str,
    ahora: datetime,
    limites: LimitesPreventa | None = None,
    *,
    reglas_de_venta: bool = True,
) -> Resultado:
    """Todo o nada. Quien llama ya verifico la venta del canal y el pase (E09 §4.1).

    ``reglas_de_venta=False`` (cortesias, E09 §16): sin el maximo por compra ni el asiento aislado,
    que son reglas comerciales de quien compra; el cupo de la cortesia lo pone su modulo. Siguen
    los restringidos (S-14, la pareja de la silla de ruedas) y la disponibilidad (duda 263).

    Orden de las reglas (E09 §3): cantidad, limite por cuenta en preventa (``limites``),
    restringidos, disponibilidad, aislado, uno por funcion. RN-12 se mira tambien **antes** de
    bloquear (sin bloqueo): repetir el apartado con los mismos asientos es
    ``APARTADO_ACTIVO_EXISTENTE`` y no ``ASIENTO_NO_DISPONIBLE`` (CA-RF-CLI-05-4, CB-11;
    duda 72). El indice unico sigue siendo la defensa final.
    """
    pedidos = list(dict.fromkeys(asiento_ids))
    maximo = (
        limites.max_por_compra
        if limites is not None
        else await parametros.valor(sesion, "max_asientos_por_compra")
    )
    if not 1 <= len(pedidos) <= (maximo if reglas_de_venta else len(pedidos)) or len(
        pedidos
    ) != len(asiento_ids):
        raise ErrorDeNegocio(
            "LIMITE_ASIENTOS", f"Puede apartar de 1 a {maximo} asientos.", maximo=maximo
        )
    if limites is not None and limites.max_por_cuenta is not None:
        disponibles = max(limites.max_por_cuenta - limites.ya, 0)
        if len(pedidos) > disponibles:
            # ``disponibles`` es el dato de E09 §3; ``maximo`` y ``ya_tiene`` dan el texto de E12
            # §6 ("Puedes comprar hasta 6 … Ya tienes 4."), que la web ya arma (duda 205).
            raise ErrorDeNegocio(
                "LIMITE_ASIENTOS",
                f"En esta preventa puede comprar {disponibles} asiento(s) mas.",
                disponibles=disponibles,
                maximo=limites.max_por_cuenta,
                ya_tiene=limites.ya,
            )
    # Antes de bloquear solo hacen falta los asientos pedidos (ajenos, restringidos; despues,
    # precios y vista). La sala entera se lee tras el bloqueo y solo para el asiento aislado: en
    # la prueba 4.3 (V01) cada perdedor armaba 150 asientos para recibir un 409 (T-053).
    plano = _plano(await catalogo.plano_de_sala(sesion, funcion.sala_id, solo=pedidos))
    ajenos = [i for i in pedidos if i not in plano]
    if ajenos:
        raise _no_disponibles(ajenos)
    restringidos = dominio.restringidos(pedidos, plano)
    if restringidos:
        raise ErrorDeNegocio(
            "ASIENTO_RESTRINGIDO",
            "Un asiento de acompanante se aparta junto con su silla de ruedas.",
            asiento_ids=sorted(str(i) for i in restringidos),
        )
    if (
        titular.canal == "web"
        and titular.cuenta_id is not None
        and await repositorio.apartado_activo_de(sesion, funcion.id, titular.cuenta_id)
    ):
        raise ErrorDeNegocio("APARTADO_ACTIVO_EXISTENTE")

    bloqueados = set(await repositorio.bloquear_libres(sesion, funcion.id, pedidos))
    faltan = [i for i in pedidos if i not in bloqueados]
    if faltan:
        raise _no_disponibles(faltan)
    estados = await repositorio.estados(sesion, funcion.id)
    no_libres = {e.asiento_id for e in estados if e.estado != "libre"}
    solos = []
    if reglas_de_venta:
        sala = await catalogo.plano_de_sala(sesion, funcion.sala_id)
        solos = dominio.aislados(list(_plano(sala).values()), no_libres, pedidos)
    if solos:
        raise ErrorDeNegocio(
            "ASIENTO_AISLADO",
            "La seleccion deja un asiento solo.",
            asientos_aislados=sorted({a.etiqueta for a in solos}),
        )

    # Precios congelados: una vez por clase presente, con la ocupacion previa (RF-GER-07, RN-16).
    calc = await precios.calculadora(sesion, ahora, [funcion.id])
    ocupacion = _ocupacion(estados)
    fp = precios.dominio.FuncionPrecio(
        funcion.sede_id, funcion.formato, funcion.inicia_en, funcion.id
    )
    por_clase = {
        clase: calc.calcular(fp, clase, ocupacion)
        for clase in {plano[i].clase_precio for i in pedidos}
    }
    apartado_id = uuid6.uuid7()
    duracion = await parametros.valor(sesion, "apartado_duracion_seg")
    vence_en = ahora + timedelta(seconds=duracion)
    try:
        async with sesion.begin_nested():
            await repositorio.insertar_apartado(
                sesion,
                {
                    "id": apartado_id,
                    "funcion_id": funcion.id,
                    "canal": titular.canal,
                    "cuenta_id": titular.cuenta_id,
                    "turno_caja_id": titular.turno_caja_id,
                    "ambito_fila": ambito_fila,
                    "version_precios_id": next(iter(por_clase.values())).version_precios_id,
                    "creado_en": ahora,
                    "vence_en": vence_en,
                },
            )
    except IntegrityError as e:
        if "apartado_activo" in str(e.orig):
            raise ErrorDeNegocio("APARTADO_ACTIVO_EXISTENTE") from None
        raise
    await repositorio.insertar_asientos_apartado(
        sesion,
        [
            {
                "apartado_id": apartado_id,
                "asiento_id": i,
                "precio_adulto_centimos": por_clase[plano[i].clase_precio].adulto_centimos,
                "precios_por_tipo": json.dumps(por_clase[plano[i].clase_precio].precios),
                "detalle_precio": json.dumps(por_clase[plano[i].clase_precio].detalle()),
            }
            for i in pedidos
        ],
    )
    marcados = await repositorio.marcar_apartados(sesion, funcion.id, pedidos, apartado_id, ahora)
    if len(marcados) != len(pedidos):
        # Con los asientos bloqueados no deberia pasar: mejor revertir que vender a medias.
        raise RuntimeError("asiento_funcion cambio con el bloqueo tomado")
    await outbox.publicar(
        sesion,
        "apartado.creado",
        apartado_id,
        {
            "apartado_id": str(apartado_id),
            "funcion_id": str(funcion.id),
            "asiento_ids": [str(i) for i in pedidos],
        },
        ahora=ahora,
    )
    ap = await repositorio.apartado(sesion, apartado_id)
    return Resultado(
        apartado=await vista_apartado(sesion, ap, plano),
        funcion_id=funcion.id,
        cambios=[Cambio(m.asiento_id, "apartado", m.version) for m in marcados],
        vence_en=vence_en,
    )


async def disponibilidad(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> tuple[int, int]:
    """``(libres, apartados)`` entre todas las funciones (E09 §6.5: agotado y pausa)."""
    if not funcion_ids:
        return 0, 0
    fila = await repositorio.libres_y_apartados(sesion, list(funcion_ids))
    return int(fila.libres), int(fila.apartados)


async def asientos_apartados_de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, funcion_ids: Sequence[UUID]
) -> int:
    """E09 §3 regla 2 (CB-39): lo que la cuenta tiene apartado y aun no es entrada."""
    if not funcion_ids:
        return 0
    return await repositorio.apartados_de_cuenta(sesion, cuenta_id, list(funcion_ids))


# --- bloqueos (E05 §2.1; RF-OPE-03; S-25) ------------------------------------------------

MOTIVO_CORTESIA_PENDIENTE = "cortesia_pendiente"  # E09 §16: los de una cortesia masiva


async def bloquear(
    sesion: AsyncSession,
    funcion_id: UUID,
    asiento_ids: Sequence[UUID],
    motivo: str,
    ahora: datetime,
) -> list[Cambio]:
    """``libre → bloqueado`` todo o nada: si alguno no esta ``libre`` (o lo esta tomando otra
    transaccion), ``ASIENTO_NO_DISPONIBLE`` con esos asientos. Quien llama publica los cambios
    en vivo despues del ``COMMIT``."""
    pedidos = list(dict.fromkeys(asiento_ids))
    if not pedidos:
        raise ErrorDeNegocio("VALIDACION", "Elige al menos un asiento.", campo="asiento_ids")
    tomados = set(await repositorio.bloquear_libres(sesion, funcion_id, pedidos))
    faltan = [i for i in pedidos if i not in tomados]
    if faltan:
        raise _no_disponibles(faltan)
    filas = await repositorio.bloquear_asientos(sesion, funcion_id, pedidos, motivo, ahora)
    if len(filas) != len(pedidos):
        raise RuntimeError("asiento_funcion cambio con el bloqueo tomado")
    return [Cambio(f.asiento_id, "bloqueado", f.version) for f in filas]


async def desbloquear(
    sesion: AsyncSession,
    funcion_id: UUID,
    asiento_ids: Sequence[UUID],
    ahora: datetime,
    *,
    de_cortesia: bool,
) -> list[Cambio] | None:
    """``bloqueado → libre`` todo o nada. Con ``de_cortesia``, solo los bloqueados por una
    cortesia pendiente; sin el, solo los de un bloqueo de operaciones (los de una cortesia se
    sueltan al resolverla). ``None`` si alguno no cumple: quien llama decide el error."""
    pedidos = list(dict.fromkeys(asiento_ids))
    if not pedidos:
        return None
    tomados = await repositorio.tomar_bloqueados(sesion, funcion_id, pedidos)
    validos = [f for f in tomados if (f.motivo_bloqueo == MOTIVO_CORTESIA_PENDIENTE) == de_cortesia]
    if len(validos) != len(pedidos):
        return None
    filas = await repositorio.desbloquear_asientos(sesion, funcion_id, pedidos, ahora)
    if len(filas) != len(pedidos):
        raise RuntimeError("asiento_funcion cambio con el bloqueo tomado")
    return [Cambio(f.asiento_id, "libre", f.version) for f in filas]


# --- liberar y expirar (E09 §4.2, §4.3) ---------------------------------------------------


async def apartados_activos_de_turno(sesion: AsyncSession, turno_caja_id: UUID) -> int:
    """Para el cierre de caja (E09 §17.2): no se cierra un turno con apartados ``activo``."""
    return await repositorio.activos_de_turno(sesion, turno_caja_id)


async def liberar_apartado(
    sesion: AsyncSession, apartado_id: UUID, motivo: MotivoLiberacion, ahora: datetime
) -> list[Cambio] | None:
    """``activo → <motivo>`` y sus asientos a ``libre``. ``None`` si ya no estaba activo."""
    ap = await repositorio.apartado(sesion, apartado_id, bloquear=True)
    if ap is None or ap.estado != "activo":
        return None
    if not await repositorio.cerrar_apartado(sesion, apartado_id, motivo, ahora):
        return None
    liberados = await repositorio.liberar_asientos(sesion, apartado_id, ahora)
    await outbox.publicar(
        sesion,
        "apartado.liberado",
        apartado_id,
        {
            "apartado_id": str(apartado_id),
            "funcion_id": str(ap.funcion_id),
            "asiento_ids": [str(f.asiento_id) for f in liberados],
            "motivo": motivo,
        },
        ahora=ahora,
    )
    return [Cambio(f.asiento_id, "libre", f.version) for f in liberados]


async def activos_de_funcion(sesion: AsyncSession, funcion_id: UUID) -> list[UUID]:
    """Los apartados ``activo`` de una funcion (E09 §8 (a): se liberan al cancelarla)."""
    return await repositorio.activos_de_funcion(sesion, funcion_id)


async def apartado_de(sesion: AsyncSession, apartado_id: UUID, *, bloquear: bool = False) -> Any:
    return await repositorio.apartado(sesion, apartado_id, bloquear=bloquear)


# --- venta (E09 §5.3) --------------------------------------------------------------------


@dataclass(frozen=True)
class AsientoCongelado:
    """Lo que el apartado congelo para un asiento, con su etiqueta y tipo (para crear la compra)."""

    asiento_id: UUID
    etiqueta: str
    tipo: str
    precio_adulto_centimos: int
    precios_por_tipo: dict[str, int]
    tipos_permitidos: list[str]
    detalle_precio: Any


async def asientos_congelados(sesion: AsyncSession, ap: Any) -> list[AsientoCongelado]:
    funcion = await catalogo.obtener_funcion(sesion, ap.funcion_id)
    plano = _plano(await catalogo.plano_de_sala(sesion, funcion.sala_id))
    resultado = []
    for fila in await repositorio.asientos_de_apartado(sesion, ap.id):
        a = plano[fila.asiento_id]
        precios_tipo: dict[str, int] = _jsonb(fila.precios_por_tipo)
        resultado.append(
            AsientoCongelado(
                asiento_id=fila.asiento_id,
                etiqueta=a.etiqueta,
                tipo=a.tipo,
                precio_adulto_centimos=int(fila.precio_adulto_centimos),
                precios_por_tipo=precios_tipo,
                tipos_permitidos=dominio.tipos_permitidos(a.tipo, list(precios_tipo)),
                detalle_precio=_jsonb(fila.detalle_precio),
            )
        )
    return resultado


async def bloquear_asientos_de_apartado(sesion: AsyncSession, apartado_id: UUID) -> list[UUID]:
    return await repositorio.bloquear_asientos_de_apartado(sesion, apartado_id)


async def marcar_vendidos(
    sesion: AsyncSession, apartado_id: UUID, entradas: dict[UUID, UUID], ahora: datetime
) -> list[Cambio]:
    """``apartado → vendido`` (con su ``entrada_id``) y el apartado ``activo → convertido``, en la
    transaccion de quien llama (E05 §2.1). Quien llama ya bloqueo el apartado y sus asientos y
    verifico que siguen siendo suyos: si algo cambio igual, se lanza y se revierte todo."""
    asiento_ids = sorted(entradas)
    marcados = await repositorio.marcar_vendidos(
        sesion, apartado_id, asiento_ids, [entradas[a] for a in asiento_ids], ahora
    )
    if len(marcados) != len(asiento_ids):
        raise RuntimeError("asiento_funcion cambio con el bloqueo tomado")
    if not await repositorio.cerrar_apartado(sesion, apartado_id, "convertido", ahora):
        raise RuntimeError("el apartado dejo de estar activo con el bloqueo tomado")
    return [Cambio(m.asiento_id, "vendido", m.version) for m in marcados]


async def bloquear_vendidos(
    sesion: AsyncSession, funcion_id: UUID, entrada_ids: Sequence[UUID]
) -> list[UUID]:
    """Primer paso de una devolucion: bloquea los asientos (orden ``asiento_id``) **antes** de
    tocar las entradas, como pide el orden de bloqueo (``asiento_funcion`` → ``entrada``)."""
    return await repositorio.bloquear_vendidos(sesion, funcion_id, entrada_ids)


async def liberar_vendidos(
    sesion: AsyncSession, funcion_id: UUID, entrada_ids: Sequence[UUID], ahora: datetime
) -> list[Cambio]:
    """``vendido → libre`` para los asientos de esas entradas (RN-30). Quien llama ya los bloqueo
    con ``bloquear_vendidos`` y ya anulo las entradas."""
    filas = await repositorio.liberar_vendidos(sesion, funcion_id, entrada_ids, ahora)
    return [Cambio(f.asiento_id, "libre", f.version) for f in filas]


async def reasignar_entrada(
    sesion: AsyncSession,
    funcion_id: UUID,
    asiento_id: UUID,
    entrada_anterior_id: UUID,
    entrada_nueva_id: UUID,
    ahora: datetime,
) -> bool:
    """Reventa (E09 §11.3): el asiento vendido pasa a la entrada nueva del comprador sin dejar de
    estar ``vendido`` (no hay cambio visible en el mapa). Quien llama ya lo bloqueo con
    ``bloquear_vendidos`` y ya anulo la entrada anterior. Falso si el asiento no apuntaba a ella."""
    return await repositorio.reasignar_entrada(
        sesion, funcion_id, asiento_id, entrada_anterior_id, entrada_nueva_id, ahora
    )


async def vencidos(sesion: AsyncSession, ahora: datetime) -> list[UUID]:
    return await repositorio.vencidos(sesion, ahora, LOTE_EXPIRAR)


# --- mapa (E07 §4.2) ---------------------------------------------------------------------


async def mapa(
    sesion: AsyncSession, funcion: Any, cuenta_id: UUID | None, ahora: datetime
) -> dict[str, Any]:
    plano = _plano(await catalogo.plano_de_sala(sesion, funcion.sala_id))
    estados = {e.asiento_id: e for e in await repositorio.estados(sesion, funcion.id)}
    calc = await precios.calculadora(sesion, ahora, [funcion.id])
    ocupacion = _ocupacion(list(estados.values()))
    fp = precios.dominio.FuncionPrecio(
        funcion.sede_id, funcion.formato, funcion.inicia_en, funcion.id
    )
    tabla: dict[str, dict[str, str]] = {}
    for clase in sorted({a.clase_precio for a in plano.values()}):
        r = calc.intentar(fp, clase, ocupacion)
        if r is not None:
            tabla[clase] = {t: a_texto(c) for t, c in r.precios.items()}
    asientos = []
    for a in sorted(plano.values(), key=lambda x: (x.fila, x.columna)):
        e = estados.get(a.id)
        if e is None:
            continue  # asiento agregado despues de crear la funcion: no se vende
        asientos.append(
            {
                "id": str(a.id),
                "etiqueta": a.etiqueta,
                "fila": a.fila,
                "numero": a.numero,
                "columna": a.columna,
                "tipo": a.tipo,
                "clase_precio": a.clase_precio,
                "pareja_asiento_id": None
                if a.pareja_asiento_id is None
                else str(a.pareja_asiento_id),
                "estado": e.estado,
                "version": e.version,
            }
        )
    mio = None
    if cuenta_id is not None:
        ap = await repositorio.apartado_activo_de(sesion, funcion.id, cuenta_id)
        if ap is not None:
            mio = {
                "id": str(ap.id),
                "vence_en": en_lima(ap.vence_en),
                "asiento_ids": [
                    str(f.asiento_id) for f in await repositorio.asientos_de_apartado(sesion, ap.id)
                ],
            }
    return {
        "funcion_id": str(funcion.id),
        "generado_en": en_lima(ahora),
        "sala": {
            "filas": sorted({a.fila for a in plano.values()}),
            "columnas": max((a.columna for a in plano.values()), default=0),
        },
        "precios": tabla,
        "asientos": asientos,
        "mi_apartado": mio,
    }


# --- sugerencia (E09 §14) ----------------------------------------------------------------


async def sugerir(
    sesion: AsyncSession,
    funcion: Any,
    cantidad: int,
    preferencia: sugerencia.Preferencia,
    presupuesto_centimos: int | None,
    ahora: datetime,
) -> dict[str, Any]:
    """``POST /funciones/{id}/sugerencias`` (E07 §4). No aparta: solo lee (E09 §14).

    El precio adulto sale del motor con la ocupacion del momento, como el mapa; el que vale es el
    que se congele al apartar.
    """
    maximo = await parametros.valor(sesion, "max_asientos_por_compra")
    if not 1 <= cantidad <= maximo:
        # Mismo tope que apartar (E09 §3 regla 1): sugerir mas no serviria de nada.
        raise ErrorDeNegocio(
            "LIMITE_ASIENTOS", f"Puede apartar de 1 a {maximo} asientos.", maximo=maximo
        )
    plano = _plano(await catalogo.plano_de_sala(sesion, funcion.sala_id))
    estados = await repositorio.estados(sesion, funcion.id)
    con_estado = {e.asiento_id for e in estados}
    # Un asiento sin fila en asiento_funcion (agregado despues de crear la funcion) no se vende.
    no_libres = {e.asiento_id for e in estados if e.estado != "libre"} | (set(plano) - con_estado)
    calc = await precios.calculadora(sesion, ahora, [funcion.id])
    ocupacion = _ocupacion(estados)
    fp = precios.dominio.FuncionPrecio(
        funcion.sede_id, funcion.formato, funcion.inicia_en, funcion.id
    )
    precio_de: dict[str, int | None] = {}
    for clase in {a.clase_precio for a in plano.values()}:
        r = calc.intentar(fp, clase, ocupacion)
        precio_de[clase] = None if r is None else r.adulto_centimos
    s = sugerencia.sugerir(
        list(plano.values()), no_libres, cantidad, preferencia, precio_de, presupuesto_centimos
    )
    if s.motivo is not None or s.total_adulto_centimos is None:
        return {"asiento_ids": [], "motivo": s.motivo}
    return {
        "asiento_ids": [str(i) for i in s.asiento_ids],
        "total_adulto": a_texto(s.total_adulto_centimos),
        "motivo": None,
    }
