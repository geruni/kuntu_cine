"""Motor de precios, dominio puro (E09 §2; RN-13 a RN-16, RN-21, RF-GER-01 a 08).

Sin base de datos ni reloj: la version, la funcion, la ocupacion y los tipos de entrada llegan por
parametro. El dinero es ``int`` de centimos y los porcentajes y la ocupacion son ``Decimal``; nada
pasa por ``float`` (E09 §1).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from kuntur.plataforma.dinero import redondear_050
from kuntur.plataforma.errores import ErrorDeNegocio

ZONA = ZoneInfo("America/Lima")
Formato = Literal["2D", "3D"]
ClasePrecio = Literal["regular", "prime"]
TipoSala = Literal["regular", "3d", "prime"]
Limite = Literal["piso", "techo"]
ClavePrecio = tuple[UUID, str, str]  # (sede_id, formato, clase_precio)

FORMATOS: frozenset[str] = frozenset({"2D", "3D"})
CLASES_PRECIO: frozenset[str] = frozenset({"regular", "prime"})
CIEN = Decimal(100)
UNO = Decimal(1)
CERO = Decimal(0)
AJUSTE_MINIMO = Decimal(-100)  # excluido: un -100 % dejaria el factor en cero (E09 §2.5.3)
AJUSTE_MAXIMO = Decimal(200)  # incluido
MULTIPLO = 50
PISO_MINIMO = 50

# Un producto de muchos factores con dos decimales cada uno supera las 28 cifras del contexto por
# omision; con mas cifras el resultado no se redondea a mitad de camino y no depende del orden.
_PRECISION = 200
_PATRON_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$", re.ASCII)

CONDICIONES = (
    "dias_semana",
    "hora_desde",
    "hora_hasta",
    "ocupacion_actual_min",
    "ocupacion_actual_max",
    "ocupacion_esperada_min",
    "ocupacion_esperada_max",
    "sede_ids",
    "formatos",
    "clases_precio",
)


# --- Condiciones de una regla (E09 §2.2) ------------------------------------------------------
class CondicionesInvalidas(ValueError):
    """Las condiciones no tienen el formato de E09 §2.2 (E09 §2.5.5).

    ``errores``: lista de (clave, mensaje).
    """

    def __init__(self, errores: list[tuple[str, str]]) -> None:
        super().__init__("condiciones invalidas")
        self.errores = errores


@dataclass(frozen=True)
class Condiciones:
    """Una condicion ``None`` no restringe."""

    dias_semana: frozenset[int] | None = None
    hora_desde: time | None = None
    hora_hasta: time | None = None
    ocupacion_actual_min: Decimal | None = None
    ocupacion_actual_max: Decimal | None = None
    ocupacion_esperada_min: Decimal | None = None
    ocupacion_esperada_max: Decimal | None = None
    sede_ids: frozenset[UUID] | None = None
    formatos: frozenset[str] | None = None
    clases_precio: frozenset[str] | None = None

    @classmethod
    def desde_json(cls, crudo: Mapping[str, Any] | None) -> Condiciones:
        """Lee el ``jsonb`` de ``regla_precio.condiciones``; valida el formato de E09 §2.5.5."""
        if crudo is None:
            return cls()
        if not isinstance(crudo, Mapping):
            raise CondicionesInvalidas([("condiciones", "Debe ser un objeto")])
        errores: list[tuple[str, str]] = [
            (clave, "Condicion desconocida") for clave in crudo if clave not in CONDICIONES
        ]
        valores: dict[str, Any] = {}
        lectores = {
            "dias_semana": _leer_dias,
            "hora_desde": _leer_hora,
            "hora_hasta": _leer_hora,
            "ocupacion_actual_min": _leer_ocupacion,
            "ocupacion_actual_max": _leer_ocupacion,
            "ocupacion_esperada_min": _leer_ocupacion,
            "ocupacion_esperada_max": _leer_ocupacion,
            "sede_ids": _leer_sedes,
            "formatos": _lector_lista(FORMATOS, "Formato"),
            "clases_precio": _lector_lista(CLASES_PRECIO, "Clase de precio"),
        }
        for clave, leer in lectores.items():
            crudo_valor = crudo.get(clave)
            if crudo_valor is None:
                continue
            try:
                valores[clave] = leer(crudo_valor)
            except ValueError as e:
                errores.append((clave, str(e)))
        for menor, mayor in (
            ("ocupacion_actual_min", "ocupacion_actual_max"),
            ("ocupacion_esperada_min", "ocupacion_esperada_max"),
            ("hora_desde", "hora_hasta"),
        ):
            if menor in valores and mayor in valores and valores[menor] > valores[mayor]:
                errores.append((menor, f"No puede ser mayor que {mayor}"))
        if errores:
            raise CondicionesInvalidas(errores)
        return cls(**valores)

    def a_json(self) -> dict[str, Any]:
        """Forma de E07 §13.1: todas las claves, ``null`` las que no restringen."""

        def lista(valores: Iterable[Any] | None) -> list[Any] | None:
            return None if valores is None else sorted(valores)

        def hora(h: time | None) -> str | None:
            return None if h is None else h.strftime("%H:%M")

        def ocup(o: Decimal | None) -> str | None:
            return None if o is None else _texto_decimal(o)

        return {
            "dias_semana": lista(self.dias_semana),
            "hora_desde": hora(self.hora_desde),
            "hora_hasta": hora(self.hora_hasta),
            "ocupacion_actual_min": ocup(self.ocupacion_actual_min),
            "ocupacion_actual_max": ocup(self.ocupacion_actual_max),
            "ocupacion_esperada_min": ocup(self.ocupacion_esperada_min),
            "ocupacion_esperada_max": ocup(self.ocupacion_esperada_max),
            "sede_ids": lista(None if self.sede_ids is None else map(str, self.sede_ids)),
            "formatos": lista(self.formatos),
            "clases_precio": lista(self.clases_precio),
        }

    def se_cumplen(
        self,
        funcion: FuncionPrecio,
        clase_precio: str,
        ocupacion_actual: Decimal,
        ocupacion_esperada: Decimal | None,
    ) -> bool:
        """E09 §2.2: aplica si se cumplen todas las condiciones no nulas."""
        inicio = funcion.inicia_en.astimezone(ZONA)
        if self.dias_semana is not None and inicio.isoweekday() not in self.dias_semana:
            return False
        hora = inicio.time()
        if self.hora_desde is not None and hora < self.hora_desde:
            return False
        if self.hora_hasta is not None and hora >= self.hora_hasta:
            return False
        if not _en_rango(ocupacion_actual, self.ocupacion_actual_min, self.ocupacion_actual_max):
            return False
        if self.ocupacion_esperada_min is not None or self.ocupacion_esperada_max is not None:
            # Sin pronostico, una regla que depende de el no aplica.
            if ocupacion_esperada is None:
                return False
            if not _en_rango(
                ocupacion_esperada, self.ocupacion_esperada_min, self.ocupacion_esperada_max
            ):
                return False
        if self.sede_ids is not None and funcion.sede_id not in self.sede_ids:
            return False
        if self.formatos is not None and funcion.formato not in self.formatos:
            return False
        return self.clases_precio is None or clase_precio in self.clases_precio


def _en_rango(valor: Decimal, minimo: Decimal | None, maximo: Decimal | None) -> bool:
    return (minimo is None or minimo <= valor) and (maximo is None or valor <= maximo)


def _es_lista(valor: Any) -> bool:
    return isinstance(valor, list | tuple)


def _leer_dias(valor: Any) -> frozenset[int]:
    if not _es_lista(valor):
        raise ValueError("Debe ser una lista de dias (1 = lunes … 7 = domingo)")
    dias = set()
    for d in valor:
        if isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 7:
            raise ValueError("Cada dia va de 1 (lunes) a 7 (domingo)")
        dias.add(d)
    return frozenset(dias)


def _leer_hora(valor: Any) -> time:
    if not isinstance(valor, str) or not _PATRON_HORA.match(valor):
        raise ValueError("La hora debe tener la forma HH:MM")
    horas, minutos = valor.split(":")
    return time(int(horas), int(minutos))


def _leer_ocupacion(valor: Any) -> Decimal:
    if isinstance(valor, bool) or not isinstance(valor, int | float | str | Decimal):
        raise ValueError("La ocupacion es un numero entre 0 y 1")
    try:
        # Por texto: el jsonb llega como float y Decimal(float) arrastraria el error binario.
        numero = Decimal(str(valor))
    except InvalidOperation:
        raise ValueError("La ocupacion es un numero entre 0 y 1") from None
    if not numero.is_finite() or not CERO <= numero <= UNO:
        raise ValueError("La ocupacion es un numero entre 0 y 1")
    return numero


def _leer_sedes(valor: Any) -> frozenset[UUID]:
    if not _es_lista(valor):
        raise ValueError("Debe ser una lista de sedes")
    try:
        return frozenset(s if isinstance(s, UUID) else UUID(str(s)) for s in valor)
    except ValueError:
        raise ValueError("Sede invalida") from None


def _lector_lista(permitidos: frozenset[str], nombre: str) -> Any:
    def leer(valor: Any) -> frozenset[str]:
        if not _es_lista(valor):
            raise ValueError("Debe ser una lista")
        if any(not isinstance(v, str) or v not in permitidos for v in valor):
            raise ValueError(f"{nombre} invalido")
        return frozenset(valor)

    return leer


def errores_de_condiciones(crudo: Any, campo: str) -> list[dict[str, str]]:
    """Errores de formato de unas condiciones en la forma de ``datos.errores`` (E07 §2)."""
    try:
        Condiciones.desde_json(crudo)
    except CondicionesInvalidas as e:
        return [{"campo": f"{campo}.{clave}", "mensaje": msj} for clave, msj in e.errores]
    return []


# --- Datos de entrada (E09 §2.1) ----------------------------------------------------------------
@dataclass(frozen=True)
class FuncionPrecio:
    sede_id: UUID
    formato: str
    inicia_en: datetime  # con zona; la hora de Lima se calcula aqui
    # Con el id, la ``Calculadora`` busca la ocupacion esperada del pronostico (T-049).
    funcion_id: UUID | None = None


@dataclass(frozen=True)
class PrecioBase:
    sede_id: UUID
    formato: str
    clase_precio: str
    monto_centimos: int
    piso_centimos: int
    techo_centimos: int

    @property
    def clave(self) -> ClavePrecio:
        return (self.sede_id, self.formato, self.clase_precio)


@dataclass(frozen=True)
class Regla:
    id: UUID
    nombre: str
    prioridad: int
    ajuste_pct: Decimal
    condiciones: Condiciones = field(default_factory=Condiciones)
    activa: bool = True


@dataclass(frozen=True)
class TipoEntrada:
    codigo: str
    descuento_pct: Decimal
    activo: bool = True


@dataclass(frozen=True)
class Version:
    id: UUID
    tope_descuento_pct: Decimal
    precios_base: tuple[PrecioBase, ...]
    reglas: tuple[Regla, ...] = ()

    def precio_base(self, clave: ClavePrecio) -> PrecioBase | None:
        for pb in self.precios_base:
            if pb.clave == clave:
                return pb
        return None


def ocupacion_actual(vendidos: int, apartados: int, capacidad: int, bloqueados: int) -> Decimal:
    """E09 §2.1: ``(vendidos + apartados) / (capacidad − bloqueados)``; 1 si no queda aforo."""
    disponible = capacidad - bloqueados
    if disponible <= 0:
        return UNO
    # Acotada a [0, 1]: el dato es una foto y la regla compara contra ese intervalo.
    return min(UNO, max(CERO, Decimal(vendidos + apartados) / Decimal(disponible)))


# --- Calculo (E09 §2.3, §2.4) ---------------------------------------------------------------
@dataclass(frozen=True)
class ResultadoPrecios:
    version_precios_id: UUID
    base: PrecioBase
    reglas_aplicadas: tuple[Regla, ...]
    factor: Decimal
    tope_aplicado: bool
    limite_aplicado: Limite | None
    ocupacion_actual: Decimal
    ocupacion_esperada: Decimal | None
    adulto_centimos: int
    precios: dict[str, int]  # codigo del tipo de entrada -> centimos

    def detalle(self) -> dict[str, Any]:
        """``detalle_precio`` de E09 §2.4, listo para ``jsonb``."""
        return {
            "version_precios_id": str(self.version_precios_id),
            "base_centimos": self.base.monto_centimos,
            "piso_centimos": self.base.piso_centimos,
            "techo_centimos": self.base.techo_centimos,
            "reglas": [
                {"id": str(r.id), "nombre": r.nombre, "ajuste_pct": _texto_pct(r.ajuste_pct)}
                for r in self.reglas_aplicadas
            ],
            "factor": _texto_decimal(self.factor),
            "tope_aplicado": self.tope_aplicado,
            "limite_aplicado": self.limite_aplicado,
            "ocupacion_actual": _texto_ocupacion(self.ocupacion_actual),
            "ocupacion_esperada": (
                None
                if self.ocupacion_esperada is None
                else _texto_ocupacion(self.ocupacion_esperada)
            ),
            "adulto_centimos": self.adulto_centimos,
        }


def reglas_aplicables(
    version: Version,
    funcion: FuncionPrecio,
    clase_precio: str,
    ocupacion_actual: Decimal,
    ocupacion_esperada: Decimal | None,
) -> tuple[Regla, ...]:
    """Las reglas activas que aplican, en orden ``(prioridad, id)`` (E09 §2.3)."""
    aplican = [
        r
        for r in version.reglas
        if r.activa and r.condiciones.se_cumplen(funcion, clase_precio, ocupacion_actual,
                                                 ocupacion_esperada)
    ]  # fmt: skip
    return tuple(sorted(aplican, key=lambda r: (r.prioridad, str(r.id))))


def calcular_precios(
    funcion: FuncionPrecio,
    clase_precio: str,
    ocupacion_actual: Decimal,
    ocupacion_esperada: Decimal | None,
    version: Version,
    tipos: Iterable[TipoEntrada],
) -> ResultadoPrecios:
    """E09 §2.3. ``PRECIO_INVALIDO`` si falta el precio base o algun precio queda en cero."""
    clave = (funcion.sede_id, funcion.formato, clase_precio)
    pb = version.precio_base(clave)
    if pb is None:
        raise ErrorDeNegocio(
            "PRECIO_INVALIDO",
            "La version de precios no tiene precio base para esta funcion.",
            errores=[{"campo": "precios_base", "mensaje": _mensaje_falta(clave)}],
        )
    aplicables = reglas_aplicables(version, funcion, clase_precio, ocupacion_actual,
                                   ocupacion_esperada)  # fmt: skip
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        factor = UNO
        for r in aplicables:
            factor *= UNO + r.ajuste_pct / CIEN  # RN-13, S-06: multiplicativo
        factor_minimo = UNO - version.tope_descuento_pct / CIEN
        tope_aplicado = factor < factor_minimo
        if tope_aplicado:
            factor = factor_minimo  # RF-GER-04
        bruto = Decimal(pb.monto_centimos) * factor
    limite: Limite | None = None
    acotado = bruto
    if bruto < pb.piso_centimos:  # RN-14
        acotado, limite = Decimal(pb.piso_centimos), "piso"
    elif bruto > pb.techo_centimos:
        acotado, limite = Decimal(pb.techo_centimos), "techo"
    # Piso y techo son multiplos de 50: redondear no saca al adulto del intervalo.
    adulto = redondear_050(acotado)
    precios: dict[str, int] = {}
    for t in tipos:
        if not t.activo:
            continue
        precio = redondear_050(Decimal(adulto) * (UNO - t.descuento_pct / CIEN))  # S-05
        if precio <= 0:
            raise ErrorDeNegocio(
                "PRECIO_INVALIDO",
                "Un tipo de entrada quedaria con precio cero.",
                errores=[{"campo": "tipos_entrada", "mensaje": f"El tipo {t.codigo} queda en 0"}],
                tipo_entrada=t.codigo,
            )
        precios[t.codigo] = precio
    return ResultadoPrecios(
        version_precios_id=version.id,
        base=pb,
        reglas_aplicadas=aplicables,
        factor=factor,
        tope_aplicado=tope_aplicado,
        limite_aplicado=limite,
        ocupacion_actual=ocupacion_actual,
        ocupacion_esperada=ocupacion_esperada,
        adulto_centimos=adulto,
        precios=precios,
    )


# --- Validacion de una version (E09 §2.5) -------------------------------------------------------
def combinaciones_requeridas(
    tipos_sala_por_sede: Mapping[UUID, Iterable[str]],
) -> set[ClavePrecio]:
    """E09 §2.5.2: las combinaciones (sede, formato, clase) que existen en las salas."""
    requeridas: set[ClavePrecio] = set()
    for sede_id, tipos_sala in tipos_sala_por_sede.items():
        tipos = set(tipos_sala)
        if tipos & {"regular", "3d"}:
            requeridas.add((sede_id, "2D", "regular"))
        if "3d" in tipos:
            requeridas.add((sede_id, "3D", "regular"))
        if "prime" in tipos:
            requeridas.add((sede_id, "2D", "prime"))
    return requeridas


def errores_de_version(
    version: Version,
    requeridas: Iterable[ClavePrecio],
    tipos: Iterable[TipoEntrada],
) -> list[dict[str, str]]:
    """Todo lo que E09 §2.5 (1 a 4) rechaza, en la forma de ``datos.errores``.

    El punto 5 (formato de las condiciones) se revisa al leer el ``jsonb`` con
    ``errores_de_condiciones``: una ``Version`` ya trae las condiciones leidas.
    """
    errores: list[dict[str, str]] = []

    def error(campo: str, mensaje: str) -> None:
        errores.append({"campo": campo, "mensaje": mensaje})

    activos = [t for t in tipos if t.activo]
    vistas: set[ClavePrecio] = set()
    for i, pb in enumerate(version.precios_base):
        campo = f"precios_base[{i}]"
        if pb.clave in vistas:
            error(campo, "Combinacion de sede, formato y clase repetida")
        vistas.add(pb.clave)
        if pb.formato not in FORMATOS:
            error(f"{campo}.formato", "Formato invalido")
        if pb.clase_precio not in CLASES_PRECIO:
            error(f"{campo}.clase_precio", "Clase de precio invalida")
        for nombre, valor in (
            ("monto", pb.monto_centimos),
            ("piso", pb.piso_centimos),
            ("techo", pb.techo_centimos),
        ):
            if valor % MULTIPLO != 0:
                error(f"{campo}.{nombre}", "Debe ser multiplo de 0.50")
        if pb.piso_centimos < PISO_MINIMO:
            error(f"{campo}.piso", "El piso minimo es 0.50")
        if not pb.piso_centimos <= pb.monto_centimos <= pb.techo_centimos:
            error(f"{campo}.monto", "Debe cumplirse piso ≤ monto ≤ techo")
        for t in activos:
            # Peor caso: el piso con el descuento del tipo (CB-05).
            peor = redondear_050(Decimal(pb.piso_centimos) * (UNO - t.descuento_pct / CIEN))
            if peor <= 0:
                error(f"{campo}.piso", f"Con el tipo {t.codigo} el precio quedaria en 0")
    for clave in sorted(set(requeridas) - vistas, key=lambda c: (str(c[0]), c[1], c[2])):
        error("precios_base", _mensaje_falta(clave))
    for i, r in enumerate(version.reglas):
        if not AJUSTE_MINIMO < r.ajuste_pct <= AJUSTE_MAXIMO or r.ajuste_pct == 0:
            error(f"reglas[{i}].ajuste_pct", "Debe estar en (−100, 200] y no ser 0")
    return errores


def validar_version(
    version: Version,
    requeridas: Iterable[ClavePrecio],
    tipos: Iterable[TipoEntrada],
    errores_previos: Sequence[dict[str, str]] = (),
) -> None:
    """Lanza ``PRECIO_INVALIDO`` con la lista completa (E09 §2.5)."""
    errores = [*errores_previos, *errores_de_version(version, requeridas, tipos)]
    if errores:
        raise ErrorDeNegocio(
            "PRECIO_INVALIDO", "La version de precios tiene errores.", errores=errores
        )


# --- Cambio grande (E09 §2.6, RN-21, S-07) ------------------------------------------------------
@dataclass(frozen=True)
class CambioGrande:
    tipo: Literal["precio_base", "regla"]
    nombre: str
    cambio_pct: Decimal  # relativo para un precio base; en puntos para una regla
    clave: ClavePrecio | None = None  # solo para un precio base
    regla_id: UUID | None = None  # solo para una regla

    def a_json(self) -> dict[str, str]:
        """Forma de ``cambios_grandes`` de E07 §13.2."""
        return {"tipo": self.tipo, "nombre": self.nombre, "cambio_pct": _texto_pct(self.cambio_pct)}


def cambios_grandes(
    borrador: Version, anterior: Version | None, umbral_pct: Decimal
) -> list[CambioGrande]:
    """Compara el borrador con la version que estara vigente en su ``vigente_desde``.

    ``umbral_pct`` es ``cambio_precio_umbral_aprobacion_pct``. Sin version anterior no hay contra
    que comparar. Una regla inactiva cuenta como ajuste 0: no cambia ningun precio.
    """
    if anterior is None:
        return []
    cambios: list[CambioGrande] = []
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for pb in borrador.precios_base:
            previo = anterior.precio_base(pb.clave)
            # Sin precio previo (sede o sala nueva) no hay valor relativo que medir.
            if previo is None:
                continue
            relativo = (
                Decimal(pb.monto_centimos - previo.monto_centimos)
                / Decimal(previo.monto_centimos)
                * CIEN
            )
            if abs(relativo) > umbral_pct:
                cambios.append(
                    CambioGrande("precio_base", _nombre_clave(pb.clave), relativo, clave=pb.clave)
                )
    previas = {r.id: r for r in anterior.reglas}
    nuevas = {r.id: r for r in borrador.reglas}
    for regla_id in [*nuevas, *(i for i in previas if i not in nuevas)]:
        nueva, previa = nuevas.get(regla_id), previas.get(regla_id)
        diferencia = _ajuste_efectivo(nueva) - _ajuste_efectivo(previa)
        if abs(diferencia) > umbral_pct:
            nombre = nueva.nombre if nueva is not None else previas[regla_id].nombre
            cambios.append(CambioGrande("regla", nombre, diferencia, regla_id=regla_id))
    return cambios


def _ajuste_efectivo(regla: Regla | None) -> Decimal:
    return regla.ajuste_pct if regla is not None and regla.activa else CERO


# --- Formatos de texto -------------------------------------------------------------------------
def _texto_pct(valor: Decimal) -> str:
    """``-30`` → ``"-30.00"`` (E07 §13.1)."""
    return str(valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _texto_ocupacion(valor: Decimal) -> str:
    return str(valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _texto_decimal(valor: Decimal) -> str:
    """Al menos dos decimales, sin perder los que tenga: ``0.5`` → ``"0.50"``, ``1.265`` igual."""
    exponente = valor.normalize().as_tuple().exponent
    if isinstance(exponente, int) and exponente >= -2:
        return str(valor.quantize(Decimal("0.01")))
    return str(valor.normalize())


def _nombre_clave(clave: ClavePrecio) -> str:
    sede_id, formato, clase = clave
    return f"{formato} {clase} de la sede {sede_id}"


def _mensaje_falta(clave: ClavePrecio) -> str:
    return f"Falta el precio base {_nombre_clave(clave)}"
