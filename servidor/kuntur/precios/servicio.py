"""Casos de uso de ``precios`` (T-017): tipos de entrada, versiones, simulacion, publicacion y el
calculo para quien muestra o congela precios (E09 §2.5–2.7; E07 §13; RF-GER-01 a 08, 15).

El calculo en si es ``dominio.calcular_precios``; aqui se cargan la version vigente y los tipos y
se arman los datos de entrada.
"""

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.aprobaciones import fachada as aprobaciones
from kuntur.auditoria.fachada import Actor, registrar
from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas.fachada import Usuario
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.dinero import a_texto, desde_texto, redondear_centimo
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima
from kuntur.precios import dominio, repositorio
from kuntur.precios.esquemas import VersionEntrada
from kuntur.pronostico import fachada as pronostico

TIPO_SOLICITUD = "cambio_precio"
CODIGOS_FIJOS = ("adulto", "discapacidad")  # E02 §6: el sistema los usa por nombre
DOS = Decimal("0.01")
_OCUPACIONES = (
    "ocupacion_actual_min",
    "ocupacion_actual_max",
    "ocupacion_esperada_min",
    "ocupacion_esperada_max",
)


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


def _pct(valor: Decimal) -> str:
    return str(Decimal(valor).quantize(DOS, rounding=ROUND_HALF_UP))


