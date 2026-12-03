"""Casos de uso del catalogo (T-011): sedes, salas, asientos, peliculas y funciones (RN-01 a 03).

Al crear funciones, ``asiento_funcion`` (``inventario``) y ``aforo_funcion`` (``ingreso``) se
crean en la **misma transaccion** (E06 §3). Esos modulos estan por encima de ``catalogo``
(E03 §4): se registran con ``registrar_al_crear_funciones`` desde ``principal`` (duda 50).
"""

import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

import uuid6
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor, registrar
from kuntur.catalogo import dominio, repositorio
from kuntur.cuentas.fachada import Usuario, alcance_de, exigir_permiso, exigir_sede
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

PERMISO_CATALOGO = "catalogo.administrar"
PERMISO_PREVENTAS = "preventa.administrar"


@dataclass(frozen=True)
class FuncionCreada:
    funcion_id: UUID
    sala_id: UUID
    sede_id: UUID
    capacidad: int
    asiento_ids: list[UUID]


AlCrearFunciones = Callable[[AsyncSession, list[FuncionCreada], datetime], Awaitable[None]]
_AL_CREAR: list[AlCrearFunciones] = []


def registrar_al_crear_funciones(accion: AlCrearFunciones) -> None:
    if accion not in _AL_CREAR:
        _AL_CREAR.append(accion)


@dataclass(frozen=True)
class FuncionPorValidar:
    sede_id: UUID
    formato: str
    clase_precio: str
    inicia_en: datetime


# Validaciones de modulos superiores antes de crear una funcion por la API (S-43: una sede no vende
# sin precios base; ``precios`` esta por encima de ``catalogo``, E03 §4). Lanzan ErrorDeNegocio.
AlValidarFuncion = Callable[[AsyncSession, FuncionPorValidar, datetime], Awaitable[None]]
_AL_VALIDAR: list[AlValidarFuncion] = []


def registrar_al_validar_funcion(accion: AlValidarFuncion) -> None:
    if accion not in _AL_VALIDAR:
        _AL_VALIDAR.append(accion)


