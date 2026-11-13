"""La version 1 de precios de V03 §3.4, armada con los tipos del dominio."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from kuntur.precios.dominio import (
    ZONA,
    Condiciones,
    FuncionPrecio,
    PrecioBase,
    Regla,
    TipoEntrada,
    Version,
)

LIMA = UUID("00000000-0000-0000-0000-00000000000a")
CUSCO = UUID("00000000-0000-0000-0000-00000000000c")
VERSION_1 = UUID("00000000-0000-0000-0000-000000000001")

# Dias de noviembre de 2026: el 19 es jueves.
LUNES, JUEVES, SABADO = 16, 19, 21


def soles(texto: str) -> int:
    enteros, decimales = texto.split(",")
    return int(enteros) * 100 + int(decimales)


def _base(sede: UUID, formato: str, clase: str, monto: str, piso: str, techo: str) -> PrecioBase:
    return PrecioBase(sede, formato, clase, soles(monto), soles(piso), soles(techo))


PRECIOS_BASE = (
    _base(LIMA, "2D", "regular", "18,00", "9,00", "27,00"),
    _base(LIMA, "3D", "regular", "22,00", "11,00", "33,00"),
    _base(LIMA, "2D", "prime", "35,00", "17,50", "52,50"),
    _base(CUSCO, "2D", "regular", "15,00", "7,50", "22,50"),
    _base(CUSCO, "3D", "regular", "19,00", "9,50", "28,50"),
)

LUNES_A_MIERCOLES = Regla(
    UUID("00000000-0000-0000-0001-000000000001"),
    "Lunes a miércoles",
    10,
    Decimal("-30.00"),
    Condiciones.desde_json({"dias_semana": [1, 2, 3]}),
)
SABADO_NOCHE = Regla(
    UUID("00000000-0000-0000-0001-000000000002"),
    "Sábado noche",
    20,
    Decimal("15.00"),
    Condiciones.desde_json({"dias_semana": [6], "hora_desde": "18:00"}),
)
ALTA_OCUPACION = Regla(
    UUID("00000000-0000-0000-0001-000000000003"),
    "Alta ocupación",
    30,
    Decimal("10.00"),
    Condiciones.desde_json({"ocupacion_actual_min": 0.80}),
)
BAJA_DEMANDA = Regla(
    UUID("00000000-0000-0000-0001-000000000004"),
    "Baja demanda esperada",
    40,
    Decimal("-15.00"),
    Condiciones.desde_json({"ocupacion_esperada_max": 0.30}),
)
REGLAS = (LUNES_A_MIERCOLES, SABADO_NOCHE, ALTA_OCUPACION, BAJA_DEMANDA)

TIPOS = (
    TipoEntrada("adulto", Decimal("0.00")),
    TipoEntrada("nino", Decimal("30.00")),
    TipoEntrada("adulto_mayor", Decimal("30.00")),
    TipoEntrada("discapacidad", Decimal("30.00")),
)

V1 = Version(VERSION_1, Decimal("50.00"), PRECIOS_BASE, REGLAS)


def funcion(sede: UUID, formato: str, dia: int, hora: int = 17, minuto: int = 0) -> FuncionPrecio:
    return FuncionPrecio(sede, formato, datetime(2026, 11, dia, hora, minuto, tzinfo=ZONA))