def _validacion(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


# --- ocupacion (inventario esta por encima de precios: lo registra principal, E03 §7.3) --------

FuenteOcupacion = Callable[[AsyncSession, Sequence[UUID]], Awaitable[Mapping[UUID, Decimal]]]
_FUENTE_OCUPACION: list[FuenteOcupacion] = []


def registrar_fuente_ocupacion(fuente: FuenteOcupacion) -> None:
    _FUENTE_OCUPACION[:] = [fuente]


async def _ocupaciones(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> Mapping[UUID, Decimal]:
    if not _FUENTE_OCUPACION or not funcion_ids:
        return {}
    return await _FUENTE_OCUPACION[0](sesion, funcion_ids)


# --- tipos de entrada (RF-GER-15) --------------------------------------------------------------


def vista_tipo(f: Any) -> dict[str, Any]:
    return {
        "codigo": f.codigo,
        "abreviatura": f.abreviatura,
        "nombre": f.nombre,
        "descuento_pct": _pct(f.descuento_pct),
        "requiere_documento": f.requiere_documento,
        "documento_texto": f.documento_texto,
        "revendible": f.revendible,
        "activo": f.activo,
    }


def _tipo_dominio(f: Any) -> dominio.TipoEntrada:
    return dominio.TipoEntrada(f.codigo, Decimal(f.descuento_pct), f.activo)


async def tipos_entrada(sesion: AsyncSession) -> tuple[dominio.TipoEntrada, ...]:
    """Todos los tipos (E03 §5); el calculo usa solo los activos."""
    filas = sorted(await repositorio.tipos(sesion), key=lambda f: (f.codigo != "adulto", f.codigo))
    return tuple(_tipo_dominio(f) for f in filas)


async def datos_tipos(sesion: AsyncSession) -> dict[str, Any]:
    """Por codigo: ``abreviatura, nombre, requiere_documento, documento_texto, revendible,
    activo``… (para emitir y mostrar entradas)."""
    return {f.codigo: f for f in await repositorio.tipos(sesion)}


async def listar_tipos(sesion: AsyncSession) -> dict[str, Any]:
    return {"items": [vista_tipo(f) for f in await repositorio.tipos(sesion)]}


async def _exigir_tipos_validos(
    sesion: AsyncSession, tipos: Sequence[dominio.TipoEntrada], ahora: datetime
) -> None:
    """Un tipo nuevo o con mas descuento no puede dejar en 0 un precio de una version aprobada que
    rige ahora o despues, ni de una pendiente (E09 §2.5.4, CB-05)."""
    ids = await repositorio.aprobadas_desde(sesion, ahora)
    ids += [v.id for v in await repositorio.versiones(sesion) if v.estado == "pendiente_aprobacion"]
    for version in (await _cargar(sesion, ids)).values():
        errores = dominio.errores_de_version(version, (), tipos)
        if errores:
            raise ErrorDeNegocio(
                "PRECIO_INVALIDO",
                "Con este descuento, un precio de una version publicada quedaria en 0.",
                errores=errores,
            )


async def crear_tipo(
    sesion: AsyncSession, usuario: Usuario, datos: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    if datos["abreviatura"] == "CO":
        raise _validacion("abreviatura", "La abreviatura CO esta reservada para cortesias.")
    repetido = await repositorio.tipo_repetido(sesion, datos["codigo"], datos["abreviatura"])
    if repetido is not None:
        campo = "codigo" if repetido.codigo == datos["codigo"] else "abreviatura"
        raise _validacion(campo, "Ya existe un tipo de entrada con ese valor.")
    descuento: Decimal = datos["descuento_pct"]
    texto = datos.get("documento_texto")
    if descuento > 0 and texto is None:
        raise _validacion("documento_texto", "Un tipo con descuento exige documento (RN-17).")
    fila = {
        **datos,
        "requiere_documento": texto is not None,
        "documento_texto": texto,
        "revendible": False,  # un tipo nuevo nunca es revendible (RN-31)
        "activo": True,
    }
    nuevo = dominio.TipoEntrada(datos["codigo"], descuento)
    await _exigir_tipos_validos(sesion, (*await tipos_entrada(sesion), nuevo), ahora)
    await repositorio.insertar_tipo(sesion, fila)
    await registrar(
        sesion,
        _actor(usuario),
        "precio.tipo_entrada_creado",
        "tipo_entrada",
        datos["codigo"],
        {"descuento_pct": _pct(descuento), "requiere_documento": fila["requiere_documento"]},
        ahora=ahora,
    )
    creado = await repositorio.tipo(sesion, datos["codigo"])
    return vista_tipo(creado)


async def modificar_tipo(
    sesion: AsyncSession, usuario: Usuario, codigo: str, datos: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    actual = await repositorio.tipo(sesion, codigo, bloquear=True)
    if actual is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese tipo de entrada.")
    descuento: Decimal = datos["descuento_pct"]
    if codigo == "adulto" and (descuento != 0 or datos["requiere_documento"]):
        raise _validacion("descuento_pct", "El tipo adulto no tiene descuento ni documento.")
    if codigo in CODIGOS_FIJOS and not datos["activo"]:
        raise _validacion("activo", f"El tipo {codigo} no se puede desactivar.")
    if datos["requiere_documento"] and datos.get("documento_texto") is None:
        raise _validacion("documento_texto", "Falta el texto del documento requerido.")
    if descuento > 0 and not datos["requiere_documento"]:
        raise _validacion("requiere_documento", "Un tipo con descuento exige documento (RN-17).")
    if not datos["requiere_documento"]:
        datos = {**datos, "documento_texto": None}
    cambiado = dominio.TipoEntrada(codigo, descuento, datos["activo"])
    otros = [t for t in await tipos_entrada(sesion) if t.codigo != codigo]
    await _exigir_tipos_validos(sesion, (*otros, cambiado), ahora)
    await repositorio.actualizar_tipo(sesion, codigo, datos)
    await registrar(
        sesion,
        _actor(usuario),
        "precio.tipo_entrada_modificado",
        "tipo_entrada",
        codigo,
        {
            "antes": {"descuento_pct": _pct(actual.descuento_pct), "activo": actual.activo},
            "despues": {"descuento_pct": _pct(descuento), "activo": datos["activo"]},
        },
        ahora=ahora,
    )
    return vista_tipo(await repositorio.tipo(sesion, codigo))


# --- carga de versiones ----------------------------------------------------------------------


def _leer_jsonb(crudo: Any) -> Any:
    # Por texto con Decimal: la ocupacion 0.80 no pasa por float.
    if isinstance(crudo, str):
        return json.loads(crudo, parse_float=Decimal)
    return crudo


async def _cargar(sesion: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, dominio.Version]:
    if not ids:
        return {}
    cabeceras = {}
    for i in ids:
        fila = await repositorio.version(sesion, i)
        if fila is not None:
            cabeceras[i] = fila
    bases: dict[UUID, list[dominio.PrecioBase]] = {i: [] for i in cabeceras}
    for p in await repositorio.precios_base(sesion, list(cabeceras)):
        bases[p.version_id].append(
            dominio.PrecioBase(
                p.sede_id,
                p.formato,
                p.clase_precio,
                p.monto_centimos,
                p.piso_centimos,
                p.techo_centimos,
            )
        )
    reglas: dict[UUID, list[dominio.Regla]] = {i: [] for i in cabeceras}
    for r in await repositorio.reglas(sesion, list(cabeceras)):
        reglas[r.version_id].append(
            dominio.Regla(
                r.id,
                r.nombre,
                r.prioridad,
                Decimal(r.ajuste_pct),
                dominio.Condiciones.desde_json(_leer_jsonb(r.condiciones)),
                r.activa,
            )
        )
    return {
        i: dominio.Version(i, Decimal(f.tope_descuento_pct), tuple(bases[i]), tuple(reglas[i]))
        for i, f in cabeceras.items()
    }


async def _cargar_una(sesion: AsyncSession, version_id: UUID) -> dominio.Version | None:
    return (await _cargar(sesion, [version_id])).get(version_id)


async def version_vigente(sesion: AsyncSession, ahora: datetime) -> dominio.Version | None:
    """La version que rige en ``ahora`` (E06 §4), o ``None`` si no hay ninguna."""
    vid = await repositorio.vigente_id(sesion, ahora)
    return None if vid is None else await _cargar_una(sesion, vid)


def _condiciones_json(c: dominio.Condiciones) -> dict[str, Any]:
    """E07 §13.1: la ocupacion es un numero (``0.40``); se guarda y se muestra asi."""
    crudo = c.a_json()
    for clave in _OCUPACIONES:
        if crudo[clave] is not None:
            crudo[clave] = float(crudo[clave])
    return crudo


def vista_version(f: Any, v: dominio.Version) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "numero": f.numero,
        "estado": f.estado,
        "nota": f.nota,
        "tope_descuento_pct": _pct(v.tope_descuento_pct),
        "vigente_desde": None if f.vigente_desde is None else en_lima(f.vigente_desde),
        "vigente_hasta": None if f.vigente_hasta is None else en_lima(f.vigente_hasta),
        "basada_en_id": None if f.basada_en_id is None else str(f.basada_en_id),
        "creado_en": en_lima(f.creado_en),
        "precios_base": [
            {
                "sede_id": str(p.sede_id),
                "formato": p.formato,
                "clase_precio": p.clase_precio,
                "monto": a_texto(p.monto_centimos),
                "piso": a_texto(p.piso_centimos),
                "techo": a_texto(p.techo_centimos),
            }
            for p in sorted(
                v.precios_base, key=lambda p: (str(p.sede_id), p.formato, p.clase_precio)
            )
        ],
        "reglas": [
            {
                "id": str(r.id),
                "nombre": r.nombre,
                "prioridad": r.prioridad,
                "ajuste_pct": _pct(r.ajuste_pct),
                "activa": r.activa,
                "condiciones": _condiciones_json(r.condiciones),
            }
            for r in sorted(v.reglas, key=lambda r: (r.prioridad, str(r.id)))
        ],
    }


def _resumen_version(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "numero": f.numero,
        "estado": f.estado,
        "nota": f.nota,
        "tope_descuento_pct": _pct(f.tope_descuento_pct),
        "vigente_desde": None if f.vigente_desde is None else en_lima(f.vigente_desde),
        "vigente_hasta": None if f.vigente_hasta is None else en_lima(f.vigente_hasta),
        "basada_en_id": None if f.basada_en_id is None else str(f.basada_en_id),
        "creado_en": en_lima(f.creado_en),
    }


async def _fila_y_version(
    sesion: AsyncSession, version_id: UUID, *, bloquear: bool = False
) -> tuple[Any, dominio.Version]:
    fila = await repositorio.version(sesion, version_id, bloquear=bloquear)
    if fila is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa version de precios.")
    v = await _cargar_una(sesion, version_id)
    if v is None:  # la fila existe y no se borra nunca
        raise RuntimeError("version de precios sin cabecera")
    return fila, v


# --- versiones (RF-GER-01 a 06) --------------------------------------------------------------


async def listar_versiones(sesion: AsyncSession, ahora: datetime) -> dict[str, Any]:
    vid = await repositorio.vigente_id(sesion, ahora)
    return {
        "items": [_resumen_version(f) for f in await repositorio.versiones(sesion)],
        "vigente_id": None if vid is None else str(vid),
    }


async def obtener_version(sesion: AsyncSession, version_id: UUID) -> dict[str, Any]:
    fila, v = await _fila_y_version(sesion, version_id)
    return vista_version(fila, v)


async def crear_borrador(
    sesion: AsyncSession,
    usuario: Usuario,
    basada_en_id: UUID | None,
    nota: str,
    ahora: datetime,
) -> dict[str, Any]:
    """Copia la version indicada o, sin ella, la vigente; las reglas conservan su ``id`` para
    emparejarlas al detectar un cambio grande (E09 §2.6)."""
    origen_id = basada_en_id or await repositorio.vigente_id(sesion, ahora)
    origen = None
    if origen_id is not None:
        origen = await _cargar_una(sesion, origen_id)
        if origen is None:
            raise _validacion("basada_en_id", "No existe esa version de precios.")
    version_id = uuid6.uuid7()
    await repositorio.insertar_version(
        sesion,
        {
            "id": version_id,
            "numero": await repositorio.siguiente_numero(sesion),
            "estado": "borrador",
            "tope_descuento_pct": Decimal(50) if origen is None else origen.tope_descuento_pct,
            "vigente_desde": None,
            "vigente_hasta": None,
            "basada_en_id": origen_id,
            "creado_por": usuario.cuenta_id,
            "aprobado_por": None,
            "nota": nota,
            "creado_en": ahora,
        },
    )
    if origen is not None:
        await _guardar_contenido(sesion, version_id, origen)
    return await obtener_version(sesion, version_id)


async def _guardar_contenido(sesion: AsyncSession, version_id: UUID, v: dominio.Version) -> None:
    await repositorio.reemplazar_contenido(
        sesion,
        version_id,
        [
            {
                "sede_id": p.sede_id,
                "formato": p.formato,
                "clase_precio": p.clase_precio,
                "monto_centimos": p.monto_centimos,
                "piso_centimos": p.piso_centimos,
                "techo_centimos": p.techo_centimos,
            }
            for p in v.precios_base
        ],
        [
            {
                "id": r.id,
                "nombre": r.nombre,
                "prioridad": r.prioridad,
                "ajuste_pct": r.ajuste_pct,
                "activa": r.activa,
                "condiciones": _condiciones_json(r.condiciones),
            }
            for r in v.reglas
        ],
    )


async def _requeridas(sesion: AsyncSession) -> set[dominio.ClavePrecio]:
    return dominio.combinaciones_requeridas(await catalogo.tipos_sala_por_sede(sesion))


def _desde_entrada(
    version_id: UUID, pedido: VersionEntrada, ids_actuales: set[UUID]
) -> tuple[dominio.Version, list[dict[str, str]]]:
    """Arma la ``Version`` del ``PUT``; devuelve tambien los errores de condiciones (E09 §2.5.5)."""
    errores: list[dict[str, str]] = []
    reglas = []
    vistos: set[UUID] = set()
    for i, r in enumerate(pedido.reglas):
        campo = f"reglas[{i}].condiciones"
        problemas = dominio.errores_de_condiciones(r.condiciones, campo)
        errores += problemas
        condiciones = (
            dominio.Condiciones() if problemas else dominio.Condiciones.desde_json(r.condiciones)
        )
        # Una regla conserva su id solo si ya era de esta version: un id ajeno o repetido es nuevo.
        regla_id = r.id if r.id in ids_actuales and r.id not in vistos else uuid6.uuid7()
        vistos.add(regla_id)
        reglas.append(
            dominio.Regla(regla_id, r.nombre, r.prioridad, r.ajuste_pct, condiciones, r.activa)
        )
    bases = tuple(
        dominio.PrecioBase(
            p.sede_id,
            p.formato,
            p.clase_precio,
            desde_texto(p.monto, f"precios_base[{i}].monto"),
            desde_texto(p.piso, f"precios_base[{i}].piso"),
            desde_texto(p.techo, f"precios_base[{i}].techo"),
        )
        for i, p in enumerate(pedido.precios_base)
    )
    return dominio.Version(version_id, pedido.tope_descuento_pct, bases, tuple(reglas)), errores


async def guardar_version(
    sesion: AsyncSession, version_id: UUID, pedido: VersionEntrada
) -> dict[str, Any]:
    fila, actual = await _fila_y_version(sesion, version_id, bloquear=True)
    if fila.estado not in ("borrador", "rechazada"):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se edita un borrador o una rechazada.")
    sedes = {p.sede_id for p in pedido.precios_base}
    faltan = sedes - await catalogo.sedes_existentes(sesion, list(sedes))
    if faltan:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Hay precios para sedes que no existen.",
            errores=[
                {"campo": f"precios_base[{i}].sede_id", "mensaje": "No existe esa sede"}
                for i, p in enumerate(pedido.precios_base)
                if p.sede_id in faltan
            ],
        )
    nueva, errores_condiciones = _desde_entrada(version_id, pedido, {r.id for r in actual.reglas})
    tipos = [t for t in await tipos_entrada(sesion) if t.activo]
    dominio.validar_version(nueva, await _requeridas(sesion), tipos, errores_condiciones)
    await repositorio.guardar_cabecera(
        sesion, version_id, nota=pedido.nota, tope_descuento_pct=pedido.tope_descuento_pct
    )
    await _guardar_contenido(sesion, version_id, nueva)
    return await obtener_version(sesion, version_id)


# --- calculo para otros modulos (E03 §5, E09 §2.7) -------------------------------------------


@dataclass(frozen=True)
class Calculadora:
    """La version vigente y los tipos de un instante: se carga una vez por peticion.

    ``esperadas``: la ocupacion esperada de la ultima corrida de pronostico disponible para las
    funciones pedidas al armarla (E09 §15.3 paso 4). Se usa cuando la ``FuncionPrecio`` trae su id
    y quien llama no pasa una ocupacion esperada propia. Sin pronostico, la regla "Baja demanda
    esperada" (o cualquiera con ``ocupacion_esperada_*``) no aplica.
    """

    version: dominio.Version | None
    tipos: tuple[dominio.TipoEntrada, ...]
    esperadas: Mapping[UUID, Decimal] = field(default_factory=dict)

    def calcular(
        self,
        funcion: dominio.FuncionPrecio,
        clase_precio: str,
        ocupacion_actual: Decimal,
        ocupacion_esperada: Decimal | None = None,
    ) -> dominio.ResultadoPrecios:
        """``PRECIO_INVALIDO`` si no hay version vigente o no tiene precio para la funcion."""
        if self.version is None:
            raise ErrorDeNegocio("PRECIO_INVALIDO", "No hay una version de precios vigente.")
        if ocupacion_esperada is None and funcion.funcion_id is not None:
            ocupacion_esperada = self.esperadas.get(funcion.funcion_id)
        return dominio.calcular_precios(
            funcion, clase_precio, ocupacion_actual, ocupacion_esperada, self.version, self.tipos
        )

    def intentar(
        self,
        funcion: dominio.FuncionPrecio,
        clase_precio: str,
        ocupacion_actual: Decimal,
        ocupacion_esperada: Decimal | None = None,
    ) -> dominio.ResultadoPrecios | None:
        """Como ``calcular``, pero ``None`` si no hay precio (lo que muestra la cartelera)."""
        try:
            return self.calcular(funcion, clase_precio, ocupacion_actual, ocupacion_esperada)
        except ErrorDeNegocio:
            return None


async def calculadora(
    sesion: AsyncSession, ahora: datetime, funcion_ids: Sequence[UUID] = ()
) -> Calculadora:
    """Con ``funcion_ids``, carga tambien su ocupacion esperada (una consulta para todas)."""
    esperadas = await pronostico.ocupaciones_esperadas(sesion, funcion_ids) if funcion_ids else {}
    return Calculadora(await version_vigente(sesion, ahora), await tipos_entrada(sesion), esperadas)


async def calcular_precios(
    sesion: AsyncSession,
    funcion: dominio.FuncionPrecio,
    clase_precio: str,
    ocupacion_actual: Decimal,
    ahora: datetime,
) -> dominio.ResultadoPrecios:
    """E03 §5: precios por tipo de entrada con la version vigente en ``ahora`` (y la ocupacion
    esperada, si ``funcion`` trae su id y tiene pronostico)."""
    ids = [funcion.funcion_id] if funcion.funcion_id is not None else []
    calc = await calculadora(sesion, ahora, ids)
    return calc.calcular(funcion, clase_precio, ocupacion_actual)


async def adultos_sin_pronostico(
    sesion: AsyncSession, funciones: Sequence[Any], ahora: datetime
) -> dict[UUID, int]:
    """Precio adulto de cada funcion con la version vigente, sin ocupacion actual ni esperada: la
    variable "precio relativo" del pronostico (E09 §15.2). Sin la esperada, porque es lo que se va a
    pronosticar; sin la actual, porque "Alta ocupacion" depende de la venta. Las filas traen
    ``id, sede_id, formato, inicia_en, sala_tipo``; una funcion sin precio no aparece."""
    calc = await calculadora(sesion, ahora)
    resultado = {}
    for f in funciones:
        fp = dominio.FuncionPrecio(f.sede_id, f.formato, f.inicia_en)
        r = calc.intentar(fp, catalogo.dominio.clase_de_sala(f.sala_tipo), Decimal(0))
        if r is not None:
            resultado[f.id] = r.adulto_centimos
    return resultado


async def exigir_precio_base(
    sesion: AsyncSession, funcion: catalogo.FuncionPorValidar, ahora: datetime
) -> None:
    """S-43: una sede no vende hasta tener precios base en una version publicada (CA-RF-OPE-01-5).
    Se registra en ``catalogo`` y corre antes de crear una funcion por la API."""
    v = await version_vigente(sesion, ahora)
    if v is None or v.precio_base((funcion.sede_id, funcion.formato, funcion.clase_precio)) is None:
        raise _validacion(
            "sala_id",
            "La version de precios vigente no tiene precio base para esta sede, formato y sala.",
        )


# --- simulacion (RF-GER-05, E07 §13.2) --------------------------------------------------------


def _adulto(r: dominio.ResultadoPrecios | None) -> str | None:
    return None if r is None else a_texto(r.adulto_centimos)


def _nombres(r: dominio.ResultadoPrecios | None) -> list[str]:
    return [] if r is None else [regla.nombre for regla in r.reglas_aplicadas]


def _promedio(valores: list[int]) -> str | None:
    if not valores:
        return None
    return a_texto(redondear_centimo(Decimal(sum(valores)) / len(valores)))


async def simular(
    sesion: AsyncSession, version_id: UUID, semana_inicio: date, ahora: datetime
) -> dict[str, Any]:
    """Precio actual y nuevo de cada funcion de la semana, sin cambiar nada (CA-RF-GER-05-1).

    La semana son los 7 dias desde ``semana_inicio`` (hora de Lima). "Actual" es la version
    vigente ahora. La ocupacion actual es la de este instante. Con pronostico, las dos versiones
    usan la ocupacion esperada de la ultima corrida disponible y el ingreso se calcula con sus
    entradas esperadas; sin pronostico, las entradas esperadas son el 50 % de la capacidad (E07
    §13.2).
    """
    _, nueva = await _fila_y_version(sesion, version_id)
    desde = datetime.combine(semana_inicio, datetime.min.time(), tzinfo=dominio.ZONA)
    funciones = await catalogo.funciones_entre(sesion, desde, desde + timedelta(days=7))
    calc = await calculadora(sesion, ahora)
    pronosticos = await pronostico.esperados(sesion, [f.id for f in funciones])
    ocupaciones = await _ocupaciones(sesion, [f.id for f in funciones])
    detalle: list[dict[str, Any]] = []
    errores: list[dict[str, Any]] = []
    adultos_actual: list[int] = []
    adultos_nuevo: list[int] = []
    ingreso_actual = Decimal(0)
    ingreso_nuevo = Decimal(0)
    for f in funciones:
        clase = catalogo.dominio.clase_de_sala(f.sala_tipo)
        fp = dominio.FuncionPrecio(f.sede_id, f.formato, f.inicia_en)
        ocupacion = ocupaciones.get(f.id, Decimal(0))
        esperado = pronosticos.get(f.id)
        esperadas = Decimal(f.capacidad) / 2 if esperado is None else esperado.entradas
        ocupacion_esperada = None if esperado is None else esperado.ocupacion
        actual = calc.intentar(fp, clase, ocupacion, ocupacion_esperada)
        try:
            nuevo: dominio.ResultadoPrecios | None = dominio.calcular_precios(
                fp, clase, ocupacion, ocupacion_esperada, nueva, calc.tipos
            )
        except ErrorDeNegocio as e:
            nuevo = None
            errores.append(
                {
                    "funcion_id": str(f.id),
                    "clase_precio": clase,
                    "tipo_entrada": e.datos.get("tipo_entrada"),
                    "motivo": e.codigo,
                }
            )
        if actual is not None:
            adultos_actual.append(actual.adulto_centimos)
            ingreso_actual += actual.adulto_centimos * esperadas
        if nuevo is not None:
            adultos_nuevo.append(nuevo.adulto_centimos)
            ingreso_nuevo += nuevo.adulto_centimos * esperadas
        detalle.append(
            {
                "funcion_id": str(f.id),
                "clase_precio": clase,
                "precio_adulto_actual": _adulto(actual),
                "precio_adulto_nuevo": _adulto(nuevo),
                "reglas_aplicadas": _nombres(nuevo),
                "tope_aplicado": False if nuevo is None else nuevo.tope_aplicado,
                "limite_aplicado": None if nuevo is None else nuevo.limite_aplicado,
            }
        )
    umbral = Decimal(await parametros.valor(sesion, "cambio_precio_umbral_aprobacion_pct"))
    cambios = dominio.cambios_grandes(nueva, calc.version, umbral)
    return {
        "semana_inicio": semana_inicio.isoformat(),
        "funciones_evaluadas": len(funciones),
        "resumen": {
            "precio_adulto_promedio_actual": _promedio(adultos_actual),
            "precio_adulto_promedio_nuevo": _promedio(adultos_nuevo),
            "ingreso_esperado_actual": a_texto(redondear_centimo(ingreso_actual)),
            "ingreso_esperado_nuevo": a_texto(redondear_centimo(ingreso_nuevo)),
        },
        "errores": errores,
        "requiere_aprobacion": bool(cambios),
        "cambios_grandes": [c.a_json() for c in cambios],
        "detalle": detalle,
    }


# --- publicacion y aprobacion (RF-GER-06, RF-GER-08, RN-21) ----------------------------------


async def publicar(
    sesion: AsyncSession,
    usuario: Usuario,
    version_id: UUID,
    vigente_desde: datetime,
    vigente_hasta: datetime | None,
    ahora: datetime,
) -> tuple[int, dict[str, Any]]:
    """``(200, version)`` si queda ``aprobada``; ``(202, {codigo, solicitud_aprobacion_id})`` si
    es un cambio grande (E09 §2.6)."""
    fila, v = await _fila_y_version(sesion, version_id, bloquear=True)
    if fila.estado != "borrador":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se publica un borrador.")
    if vigente_hasta is not None and vigente_hasta <= vigente_desde:
        raise _validacion("vigente_hasta", "Debe ser posterior a vigente_desde.")
    tipos = [t for t in await tipos_entrada(sesion) if t.activo]
    dominio.validar_version(v, await _requeridas(sesion), tipos)
    anterior_id = await repositorio.vigente_id(sesion, vigente_desde)
    anterior = None if anterior_id is None else await _cargar_una(sesion, anterior_id)
    umbral = Decimal(await parametros.valor(sesion, "cambio_precio_umbral_aprobacion_pct"))
    cambios = dominio.cambios_grandes(v, anterior, umbral)
    destino = "pendiente_aprobacion" if cambios else "aprobada"
    if not await repositorio.cambiar_estado(
        sesion,
        version_id,
        origen="borrador",
        destino=destino,
        vigente_desde=vigente_desde,
        vigente_hasta=vigente_hasta,
    ):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se publica un borrador.")
    datos_auditoria = {
        "numero": fila.numero,
        "vigente_desde": en_lima(vigente_desde),
        "vigente_hasta": None if vigente_hasta is None else en_lima(vigente_hasta),
        "anterior_id": None if anterior_id is None else str(anterior_id),
        "cambios_grandes": [c.a_json() for c in cambios],
    }
    await registrar(
        sesion,
        _actor(usuario),
        "precio.version_publicada",
        "version_precios",
        str(version_id),
        datos_auditoria,
        ahora=ahora,
    )
    if not cambios:
        return 200, await obtener_version(sesion, version_id)
    solicitud_id = await aprobaciones.solicitar(
        sesion,
        TIPO_SOLICITUD,
        version_id,
        usuario.cuenta_id,
        {"version_id": str(version_id), "nota": fila.nota, **datos_auditoria},
        ahora=ahora,
    )
    return 202, {"codigo": "REQUIERE_APROBACION", "solicitud_aprobacion_id": str(solicitud_id)}


async def resolver_cambio_precio(
    sesion: AsyncSession,
    solicitud: aprobaciones.Solicitud,
    aprobada: bool,
    actor: Actor,
    ahora: datetime,
) -> None:
    """Resolutor de ``cambio_precio`` (E03 §7.3), en la transaccion de la resolucion."""
    fila, v = await _fila_y_version(sesion, solicitud.referencia_id, bloquear=True)
    if fila.estado != "pendiente_aprobacion":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La version ya no espera aprobacion.")
    if aprobada:
        # Los tipos o las salas pudieron cambiar mientras esperaba: se valida otra vez.
        tipos = [t for t in await tipos_entrada(sesion) if t.activo]
        dominio.validar_version(v, await _requeridas(sesion), tipos)
    ok = await repositorio.cambiar_estado(
        sesion,
        fila.id,
        origen="pendiente_aprobacion",
        destino="aprobada" if aprobada else "rechazada",
        vigente_desde=fila.vigente_desde if aprobada else None,
        vigente_hasta=fila.vigente_hasta if aprobada else None,
        aprobado_por=actor.id if aprobada else None,
    )
    if not ok:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La version ya no espera aprobacion.")
    await registrar(
        sesion,
        actor,
        "precio.version_aprobada" if aprobada else "precio.version_rechazada",
        "version_precios",
        str(fila.id),
        {"numero": fila.numero, "solicitud_id": str(solicitud.id)},
        ahora=ahora,
    )


# --- semilla (V03 §3.4) ---------------------------------------------------------------------

# Precio base por zona: (formato, clase) → (monto, piso, techo) en centimos.
BASE_V1: dict[str, dict[tuple[str, str], tuple[int, int, int]]] = {
    "lima": {
        ("2D", "regular"): (1800, 900, 2700),
        ("3D", "regular"): (2200, 1100, 3300),
        ("2D", "prime"): (3500, 1750, 5250),
    },
    "provincia": {
        ("2D", "regular"): (1500, 750, 2250),
        ("3D", "regular"): (1900, 950, 2850),
    },
}
REGLAS_V1: tuple[tuple[str, int, str, dict[str, Any]], ...] = (
    ("Lunes a miércoles", 10, "-30.00", {"dias_semana": [1, 2, 3]}),
    ("Sábado noche", 20, "15.00", {"dias_semana": [6], "hora_desde": "18:00"}),
    ("Alta ocupación", 30, "10.00", {"ocupacion_actual_min": "0.80"}),
    ("Baja demanda esperada", 40, "-15.00", {"ocupacion_esperada_max": "0.30"}),
)
TIPOS_INICIALES: tuple[dict[str, Any], ...] = (
    {"codigo": "adulto", "abreviatura": "AD", "nombre": "Adulto", "descuento_pct": 0,
     "requiere_documento": False, "documento_texto": None, "revendible": True},
    {"codigo": "nino", "abreviatura": "NI", "nombre": "Niño", "descuento_pct": 30,
     "requiere_documento": True,
     "documento_texto": "DNI o partida que acredite menos de 12 años", "revendible": False},
    {"codigo": "adulto_mayor", "abreviatura": "AM", "nombre": "Adulto mayor", "descuento_pct": 30,
     "requiere_documento": True, "documento_texto": "DNI que acredite 60 años o más",
     "revendible": False},
    {"codigo": "discapacidad", "abreviatura": "DI", "nombre": "Persona con discapacidad",
     "descuento_pct": 30, "requiere_documento": True, "documento_texto": "Carné del CONADIS",
     "revendible": False},
)  # fmt: skip


async def sembrar(sesion: AsyncSession, ahora: datetime, creado_por: UUID) -> UUID:
    """Tipos de entrada (E02 §6) y la version 1, aprobada y vigente desde ``ahora`` (V03 §3.4)."""
    for t in TIPOS_INICIALES:
        await repositorio.insertar_tipo(sesion, {**t, "activo": True})
    version_id = uuid6.uuid7()
    await repositorio.insertar_version(
        sesion,
        {
            "id": version_id,
            "numero": await repositorio.siguiente_numero(sesion),
            "estado": "aprobada",
            "tope_descuento_pct": Decimal(50),
            "vigente_desde": ahora,
            "vigente_hasta": None,
            "basada_en_id": None,
            "creado_por": creado_por,
            "aprobado_por": None,
            "nota": "Version inicial (V03 §3.4)",
            "creado_en": ahora,
        },
    )
    bases = tuple(
        dominio.PrecioBase(sede_id, formato, clase, *montos)
        for sede_id, zona in (await catalogo.sedes_con_zona(sesion)).items()
        for (formato, clase), montos in BASE_V1[zona].items()
    )
    reglas = tuple(
        dominio.Regla(
            uuid6.uuid7(), nombre, prioridad, Decimal(ajuste), dominio.Condiciones.desde_json(c)
        )
        for nombre, prioridad, ajuste, c in REGLAS_V1
    )
    await _guardar_contenido(
        sesion, version_id, dominio.Version(version_id, Decimal(50), bases, reglas)
    )
    return version_id


async def id_version(sesion: AsyncSession, numero: int) -> UUID | None:
    fila = await repositorio.version_por_numero(sesion, numero)
    return None if fila is None else fila.id
