"""Catalogo semilla (V03 §3.1–3.3, §3.6–3.8). Determinista: lo que varia es solo el momento del
reinicio (``ahora``), del que salen el dia D y las funciones con alias.

``funciones_alias(ahora)`` es pura: la usan la siembra y ``GET /api/prueba/semilla``, que recalcula
los alias con el ``creado_en`` de las funciones sembradas (asi no hace falta guardarlos aparte).

Preventas (``fn_preventa``, ``fn_preventa_futura`` y ``titicaca`` en la semana siguiente) llegan
con T-037: hasta entonces son funciones ``programada`` sin preventa que no se venden por la web
(duda 49).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas import fachada as cuentas
from kuntur.parametros import fachada as parametros
from kuntur.precios import fachada as precios
from semilla import cuentas as semilla_cuentas

ZONA = catalogo.dominio.ZONA

# --- sedes y salas (V03 §3.1) ------------------------------------------------------------


def _salas(regulares: int, con_3d: int | None, prime: int | None) -> tuple[tuple[int, str], ...]:
    salas = [(n, "regular") for n in range(1, regulares + 1)]
    if con_3d is not None:
        salas.append((con_3d, "3d"))
    if prime is not None:
        salas.append((prime, "prime"))
    return tuple(salas)


SEDES = [
    catalogo.SedeSemilla("LOL", "Los Olivos", "Lima", "lima", "Av. Carlos Izaguirre 101, Los Olivos", _salas(7, 8, 9)),
    catalogo.SedeSemilla("SMG", "San Miguel", "Lima", "lima", "Av. La Marina 2000, San Miguel", _salas(6, 7, 8)),
    catalogo.SedeSemilla("SUR", "Surco", "Lima", "lima", "Av. Primavera 1400, Santiago de Surco", _salas(7, 8, None)),
    catalogo.SedeSemilla("AQP", "Arequipa", "Arequipa", "provincia", "Av. Ejercito 790, Yanahuara", _salas(5, 6, None)),
    catalogo.SedeSemilla("TRU", "Trujillo", "Trujillo", "provincia", "Av. America Oeste 750, Trujillo", _salas(5, 6, None)),
    catalogo.SedeSemilla("CUS", "Cusco", "Cusco", "provincia", "Av. de la Cultura 1200, Cusco", _salas(4, 5, None)),
]  # fmt: skip


# --- peliculas (V03 §3.3) ----------------------------------------------------------------


@dataclass(frozen=True)
class PeliculaSemilla:
    alias: str
    titulo: str
    clasificacion: str
    duracion_min: int
    popularidad: str
    generos: tuple[str, ...]
    sinopsis: str


PELICULAS = [
    PeliculaSemilla("andes", "Los Andes en llamas", "M14", 124, "0.70", ("accion", "drama"),
                    "Un guia de montana debe cruzar la cordillera en medio de un incendio forestal."),
    PeliculaSemilla("kuntur", "El vuelo del Kuntur", "APT", 98, "0.55", ("animacion", "aventura"),
                    "Un condor joven aprende a volar sobre el valle del Colca."),
    PeliculaSemilla("noche", "Noche en Barranco", "M18", 110, "0.45", ("suspenso",),
                    "Una noche de musica criolla termina en un misterio sin resolver."),
    PeliculaSemilla("quipu", "El último quipu", "APT", 132, "0.60", ("aventura", "historia"),
                    "Dos hermanos buscan el quipu perdido que guarda la memoria de su pueblo."),
    PeliculaSemilla("selva", "Selva adentro", "M14", 105, "0.40", ("drama",),
                    "Una bióloga remonta el rio Ucayali para salvar una reserva."),
    PeliculaSemilla("robotito", "Robotito y la luna", "APT", 88, "0.65", ("animacion", "familia"),
                    "Un pequeno robot de Huancayo quiere llegar a la luna."),
    PeliculaSemilla("casona", "La casona", "M18", 95, "0.35", ("terror",),
                    "Una familia hereda una casona en el centro de Lima que no esta vacia."),
    PeliculaSemilla("titicaca", "Guardianes del Titicaca", "M14", 140, "0.95", ("accion", "fantasia"),
                    "Los guardianes del lago enfrentan a quienes quieren secarlo."),
]  # fmt: skip
POR_ALIAS = {p.alias: p for p in PELICULAS}
# La cartelera general reparte estas; titicaca solo va con preventa (V03 §3.6).
ROTACION = [p.alias for p in PELICULAS if p.alias != "titicaca"]
HORAS = (time(11), time(14), time(17), time(20), time(23))
ESTRENO = date(2026, 10, 1)

# --- funciones con alias (V03 §3.6) ------------------------------------------------------


@dataclass(frozen=True)
class FuncionAlias:
    alias: str
    sede: str
    sala: int
    pelicula: str
    inicia_en: datetime
    estado: str


def _a_las(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime.combine(dia, time(hora, minuto), tzinfo=ZONA)


def _siguiente(hoy: date, dia_semana: int, minimo: int = 1) -> date:
    """El primer dia con ese ``weekday`` a ``minimo`` dias o mas de hoy."""
    d = hoy + timedelta(days=minimo)
    while d.weekday() != dia_semana:
        d += timedelta(days=1)
    return d


def dia_d(ahora: datetime) -> date:
    """El primer jueves o viernes a 2 dias o mas del reinicio (V03 §3.6)."""
    d = ahora.astimezone(ZONA).date() + timedelta(days=2)
    while d.weekday() not in (3, 4):
        d += timedelta(days=1)
    return d


def _al_minuto(momento: datetime) -> datetime:
    return momento.replace(second=0, microsecond=0)


def funciones_alias(ahora: datetime) -> list[FuncionAlias]:
    hoy = ahora.astimezone(ZONA).date()
    d = dia_d(ahora)
    nueve = _al_minuto(ahora + timedelta(days=9))
    return [
        FuncionAlias("fn_normal", "LOL", 1, "andes", _a_las(d, 17), "en_venta"),
        FuncionAlias("fn_segunda", "LOL", 2, "andes", _a_las(d, 17), "en_venta"),
        FuncionAlias("fn_3d", "LOL", 8, "robotito", _a_las(d, 17), "en_venta"),
        FuncionAlias("fn_prime", "LOL", 9, "selva", _a_las(d, 17), "en_venta"),
        FuncionAlias("fn_lunes", "LOL", 3, "kuntur", _a_las(_siguiente(hoy, 0), 17), "en_venta"),
        FuncionAlias(
            "fn_sabado_noche", "LOL", 3, "quipu", _a_las(_siguiente(hoy, 5), 20), "en_venta"
        ),
        FuncionAlias("fn_cusco", "CUS", 1, "andes", _a_las(d, 17), "en_venta"),
        FuncionAlias(
            "fn_pronto", "LOL", 4, "selva", _al_minuto(ahora + timedelta(minutes=90)), "en_venta"
        ),
        FuncionAlias(
            "fn_ingreso", "LOL", 5, "kuntur", _al_minuto(ahora + timedelta(minutes=10)), "en_venta"
        ),
        FuncionAlias(
            "fn_m18", "LOL", 6, "noche", _al_minuto(ahora + timedelta(minutes=10)), "en_venta"
        ),
        FuncionAlias(
            "fn_empezada", "LOL", 7, "casona", _al_minuto(ahora - timedelta(minutes=10)), "en_curso"
        ),
        FuncionAlias(
            "fn_tardia", "CUS", 2, "kuntur", _al_minuto(ahora - timedelta(minutes=30)), "en_curso"
        ),
        FuncionAlias("fn_programada", "LOL", 1, "quipu", nueve, "programada"),
        FuncionAlias("fn_preventa_futura", "LOL", 2, "titicaca", nueve, "programada"),
        FuncionAlias("fn_preventa", "LOL", 3, "titicaca", nueve, "programada"),
    ]


# --- armado de funciones -----------------------------------------------------------------


@dataclass
class _Contexto:
    ahora: datetime
    publicidad: int
    limpieza: int
    salas: dict[str, Any]
    peliculas: dict[str, UUID]


def _nueva(
    c: _Contexto,
    sede: str,
    sala_numero: int,
    pelicula: str,
    inicia_en: datetime,
    estado: str,
    idioma: str = "doblada",
) -> catalogo.FuncionNueva:
    sala = c.salas[f"{sede}-{sala_numero}"]
    t = catalogo.dominio.tiempos(
        inicia_en, POR_ALIAS[pelicula].duracion_min, c.publicidad, c.limpieza
    )
    if estado == "programada" and pelicula == "titicaca":
        venta_desde = inicia_en  # sin preventa no se vende por la web (duda 49)
    elif estado == "programada":
        venta_desde = catalogo.dominio.venta_desde_por_defecto(inicia_en)
    else:
        venta_desde = min(catalogo.dominio.venta_desde_por_defecto(inicia_en), c.ahora)
    return catalogo.FuncionNueva(
        pelicula_id=c.peliculas[pelicula],
        sala_id=sala.id,
        sede_id=sala.sede_id,
        formato="3D" if sala.tipo == "3d" else "2D",
        idioma=idioma,
        inicia_en=inicia_en,
        termina_en=t.termina_en,
        ocupa_sala_hasta=t.ocupa_sala_hasta,
        venta_desde=venta_desde,
        estado=estado,
        capacidad=sala.capacidad,
    )


def _se_cruza(a: catalogo.FuncionNueva, ocupadas: Sequence[catalogo.FuncionNueva]) -> bool:
    return any(
        b.sala_id == a.sala_id
        and a.inicia_en < b.ocupa_sala_hasta
        and b.inicia_en < a.ocupa_sala_hasta
        for b in ocupadas
    )


def _cartelera(
    c: _Contexto, sedes: Sequence[catalogo.SedeSemilla], hasta: date, ocupadas: list[Any]
) -> list[catalogo.FuncionNueva]:
    """5 funciones por sala y dia, desde hoy hasta ``hasta`` (V03 §3.6), sin pisar los alias."""
    hoy = c.ahora.astimezone(ZONA).date()
    nuevas: list[catalogo.FuncionNueva] = []
    dia = hoy
    while dia <= hasta:
        orden = (dia - ESTRENO).days
        for sede in sedes:
            for numero, _ in sede.salas:
                for i, hora in enumerate(HORAS):
                    inicia = datetime.combine(dia, hora, tzinfo=ZONA)
                    if inicia <= c.ahora:
                        continue
                    pelicula = ROTACION[(orden + numero * 3 + i) % len(ROTACION)]
                    idioma = "subtitulada" if (numero + i) % 3 == 0 else "doblada"
                    # La cartelera semilla ya esta publicada, tambien la de la semana siguiente
                    # (V03 §3.6: "desde hoy hasta el final de la semana de cine siguiente").
                    f = _nueva(c, sede.codigo, numero, pelicula, inicia, "en_venta", idioma)
                    if not _se_cruza(f, ocupadas):
                        nuevas.append(f)
        dia += timedelta(days=1)
    return nuevas


async def _contexto(sesion: AsyncSession, ahora: datetime, *, con_peliculas: bool) -> _Contexto:
    peliculas: dict[str, UUID] = {}
    if con_peliculas:
        ids = await catalogo.crear_peliculas(
            sesion,
            [
                {
                    "titulo": p.titulo,
                    "sinopsis": p.sinopsis,
                    "duracion_min": p.duracion_min,
                    "clasificacion": p.clasificacion,
                    "generos": list(p.generos),
                    "poster_url": f"/posters/{p.alias}.webp",
                    "estreno_en": ESTRENO,
                    "popularidad_estimada": Decimal(p.popularidad),
                }
                for p in PELICULAS
            ],
        )
        peliculas = {p.alias: i for p, i in zip(PELICULAS, ids, strict=True)}
    return _Contexto(
        ahora=ahora,
        publicidad=await parametros.valor(sesion, "publicidad_min"),
        limpieza=await parametros.valor(sesion, "limpieza_min"),
        salas=await catalogo.salas_por_codigo(sesion),
        peliculas=peliculas,
    )


async def _sedes_y_personal(
    sesion: AsyncSession,
    ahora: datetime,
    entorno: cuentas.Entorno,
    sedes: Sequence[catalogo.SedeSemilla],
) -> None:
    ids = await catalogo.sembrar_sedes(sesion, sedes)
    await semilla_cuentas.sembrar_personal(sesion, ahora, entorno, sedes=ids)


# --- escenarios --------------------------------------------------------------------------


async def sembrar_vacio(sesion: AsyncSession, ahora: datetime, entorno: cuentas.Entorno) -> None:
    """V03 §3.8: sedes, salas, asientos y personal; sin peliculas ni funciones."""
    await _sedes_y_personal(sesion, ahora, entorno, SEDES)


async def sembrar_base(sesion: AsyncSession, ahora: datetime, entorno: cuentas.Entorno) -> None:
    await _sedes_y_personal(sesion, ahora, entorno, SEDES)
    c = await _contexto(sesion, ahora, con_peliculas=True)
    alias = [
        _nueva(c, a.sede, a.sala, a.pelicula, a.inicia_en, a.estado) for a in funciones_alias(ahora)
    ]
    fin_semana_siguiente = catalogo.dominio.inicio_semana_de_cine(
        ahora.astimezone(ZONA).date()
    ) + timedelta(days=13)
    generales = _cartelera(c, SEDES, fin_semana_siguiente, list(alias))
    await catalogo.crear_funciones(sesion, [*alias, *generales], ahora)


CARGA_SEDES = [s for s in SEDES if s.codigo in ("LOL", "SMG")]
CARGA_FUNCIONES = 160
CARGA_CLIENTES = 25_000


async def sembrar_carga(sesion: AsyncSession, ahora: datetime, entorno: cuentas.Entorno) -> None:
    """V03 §3.7: LOL y SMG, 160 funciones ``en_venta`` en salas regulares en 7 dias y 25 000
    clientes. La preventa de ``titicaca`` llega con T-037."""
    await _sedes_y_personal(sesion, ahora, entorno, CARGA_SEDES)
    c = await _contexto(sesion, ahora, con_peliculas=True)
    hoy = ahora.astimezone(ZONA).date()
    funciones: list[catalogo.FuncionNueva] = []
    for desplazamiento in range(1, 8):
        dia = hoy + timedelta(days=desplazamiento)
        for hora in (HORAS[3], HORAS[1], HORAS[2], HORAS[4], HORAS[0]):
            for sede in CARGA_SEDES:
                for numero, tipo in sede.salas:
                    if tipo != "regular" or len(funciones) >= CARGA_FUNCIONES:
                        continue
                    pelicula = ROTACION[(numero + desplazamiento) % len(ROTACION)]
                    inicia = datetime.combine(dia, hora, tzinfo=ZONA)
                    f = _nueva(c, sede.codigo, numero, pelicula, inicia, "en_venta")
                    if not _se_cruza(f, funciones):
                        funciones.append(f)
    await catalogo.crear_funciones(sesion, funciones, ahora)
    correos = [f"carga{i:05d}@prueba.kuntur" for i in range(1, CARGA_CLIENTES + 1)]
    await cuentas.asegurar_clientes(sesion, correos, ahora)


# --- GET /api/prueba/semilla -------------------------------------------------------------


async def alias_de_funciones(sesion: AsyncSession) -> dict[str, str]:
    """Los alias de V03 §3.6, recalculados con el momento del reinicio (``creado_en``)."""
    creado = await catalogo.primera_creacion(sesion)
    if creado is None:
        return {}
    por_lugar = {
        (f.sede_codigo, f.sala_numero, f.inicia_en.astimezone(UTC)): str(f.id)
        for f in await catalogo.funciones_creadas_en(sesion, creado)
    }
    resultado = {}
    for a in funciones_alias(creado):
        funcion_id = por_lugar.get((a.sede, a.sala, a.inicia_en.astimezone(UTC)))
        if funcion_id is not None:
            resultado[a.alias] = funcion_id
    return resultado


async def ids(sesion: AsyncSession) -> dict[str, Any]:
    base = await catalogo.ids_semilla(sesion)
    titulos = base["peliculas"]
    v1 = await precios.id_version(sesion, 1)
    correos = [*semilla_cuentas.CLIENTES, *(p[0] for p in semilla_cuentas.PERSONAL)]
    return {
        "sedes": base["sedes"],
        "salas": base["salas"],
        "peliculas": {p.alias: titulos[p.titulo] for p in PELICULAS if p.titulo in titulos},
        "funciones": await alias_de_funciones(sesion),
        "cuentas": {c: str(i) for c, i in (await cuentas.ids_de_cuentas(sesion, correos)).items()},
        "version_precios_id": None if v1 is None else str(v1),
    }