def _validacion(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


def _texto(valor: Any) -> Any:
    return str(valor) if isinstance(valor, UUID) else valor


# --- vistas ------------------------------------------------------------------------------


def vista_sede(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "codigo": f.codigo,
        "nombre": f.nombre,
        "ciudad": f.ciudad,
        "zona_precio": f.zona_precio,
        "direccion": f.direccion,
        "activa": f.activa,
    }


def vista_sala(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "sede_id": str(f.sede_id),
        "numero": f.numero,
        "tipo": f.tipo,
        "capacidad": f.capacidad,
        "activa": f.activa,
    }


def vista_pelicula(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "titulo": f.titulo,
        "sinopsis": f.sinopsis,
        "duracion_min": f.duracion_min,
        "clasificacion": f.clasificacion,
        "generos": list(f.generos),
        "poster_url": f.poster_url,
        "estreno_en": f.estreno_en.isoformat(),
        "popularidad_estimada": f"{f.popularidad_estimada:.2f}",
        "activa": f.activa,
    }


def vista_funcion(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "pelicula_id": str(f.pelicula_id),
        "titulo": f.titulo,
        "sede_id": str(f.sede_id),
        "sala_id": str(f.sala_id),
        "sala_numero": f.sala_numero,
        "formato": f.formato,
        "idioma": f.idioma,
        "inicia_en": en_lima(f.inicia_en),
        "termina_en": en_lima(f.termina_en),
        "ocupa_sala_hasta": en_lima(f.ocupa_sala_hasta),
        "venta_desde": en_lima(f.venta_desde),
        "estado": f.estado,
        "capacidad": f.capacidad,
        "reprogramada_desde_id": _texto(getattr(f, "reprogramada_desde_id", None)),
    }


# --- sedes (sede.administrar, S-43) ------------------------------------------------------


async def listar_sedes(sesion: AsyncSession, *, solo_activas: bool = False) -> list[dict[str, Any]]:
    return [vista_sede(f) for f in await repositorio.sedes(sesion, solo_activas=solo_activas)]


async def crear_sede(
    sesion: AsyncSession, usuario: Usuario, datos: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    sede_id = uuid6.uuid7()
    try:
        async with sesion.begin_nested():
            await repositorio.insertar_sede(sesion, {"id": sede_id, "activa": True, **datos})
    except IntegrityError:
        raise _validacion("codigo", "Ya existe una sede con ese codigo.") from None
    await registrar(
        sesion,
        _actor(usuario),
        "sede.creada",
        "sede",
        str(sede_id),
        {"codigo": datos["codigo"]},
        ahora=ahora,
    )
    fila = await repositorio.sede(sesion, sede_id)
    return vista_sede(fila)


async def modificar_sede(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID, cambios: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    actual = await repositorio.sede(sesion, sede_id, bloquear=True)
    if actual is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa sede.")
    antes = vista_sede(actual)
    despues = {**antes, **cambios}
    if (
        antes["activa"]
        and not despues["activa"]
        and await repositorio.funciones_futuras_de_sede(sesion, sede_id, ahora)
    ):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La sede tiene funciones futuras no canceladas.")
    try:
        async with sesion.begin_nested():
            await repositorio.actualizar_sede(
                sesion, sede_id, {k: despues[k] for k in despues if k != "id"}
            )
    except IntegrityError:
        raise _validacion("codigo", "Ya existe una sede con ese codigo.") from None
    await registrar(
        sesion,
        _actor(usuario),
        "sede.modificada",
        "sede",
        str(sede_id),
        {
            "antes": {k: antes[k] for k in cambios},
            "despues": {k: despues[k] for k in cambios},
        },
        ahora=ahora,
    )
    return vista_sede(await repositorio.sede(sesion, sede_id))


# --- peliculas (pelicula.administrar, S-42) ----------------------------------------------


def _fila_pelicula(pelicula_id: UUID, datos: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": pelicula_id,
        "titulo_busqueda": dominio.normalizar_titulo(datos["titulo"]),
        "activa": True,
        **datos,
    }


async def listar_peliculas(sesion: AsyncSession) -> list[dict[str, Any]]:
    return [vista_pelicula(f) for f in await repositorio.peliculas(sesion)]


async def crear_pelicula(sesion: AsyncSession, datos: dict[str, Any]) -> dict[str, Any]:
    pelicula_id = uuid6.uuid7()
    await repositorio.guardar_pelicula(sesion, _fila_pelicula(pelicula_id, datos), nueva=True)
    return vista_pelicula(await repositorio.pelicula(sesion, pelicula_id))


async def modificar_pelicula(
    sesion: AsyncSession, pelicula_id: UUID, cambios: dict[str, Any]
) -> dict[str, Any]:
    actual = await repositorio.pelicula(sesion, pelicula_id)
    if actual is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa pelicula.")
    datos = {
        "titulo": actual.titulo,
        "sinopsis": actual.sinopsis,
        "duracion_min": actual.duracion_min,
        "clasificacion": actual.clasificacion,
        "generos": list(actual.generos),
        "poster_url": actual.poster_url,
        "estreno_en": actual.estreno_en,
        "popularidad_estimada": actual.popularidad_estimada,
        **cambios,
    }
    fila = _fila_pelicula(pelicula_id, datos)
    fila["activa"] = cambios.get("activa", actual.activa)
    await repositorio.guardar_pelicula(sesion, fila, nueva=False)
    return vista_pelicula(await repositorio.pelicula(sesion, pelicula_id))


# --- salas y asientos (catalogo.administrar, sede) ---------------------------------------


def _filas_asientos(sala_id: UUID, planos: Sequence[dominio.AsientoPlano]) -> list[dict[str, Any]]:
    ids = {(a.fila, a.numero): uuid6.uuid7() for a in planos}
    return [
        {
            "id": ids[(a.fila, a.numero)],
            "sala_id": sala_id,
            "fila": a.fila,
            "numero": a.numero,
            "etiqueta": a.etiqueta,
            "tipo": a.tipo,
            "clase_precio": a.clase_precio,
            "columna": a.columna,
            "pareja_asiento_id": None if a.pareja is None else ids[(a.fila, a.pareja)],
        }
        for a in planos
    ]


async def listar_salas(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID | None
) -> list[dict[str, Any]]:
    if sede_id is None:
        sede_id = usuario.sede_id
    exigir_sede(usuario, PERMISO_CATALOGO, sede_id)
    return [vista_sala(f) for f in await repositorio.salas(sesion, sede_id)]


async def crear_sala(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID, numero: int, tipo: str
) -> dict[str, Any]:
    """La sala nace con la distribucion estandar de su tipo (V03 §3.2); se cambia con ``PUT
    /admin/salas/{id}/asientos`` (duda 51)."""
    if await repositorio.sede(sesion, sede_id) is None:
        raise _validacion("sede_id", "No existe esa sede.")
    exigir_sede(usuario, PERMISO_CATALOGO, sede_id)
    planos = dominio.distribucion(tipo)
    sala_id = uuid6.uuid7()
    try:
        async with sesion.begin_nested():
            await repositorio.insertar_salas(
                sesion,
                [
                    {
                        "id": sala_id,
                        "sede_id": sede_id,
                        "numero": numero,
                        "tipo": tipo,
                        "capacidad": len(planos),
                    }
                ],
            )
    except IntegrityError:
        raise _validacion("numero", "Ya existe una sala con ese numero en la sede.") from None
    await repositorio.insertar_asientos(sesion, _filas_asientos(sala_id, planos))
    return vista_sala(await repositorio.sala(sesion, sala_id))


async def _sala_de(sesion: AsyncSession, usuario: Usuario, sala_id: UUID) -> Any:
    sala = await repositorio.sala(sesion, sala_id, bloquear=True)
    if sala is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa sala.")
    exigir_sede(usuario, PERMISO_CATALOGO, sala.sede_id)  # la sede sale de la base (E10 §3)
    return sala


async def modificar_sala(
    sesion: AsyncSession, usuario: Usuario, sala_id: UUID, cambios: dict[str, Any]
) -> dict[str, Any]:
    sala = await _sala_de(sesion, usuario, sala_id)
    if (
        "tipo" in cambios
        and cambios["tipo"] != sala.tipo
        and await repositorio.funciones_de_sala(sesion, sala_id)
    ):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La sala ya tiene funciones.")
    datos = {
        "numero": cambios.get("numero", sala.numero),
        "tipo": cambios.get("tipo", sala.tipo),
        "activa": cambios.get("activa", sala.activa),
        "capacidad": sala.capacidad,
    }
    try:
        async with sesion.begin_nested():
            await repositorio.actualizar_sala(sesion, sala_id, datos)
    except IntegrityError:
        raise _validacion("numero", "Ya existe una sala con ese numero en la sede.") from None
    return vista_sala(await repositorio.sala(sesion, sala_id))


async def reemplazar_asientos(
    sesion: AsyncSession, usuario: Usuario, sala_id: UUID, asientos: list[dict[str, Any]]
) -> dict[str, Any]:
    """Reemplaza la distribucion. Solo si la sala **nunca** tuvo funciones (duda 51)."""
    sala = await _sala_de(sesion, usuario, sala_id)
    if await repositorio.funciones_de_sala(sesion, sala_id):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La sala ya tiene funciones.")
    clase = "prime" if sala.tipo == "prime" else "regular"
    claves = {(a["fila"], a["numero"]) for a in asientos}
    if len(claves) != len(asientos) or len({(a["fila"], a["columna"]) for a in asientos}) != len(
        asientos
    ):
        raise _validacion("asientos", "Hay asientos o columnas repetidos en una fila.")
    planos = []
    for i, a in enumerate(asientos):
        pareja = None
        if a.get("pareja"):
            fila, _, numero = str(a["pareja"]).partition("-")
            if fila != a["fila"] or not numero.isdigit() or (fila, int(numero)) not in claves:
                raise _validacion(
                    f"asientos[{i}].pareja", "La pareja debe existir en la misma fila."
                )
            pareja = int(numero)
        planos.append(
            dominio.AsientoPlano(a["fila"], a["numero"], a["columna"], a["tipo"], clase, pareja)
        )
    await repositorio.borrar_asientos(sesion, sala_id)
    await repositorio.insertar_asientos(sesion, _filas_asientos(sala_id, planos))
    await repositorio.actualizar_sala(
        sesion,
        sala_id,
        {"numero": sala.numero, "tipo": sala.tipo, "activa": sala.activa, "capacidad": len(planos)},
    )
    return {
        **vista_sala(await repositorio.sala(sesion, sala_id)),
        "asientos": [
            {
                "id": str(f.id),
                "etiqueta": f.etiqueta,
                "fila": f.fila,
                "numero": f.numero,
                "columna": f.columna,
                "tipo": f.tipo,
                "clase_precio": f.clase_precio,
                "pareja_asiento_id": None
                if f.pareja_asiento_id is None
                else str(f.pareja_asiento_id),
            }
            for f in await repositorio.asientos(sesion, sala_id)
        ],
    }


# --- funciones (catalogo.administrar, sede) ----------------------------------------------


def _dia_lima(fecha: date) -> tuple[datetime, datetime]:
    inicio = datetime.combine(fecha, time(0), tzinfo=dominio.ZONA)
    return inicio, inicio + timedelta(days=1)


async def listar_funciones(
    sesion: AsyncSession, usuario: Usuario, sede_id: UUID | None, fecha: date, ahora: datetime
) -> list[dict[str, Any]]:
    if sede_id is None:
        sede_id = usuario.sede_id
    # Quien no administra el catalogo puede leer con preventa.administrar (duda 298).
    permiso = (
        PERMISO_CATALOGO
        if usuario.es_cliente or alcance_de(usuario, PERMISO_CATALOGO) is not None
        else PERMISO_PREVENTAS
    )
    exigir_permiso(usuario, permiso, sede_id)
    if sede_id is None:
        raise _validacion("sede_id", "Indica la sede.")
    desde, hasta = _dia_lima(fecha)
    return [
        vista_funcion(f) for f in await repositorio.funciones_de_sede(sesion, sede_id, desde, hasta)
    ]


@dataclass(frozen=True)
class FuncionNueva:
    """Una funcion ya validada, lista para insertar (servicio y semilla)."""

    pelicula_id: UUID
    sala_id: UUID
    sede_id: UUID
    formato: str
    idioma: str
    inicia_en: datetime
    termina_en: datetime
    ocupa_sala_hasta: datetime
    venta_desde: datetime
    estado: str
    capacidad: int
    funcion_id: UUID | None = None
    reprogramada_desde_id: UUID | None = None  # S-20


async def crear_funciones(
    sesion: AsyncSession, funciones: Sequence[FuncionNueva], ahora: datetime
) -> list[UUID]:
    """Inserta en bloque y crea sus ``asiento_funcion`` y ``aforo_funcion`` (E06 §3)."""
    if not funciones:
        return []
    ids = [f.funcion_id or uuid6.uuid7() for f in funciones]
    await repositorio.insertar_funciones(
        sesion,
        [
            {
                "id": i,
                "pelicula_id": f.pelicula_id,
                "sala_id": f.sala_id,
                "sede_id": f.sede_id,
                "formato": f.formato,
                "idioma": f.idioma,
                "inicia_en": f.inicia_en,
                "termina_en": f.termina_en,
                "ocupa_sala_hasta": f.ocupa_sala_hasta,
                "venta_desde": f.venta_desde,
                "estado": f.estado,
                "capacidad": f.capacidad,
                "creado_en": ahora,
                "reprogramada_desde_id": f.reprogramada_desde_id,
            }
            for i, f in zip(ids, funciones, strict=True)
        ],
    )
    asientos = await repositorio.asientos_activos(sesion, list({f.sala_id for f in funciones}))
    creadas = [
        FuncionCreada(i, f.sala_id, f.sede_id, f.capacidad, asientos.get(f.sala_id, []))
        for i, f in zip(ids, funciones, strict=True)
    ]
    for accion in _AL_CREAR:
        await accion(sesion, creadas, ahora)
    return ids


async def preparar_funcion(
    sesion: AsyncSession,
    *,
    pelicula_id: UUID,
    sala: Any,
    inicia_en: datetime,
    formato: str,
    idioma: str,
    venta_desde: datetime | None,
    estado: str = "programada",
) -> FuncionNueva:
    """Calcula los tiempos (RN-01, RN-02) y verifica RN-03 y el cruce (RN-02)."""
    pelicula = await repositorio.pelicula(sesion, pelicula_id)
    if pelicula is None or not pelicula.activa:
        raise _validacion("pelicula_id", "No existe esa pelicula o no esta activa.")
    if formato == "3D" and sala.tipo != "3d":
        raise ErrorDeNegocio("SALA_SIN_3D")
    t = dominio.tiempos(
        inicia_en,
        pelicula.duracion_min,
        await parametros.valor(sesion, "publicidad_min"),
        await parametros.valor(sesion, "limpieza_min"),
    )
    return FuncionNueva(
        pelicula_id=pelicula_id,
        sala_id=sala.id,
        sede_id=sala.sede_id,
        formato=formato,
        idioma=idioma,
        inicia_en=inicia_en,
        termina_en=t.termina_en,
        ocupa_sala_hasta=t.ocupa_sala_hasta,
        venta_desde=venta_desde or dominio.venta_desde_por_defecto(inicia_en),
        estado=estado,
        capacidad=sala.capacidad,
    )


async def insertar_una(sesion: AsyncSession, nueva: FuncionNueva, ahora: datetime) -> UUID:
    """Inserta con la restriccion de exclusion como ultima defensa (CA-RF-OPE-01-4)."""
    otra = await repositorio.cruce(sesion, nueva.sala_id, nueva.inicia_en, nueva.ocupa_sala_hasta)
    if otra is not None:
        raise ErrorDeNegocio("FUNCION_SE_CRUZA", funcion_id=str(otra))
    try:
        async with sesion.begin_nested():
            [funcion_id] = await crear_funciones(sesion, [nueva], ahora)
    except IntegrityError as e:
        if "funcion_valida_formato" in str(e.orig):
            raise ErrorDeNegocio("SALA_SIN_3D") from None
        # Otra peticion creo una funcion que se cruza entre la consulta y el INSERT.
        otra = await repositorio.cruce(
            sesion, nueva.sala_id, nueva.inicia_en, nueva.ocupa_sala_hasta
        )
        raise ErrorDeNegocio("FUNCION_SE_CRUZA", funcion_id=_texto(otra)) from None
    return funcion_id


async def crear_funcion(
    sesion: AsyncSession, usuario: Usuario, datos: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    sala = await repositorio.sala(sesion, datos["sala_id"])
    if sala is None or not sala.activa:
        raise _validacion("sala_id", "No existe esa sala o no esta activa.")
    exigir_sede(usuario, PERMISO_CATALOGO, sala.sede_id)  # la sede sale de la sala (CB-72)
    inicia_en: datetime = datos["inicia_en"]
    _validar_inicio(inicia_en, datos.get("venta_desde"), ahora)
    nueva = await preparar_funcion(
        sesion,
        pelicula_id=datos["pelicula_id"],
        sala=sala,
        inicia_en=inicia_en,
        formato=datos["formato"],
        idioma=datos["idioma"],
        venta_desde=datos.get("venta_desde"),
    )
    por_validar = FuncionPorValidar(
        sala.sede_id, nueva.formato, dominio.clase_de_sala(sala.tipo), inicia_en
    )
    for validar in _AL_VALIDAR:
        await validar(sesion, por_validar, ahora)
    funcion_id = await insertar_una(sesion, nueva, ahora)
    await registrar(
        sesion,
        _actor(usuario),
        "funcion.creada",
        "funcion",
        str(funcion_id),
        {
            "sala_id": str(sala.id),
            "pelicula_id": str(nueva.pelicula_id),
            "inicia_en": en_lima(inicia_en),
        },
        ahora=ahora,
    )
    return vista_funcion(await repositorio.funcion(sesion, funcion_id))


def _validar_inicio(inicia_en: datetime, venta_desde: datetime | None, ahora: datetime) -> None:
    if inicia_en <= ahora:
        raise _validacion("inicia_en", "El inicio no puede estar en el pasado.")
    if not dominio.horario_valido(inicia_en):
        raise _validacion("inicia_en", "Las funciones empiezan entre las 11:00 y las 23:30 (Lima).")
    if venta_desde is not None and venta_desde >= inicia_en:
        raise _validacion("venta_desde", "La venta debe abrir antes del inicio.")


async def modificar_funcion(
    sesion: AsyncSession,
    usuario: Usuario,
    funcion_id: UUID,
    cambios: dict[str, Any],
    ahora: datetime,
) -> dict[str, Any]:
    """Solo ``programada`` (por tanto, sin ventas). La sala no cambia: eso es reprogramar.

    Duda 52.
    """
    actual = await repositorio.funcion(sesion, funcion_id, bloquear=True)
    if actual is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    exigir_sede(usuario, PERMISO_CATALOGO, actual.sede_id)
    if actual.estado != "programada":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se modifica una funcion programada.")
    if "sala_id" in cambios and cambios["sala_id"] != actual.sala_id:
        raise _validacion("sala_id", "Para cambiar de sala, reprograme la funcion.")
    inicia_en = cambios.get("inicia_en", actual.inicia_en)
    venta_desde = cambios.get("venta_desde")
    _validar_inicio(inicia_en, venta_desde, ahora)
    sala = await repositorio.sala(sesion, actual.sala_id)
    nueva = await preparar_funcion(
        sesion,
        pelicula_id=cambios.get("pelicula_id", actual.pelicula_id),
        sala=sala,
        inicia_en=inicia_en,
        formato=cambios.get("formato", actual.formato),
        idioma=cambios.get("idioma", actual.idioma),
        venta_desde=venta_desde or (actual.venta_desde if "inicia_en" not in cambios else None),
    )
    otra = await repositorio.cruce(
        sesion, actual.sala_id, nueva.inicia_en, nueva.ocupa_sala_hasta, salvo=funcion_id
    )
    if otra is not None:
        raise ErrorDeNegocio("FUNCION_SE_CRUZA", funcion_id=str(otra))
    try:
        async with sesion.begin_nested():
            await repositorio.actualizar_funcion(
                sesion,
                funcion_id,
                {
                    "pelicula_id": nueva.pelicula_id,
                    "formato": nueva.formato,
                    "idioma": nueva.idioma,
                    "inicia_en": nueva.inicia_en,
                    "termina_en": nueva.termina_en,
                    "ocupa_sala_hasta": nueva.ocupa_sala_hasta,
                    "venta_desde": nueva.venta_desde,
                },
            )
    except IntegrityError as e:
        if "funcion_valida_formato" in str(e.orig):
            raise ErrorDeNegocio("SALA_SIN_3D") from None
        otra = await repositorio.cruce(
            sesion, actual.sala_id, nueva.inicia_en, nueva.ocupa_sala_hasta, salvo=funcion_id
        )
        raise ErrorDeNegocio("FUNCION_SE_CRUZA", funcion_id=_texto(otra)) from None
    return vista_funcion(await repositorio.funcion(sesion, funcion_id))


async def actualizar_estados(sesion: AsyncSession, ahora: datetime) -> dict[str, int]:
    return await repositorio.avanzar_estados(sesion, ahora)


# --- cancelar y reprogramar (E09 §8, RF-OPE-02, S-20) -------------------------------------

PERMISO_CANCELAR = "funcion.cancelar"

# ``compras_afectadas`` de la respuesta (E07 §12) cuenta compras, que estan en ``compras`` (N6), por
# encima de ``catalogo``: ``principal`` registra quien las cuenta (E03 §7.3).
ContadorAfectadas = Callable[[AsyncSession, UUID], Awaitable[int]]
_CONTADORES: list[ContadorAfectadas] = []


def registrar_contador_afectadas(contador: ContadorAfectadas) -> None:
    _CONTADORES[:] = [contador]


async def _funcion_para_cancelar(
    sesion: AsyncSession, usuario: Usuario, funcion_id: UUID, ahora: datetime
) -> Any:
    actual = await repositorio.funcion(sesion, funcion_id, bloquear=True)
    if actual is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    exigir_sede(usuario, PERMISO_CANCELAR, actual.sede_id)  # la sede sale de la base (E10 §3)
    # E07 §12: no se cancela una funcion en_curso, finalizada o ya cancelada. Una que ya empezo
    # pero que el trabajo de estados aun no paso a en_curso tampoco: es la misma situacion.
    if actual.estado not in repositorio.CANCELABLES or ahora >= actual.inicia_en:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Esta funcion ya no se puede cancelar.")
    return actual


async def _cancelar(
    sesion: AsyncSession,
    usuario: Usuario,
    actual: Any,
    motivo: str,
    ahora: datetime,
    sugerida_id: UUID | None,
) -> None:
    if not await repositorio.cancelar(sesion, actual.id, motivo, ahora):
        raise RuntimeError("la funcion cambio de estado con el bloqueo tomado")
    await registrar(
        sesion,
        _actor(usuario),
        "funcion.cancelada",
        "funcion",
        str(actual.id),
        {"motivo": motivo, "funcion_sugerida_id": _texto(sugerida_id)},
        ahora=ahora,
    )


async def _publicar_cancelada(
    sesion: AsyncSession, funcion_id: UUID, motivo: str, sugerida_id: UUID | None, ahora: datetime
) -> None:
    # Los avisos, las opciones y los reembolsos los hacen los suscriptores, en segundo plano y una
    # transaccion por compra (E09 §8; fila de riesgo de T-041 en G01).
    await outbox.publicar(
        sesion,
        "funcion.cancelada",
        funcion_id,
        {
            "funcion_id": str(funcion_id),
            "motivo": motivo,
            "funcion_sugerida_id": _texto(sugerida_id),
        },
        ahora=ahora,
    )


async def _afectadas(sesion: AsyncSession, funcion_id: UUID) -> int:
    return sum([await contar(sesion, funcion_id) for contar in _CONTADORES])


async def cancelar_funcion(
    sesion: AsyncSession, usuario: Usuario, funcion_id: UUID, motivo: str, ahora: datetime
) -> dict[str, Any]:
    """``POST /admin/funciones/{id}/cancelacion`` → ``202`` (E07 §12): la funcion queda cancelada
    en esta transaccion; lo demas, en segundo plano."""
    actual = await _funcion_para_cancelar(sesion, usuario, funcion_id, ahora)
    await _cancelar(sesion, usuario, actual, motivo, ahora, None)
    await _publicar_cancelada(sesion, actual.id, motivo, None, ahora)
    return {
        "funcion_id": str(actual.id),
        "estado": "cancelada",
        "compras_afectadas": await _afectadas(sesion, actual.id),
    }


async def reprogramar_funcion(
    sesion: AsyncSession, usuario: Usuario, funcion_id: UUID, datos: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    """``POST /admin/funciones/{id}/reprogramacion`` (S-20): crea la funcion nueva (RN-01 a 03,
    ``reprogramada_desde_id``) y cancela la original con ``funcion_sugerida_id`` = la nueva, en una
    sola transaccion. La original se cancela **antes** de insertar la nueva: asi la nueva puede
    ocupar la misma sala a una hora que se cruzaba con la original (``funcion_sin_cruce`` no mira
    las canceladas)."""
    actual = await _funcion_para_cancelar(sesion, usuario, funcion_id, ahora)
    sala_id = datos.get("sala_id") or actual.sala_id
    sala = await repositorio.sala(sesion, sala_id)
    if sala is None or not sala.activa:
        raise _validacion("sala_id", "No existe esa sala o no esta activa.")
    exigir_sede(usuario, PERMISO_CANCELAR, sala.sede_id)  # la nueva, en la sede del operador
    inicia_en: datetime = datos["inicia_en"]
    _validar_inicio(inicia_en, None, ahora)
    motivo: str = datos["motivo"]
    await _cancelar(sesion, usuario, actual, motivo, ahora, None)
    # La venta de la nueva abre cuando abria la original (sus compradores deben poder cambiarse a
    # ella, E09 §8); si eso ya paso, nace en_venta, como la dejaria actualizar_estados_funcion.
    venta_desde = min(actual.venta_desde, dominio.venta_desde_por_defecto(inicia_en))
    nueva = await preparar_funcion(
        sesion,
        pelicula_id=actual.pelicula_id,
        sala=sala,
        inicia_en=inicia_en,
        formato=actual.formato,
        idioma=actual.idioma,
        venta_desde=venta_desde,
        estado="en_venta" if venta_desde <= ahora else "programada",
    )
    nueva = replace(nueva, reprogramada_desde_id=actual.id)
    por_validar = FuncionPorValidar(
        sala.sede_id, nueva.formato, dominio.clase_de_sala(sala.tipo), inicia_en
    )
    for validar in _AL_VALIDAR:
        await validar(sesion, por_validar, ahora)
    nueva_id = await insertar_una(sesion, nueva, ahora)
    await registrar(
        sesion,
        _actor(usuario),
        "funcion.creada",
        "funcion",
        str(nueva_id),
        {
            "sala_id": str(sala.id),
            "pelicula_id": str(nueva.pelicula_id),
            "inicia_en": en_lima(inicia_en),
            "reprogramada_desde_id": str(actual.id),
        },
        ahora=ahora,
    )
    await _publicar_cancelada(sesion, actual.id, motivo, nueva_id, ahora)
    return vista_funcion(await repositorio.funcion(sesion, nueva_id))


# --- semilla -----------------------------------------------------------------------------


@dataclass(frozen=True)
class SedeSemilla:
    codigo: str
    nombre: str
    ciudad: str
    zona_precio: str
    direccion: str
    salas: tuple[tuple[int, str], ...]  # (numero, tipo)


# Espacio de nombres fijo para los ids de las sedes de la semilla (duda 301).
_ESPACIO_SEDES = UUID("6f1c2b0e-4d0a-5c3e-9b7a-6b75756e7475")


def id_de_sede_semilla(codigo: str) -> UUID:
    """El id de una sede de la semilla sale de su codigo: un reinicio de prueba no lo cambia, y la
    micro-cache del proxy (`GET /sedes`, 300 s) no entrega ids que ya no existen (duda 301)."""
    return uuid.uuid5(_ESPACIO_SEDES, codigo)


async def sembrar_sedes(sesion: AsyncSession, sedes: Sequence[SedeSemilla]) -> dict[str, UUID]:
    """Sedes con sus salas y la distribucion estandar de asientos (V03 §3.1, §3.2)."""
    ids: dict[str, UUID] = {}
    salas: list[dict[str, Any]] = []
    asientos: list[dict[str, Any]] = []
    for s in sedes:
        ids[s.codigo] = id_de_sede_semilla(s.codigo)
        await repositorio.insertar_sede(
            sesion,
            {
                "id": ids[s.codigo],
                "codigo": s.codigo,
                "nombre": s.nombre,
                "ciudad": s.ciudad,
                "zona_precio": s.zona_precio,
                "direccion": s.direccion,
                "activa": True,
            },
        )
        for numero, tipo in s.salas:
            planos = dominio.distribucion(tipo)
            sala_id = uuid6.uuid7()
            salas.append(
                {
                    "id": sala_id,
                    "sede_id": ids[s.codigo],
                    "numero": numero,
                    "tipo": tipo,
                    "capacidad": len(planos),
                }
            )
            asientos.extend(_filas_asientos(sala_id, planos))
    await repositorio.insertar_salas(sesion, salas)
    await repositorio.insertar_asientos(sesion, asientos)
    return ids


async def crear_peliculas(sesion: AsyncSession, peliculas: Sequence[dict[str, Any]]) -> list[UUID]:
    ids: list[UUID] = []
    for datos in peliculas:
        pelicula_id = uuid6.uuid7()
        await repositorio.guardar_pelicula(sesion, _fila_pelicula(pelicula_id, datos), nueva=True)
        ids.append(pelicula_id)
    return ids


async def salas_por_codigo(sesion: AsyncSession) -> dict[str, Any]:
    """``"LOL-1"`` → fila de la sala (con su ``tipo``, ``capacidad`` y ``sede_id``)."""
    filas = {f.id: f for f in await repositorio.salas(sesion, None)}
    return {c: filas[i] for c, i in (await repositorio.salas_por_codigo(sesion)).items()}


async def ids_semilla(sesion: AsyncSession) -> dict[str, Any]:
    return {
        "sedes": {f.codigo: str(f.id) for f in await repositorio.sedes(sesion)},
        "salas": {c: str(i) for c, i in (await repositorio.salas_por_codigo(sesion)).items()},
        "peliculas": {
            t: str(i) for t, i in (await repositorio.peliculas_por_titulo(sesion)).items()
        },
    }


async def funciones_creadas_en(sesion: AsyncSession, creado_en: datetime) -> list[Any]:
    return await repositorio.funciones_por_creacion(sesion, creado_en)


async def primera_creacion(sesion: AsyncSession) -> datetime | None:
    return await repositorio.primera_creacion(sesion)


async def asientos_de_sala(sesion: AsyncSession, sala_id: UUID) -> list[dict[str, Any]]:
    return [
        {
            "id": str(f.id),
            "etiqueta": f.etiqueta,
            "tipo": f.tipo,
            "fila": f.fila,
            "columna": f.columna,
        }
        for f in await repositorio.asientos(sesion, sala_id)
    ]


# --- para precios ------------------------------------------------------------------------


async def tipos_sala_por_sede(sesion: AsyncSession) -> dict[UUID, set[str]]:
    """Tipos de sala activos de cada sede (combinaciones de precio requeridas, E09 §2.5.2)."""
    return await repositorio.tipos_sala_por_sede(sesion)


async def sedes_existentes(sesion: AsyncSession, ids: Sequence[UUID]) -> set[UUID]:
    return await repositorio.sedes_existentes(sesion, list(ids))


async def sedes_con_zona(sesion: AsyncSession) -> dict[UUID, str]:
    return {f.id: f.zona_precio for f in await repositorio.sedes(sesion)}


async def funciones_entre(sesion: AsyncSession, desde: datetime, hasta: datetime) -> list[Any]:
    """Funciones no canceladas que inician en [desde, hasta) (simulacion de precios, RF-GER-05).

    Cada fila: ``id, sede_id, formato, inicia_en, capacidad, sala_tipo``.
    """
    return await repositorio.funciones_entre(sesion, desde, hasta)


async def funciones_para_pronostico(
    sesion: AsyncSession, desde: datetime, hasta: datetime
) -> list[Any]:
    """Funciones ``programada`` o en venta que inician en [desde, hasta) (E09 §15.3 paso 2).

    Cada fila: ``id, sede_id, formato, inicia_en, capacidad, sala_tipo, generos, estreno_en,
    popularidad_estimada``.
    """
    return await repositorio.funciones_para_pronostico(sesion, desde, hasta)


async def funciones_para_panel(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None, sede_id: UUID | None
) -> list[Any]:
    """Para el panel (RF-GER-12): las no canceladas que inician en ``[desde, hasta)`` (un extremo
    ``None`` no limita), de la sede si se da. Cada fila: ``id, sede_id, sede_codigo,
    pelicula_titulo, inicia_en, capacidad``."""
    return await repositorio.funciones_para_panel(sesion, desde, hasta, sede_id)


async def ids_de_funciones_de_sede(sesion: AsyncSession, sede_id: UUID) -> list[UUID]:
    """Todas las funciones de la sede, canceladas incluidas (sus ventas siguen siendo de ella)."""
    return await repositorio.ids_de_funciones_de_sede(sesion, sede_id)


# --- para inventario y la cartelera --------------------------------------------------------


async def funciones_para_entradas(sesion: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, Any]:
    """Por ``id``: ``sede_id, sede_codigo, sala_numero, clasificacion, pelicula_titulo, inicia_en,
    termina_en, ocupa_sala_hasta, capacidad, estado``. Lo que el token del QR (E09 §9.1), la vista
    de una entrada y el ingreso (E09 §10) necesitan."""
    return {f.id: f for f in await repositorio.funciones_para_entradas(sesion, list(ids))}


async def funciones_de_sede_por_inicio(
    sesion: AsyncSession, sede_id: UUID, desde: datetime, hasta: datetime
) -> list[Any]:
    """Para el ingreso: las no canceladas de la sede que inician en ``[desde, hasta)``, con las
    columnas de ``funciones_para_entradas``."""
    return await repositorio.funciones_de_sede_por_inicio(sesion, sede_id, desde, hasta)


async def obtener_funcion(sesion: AsyncSession, funcion_id: UUID) -> Any:
    """La fila de la funcion (``id, sala_id, sede_id, formato, inicia_en, estado, preventa_id,
    capacidad``…) o ``None``."""
    return await repositorio.funcion(sesion, funcion_id)


async def plano_de_sala(
    sesion: AsyncSession, sala_id: UUID, solo: Sequence[UUID] | None = None
) -> list[Any]:
    """Asientos activos: ``id, fila, numero, etiqueta, tipo, clase_precio, columna,
    pareja_asiento_id``. Con ``solo``, unicamente esos (los que no sean de la sala o no esten
    activos no vuelven)."""
    return await repositorio.asientos(sesion, sala_id, ids=solo)


# --- para las preventas (T-037; E09 §6.3, E05 §2.4) ------------------------------------------


async def funciones_basicas(sesion: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, Any]:
    """Por ``id``: ``pelicula_id, estado, preventa_id, inicia_en``."""
    return {f.id: f for f in await repositorio.funciones_basicas(sesion, ids)}


async def asignar_preventa(
    sesion: AsyncSession, funcion_ids: Sequence[UUID], preventa_id: UUID
) -> set[UUID]:
    """Pone ``preventa_id`` a las funciones ``programada`` sin otra preventa. Devuelve las que
    cambiaron (o ya eran de esa preventa): quien llama compara con lo que pidio."""
    return set(await repositorio.asignar_preventa(sesion, funcion_ids, preventa_id))


async def soltar_preventa(
    sesion: AsyncSession, preventa_id: UUID, conservar: Sequence[UUID]
) -> set[UUID]:
    """Quita la preventa a sus funciones ``programada`` que no estan en ``conservar``."""
    return set(await repositorio.soltar_preventa(sesion, preventa_id, conservar))


async def abrir_funciones_de_preventa(sesion: AsyncSession, preventa_id: UUID) -> int:
    """E05 §2.4 ``programada → en_preventa`` (``UPDATE … WHERE estado = 'programada'``)."""
    return await repositorio.abrir_funciones_de_preventa(sesion, preventa_id)


async def funciones_de_preventas(
    sesion: AsyncSession, preventa_ids: Sequence[UUID]
) -> dict[UUID, list[Any]]:
    """Por preventa: sus funciones (``id, estado, inicia_en``), en orden de inicio."""
    resultado: dict[UUID, list[Any]] = {p: [] for p in preventa_ids}
    for f in await repositorio.funciones_de_preventas(sesion, preventa_ids):
        resultado[f.preventa_id].append(f)
    return resultado


async def funciones_con_preventa_de_pelicula(sesion: AsyncSession, pelicula_id: UUID) -> list[UUID]:
    """E09 §3 regla 2: "funciones de la misma pelicula con preventa"."""
    return await repositorio.funciones_con_preventa_de_pelicula(sesion, pelicula_id)
