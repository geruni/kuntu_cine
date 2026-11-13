"""Propiedades P1 a P7 del motor de precios (E09 §2.3), con ``hypothesis``.

Las versiones generadas pasan la validacion de E09 §2.5: las propiedades valen para "cualquier
entrada valida".
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from random import Random
from uuid import UUID

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from kuntur.plataforma.dinero import redondear_050
from kuntur.precios import dominio as d

SEDES = (UUID(int=1), UUID(int=2))
CERO_UTC = datetime(2026, 1, 1, tzinfo=UTC)


def pct(minimo: int, maximo: int) -> st.SearchStrategy[Decimal]:
    """Porcentaje con dos decimales en [minimo, maximo] (en centesimas)."""
    return st.integers(minimo, maximo).map(lambda c: Decimal(c) / 100)


ajustes = pct(-9999, 20000).filter(lambda a: a != 0)
descuentos = pct(-9999, 20000).filter(lambda a: a < 0)
recargos = pct(1, 20000)
ocupaciones = st.integers(0, 100).map(lambda c: Decimal(c) / 100)


@st.composite
def condiciones(draw: st.DrawFn) -> d.Condiciones:
    crudo: dict[str, object] = {}
    if draw(st.booleans()):
        crudo["dias_semana"] = draw(st.lists(st.integers(1, 7), max_size=7))
    if draw(st.booleans()):
        crudo["hora_desde"] = f"{draw(st.integers(11, 18)):02d}:00"
    if draw(st.booleans()):
        crudo["hora_hasta"] = f"{draw(st.integers(19, 23)):02d}:30"
    for clave in ("ocupacion_actual", "ocupacion_esperada"):
        if draw(st.booleans()):
            a, b = sorted((draw(ocupaciones), draw(ocupaciones)))
            crudo[f"{clave}_min"], crudo[f"{clave}_max"] = str(a), str(b)
    if draw(st.booleans()):
        crudo["sede_ids"] = [str(s) for s in draw(st.lists(st.sampled_from(SEDES), max_size=2))]
    if draw(st.booleans()):
        crudo["formatos"] = draw(st.lists(st.sampled_from(["2D", "3D"]), max_size=2))
    if draw(st.booleans()):
        crudo["clases_precio"] = draw(st.lists(st.sampled_from(["regular", "prime"]), max_size=2))
    return d.Condiciones.desde_json(crudo)


@st.composite
def reglas(draw: st.DrawFn, ajuste: st.SearchStrategy[Decimal] = ajustes) -> d.Regla:
    return d.Regla(
        id=UUID(int=draw(st.integers(0, 2**64))),
        nombre="r",
        prioridad=draw(st.integers(0, 5)),
        ajuste_pct=draw(ajuste),
        condiciones=draw(condiciones()),
        activa=draw(st.booleans()),
    )


@st.composite
def escenarios(
    draw: st.DrawFn,
) -> tuple[d.FuncionPrecio, d.Version, tuple[d.TipoEntrada, ...], Decimal, Decimal | None]:
    sede, formato = draw(st.sampled_from(SEDES)), draw(st.sampled_from(["2D", "3D"]))
    piso = draw(st.integers(1, 200)) * 50
    monto = piso + draw(st.integers(0, 200)) * 50
    techo = monto + draw(st.integers(0, 200)) * 50
    pb = d.PrecioBase(sede, formato, "regular", monto, piso, techo)
    version = d.Version(
        UUID(int=0),
        tope_descuento_pct=draw(pct(0, 9000)),
        precios_base=(pb,),
        reglas=tuple(draw(st.lists(reglas(), max_size=8, unique_by=lambda r: r.id))),
    )
    tipos = (
        d.TipoEntrada("adulto", Decimal(0)),
        *(
            d.TipoEntrada(f"tipo_{i}", desc, draw(st.booleans()))
            for i, desc in enumerate(draw(st.lists(pct(0, 9999), max_size=3)))
        ),
    )
    assume(d.errores_de_version(version, {pb.clave}, tipos) == [])
    minutos = draw(st.integers(0, 60 * 24 * 365))
    fn = d.FuncionPrecio(sede, formato, CERO_UTC + timedelta(minutes=minutos))
    esperada = draw(st.none() | ocupaciones)
    return fn, version, tipos, draw(ocupaciones), esperada


Escenario = tuple[d.FuncionPrecio, d.Version, tuple[d.TipoEntrada, ...], Decimal, Decimal | None]


def calcular(e: Escenario) -> d.ResultadoPrecios:
    fn, version, tipos, actual, esperada = e
    return d.calcular_precios(fn, "regular", actual, esperada, version, tipos)


@given(escenarios())
@settings(max_examples=400)
def test_p1_p2_p3_p4(e: Escenario) -> None:
    r = calcular(e)
    pb, tope = r.base, e[1].tope_descuento_pct
    assert pb.piso_centimos <= r.adulto_centimos <= pb.techo_centimos  # P1
    assert r.adulto_centimos >= redondear_050(Decimal(pb.monto_centimos) * (1 - tope / 100))  # P2
    for precio in r.precios.values():
        assert precio > 0 and precio % 50 == 0  # P3
        assert precio <= r.adulto_centimos  # P4
    assert r.precios["adulto"] == r.adulto_centimos


@given(escenarios())
def test_p5_sin_reglas_aplicables_el_adulto_es_la_base(e: Escenario) -> None:
    fn, version, tipos, actual, esperada = e
    inactivas = tuple(replace(r, activa=False) for r in version.reglas)
    for v in (replace(version, reglas=()), replace(version, reglas=inactivas)):
        r = d.calcular_precios(fn, "regular", actual, esperada, v, tipos)
        assert r.adulto_centimos == r.base.monto_centimos
        assert r.factor == 1
        assert not r.tope_aplicado
        assert r.limite_aplicado is None


@given(escenarios(), st.randoms(use_true_random=False))
def test_p6_el_orden_de_las_reglas_no_importa(e: Escenario, azar: Random) -> None:
    fn, version, tipos, actual, esperada = e
    mezcladas = list(version.reglas)
    azar.shuffle(mezcladas)
    otra = replace(version, reglas=tuple(mezcladas))
    assert calcular(e) == d.calcular_precios(fn, "regular", actual, esperada, otra, tipos)


@given(escenarios(), reglas(descuentos), reglas(recargos))
@settings(max_examples=300)
def test_p7_descuento_no_sube_y_recargo_no_baja(
    e: Escenario, descuento: d.Regla, recargo: d.Regla
) -> None:
    fn, version, tipos, actual, esperada = e
    antes = calcular(e)

    def con(regla: d.Regla) -> d.ResultadoPrecios:
        v = replace(version, reglas=(*version.reglas, regla))
        return d.calcular_precios(fn, "regular", actual, esperada, v, tipos)

    bajado, subido = con(descuento), con(recargo)
    assert bajado.adulto_centimos <= antes.adulto_centimos <= subido.adulto_centimos
    for codigo, precio in antes.precios.items():
        assert bajado.precios[codigo] <= precio <= subido.precios[codigo]
