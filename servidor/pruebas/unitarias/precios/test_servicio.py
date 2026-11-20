"""Servicio de precios sin base de datos: vistas, armado del ``PUT``, calculadora, simulacion,
publicacion y tipos de entrada con un repositorio falso (E07 §13, E09 §2.5–2.7)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.aprobaciones import fachada as aprobaciones
from kuntur.catalogo import fachada as catalogo
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.precios import dominio, repositorio, servicio
from kuntur.precios.esquemas import VersionEntrada
from kuntur.pronostico import fachada as pronostico
from pruebas.unitarias.precios.semilla_v1 import JUEVES, LIMA, LUNES, TIPOS, V1, funcion

AHORA = datetime(2026, 11, 13, 15, tzinfo=UTC)
USUARIO: Any = SimpleNamespace(cuenta_id=uuid4(), rol="gerencia_comercial", sede_id=None)


def _fila_version(v: dominio.Version, estado: str = "borrador", **otros: Any) -> Any:
    return SimpleNamespace(
        id=v.id,
        numero=2,
        estado=estado,
        nota="n",
        tope_descuento_pct=v.tope_descuento_pct,
        vigente_desde=None,
        vigente_hasta=None,
        basada_en_id=None,
        creado_en=AHORA,
        **otros,
    )


def test_vista_version_y_condiciones_como_numeros() -> None:
    vista = servicio.vista_version(_fila_version(V1), V1)
    assert vista["tope_descuento_pct"] == "50.00" and vista["vigente_desde"] is None
    assert {p["monto"] for p in vista["precios_base"]} >= {"18.00", "35.00", "15.00"}
    alta = next(r for r in vista["reglas"] if r["nombre"] == "Alta ocupación")
    assert alta["condiciones"]["ocupacion_actual_min"] == 0.8
    assert alta["ajuste_pct"] == "10.00"
    assert [r["prioridad"] for r in vista["reglas"]] == [10, 20, 30, 40]


def test_leer_jsonb_sin_float() -> None:
    assert servicio._leer_jsonb('{"x": 0.80}') == {"x": Decimal("0.80")}
    assert servicio._leer_jsonb({"x": 1}) == {"x": 1}


def test_desde_entrada_conserva_solo_ids_propios() -> None:
    propia, ajena = uuid4(), uuid4()
    regla = {"nombre": "r", "prioridad": 1, "ajuste_pct": "-10.00", "condiciones": {}}
    pedido = VersionEntrada.model_validate(
        {
            "tope_descuento_pct": "40.00",
            "precios_base": [
                {"sede_id": str(LIMA), "formato": "2D", "clase_precio": "regular",
                 "monto": "18.00", "piso": "9.00", "techo": "27.00"},
            ],
            "reglas": [
                {**regla, "id": str(propia)},
                {**regla, "id": str(propia)},  # repetida: se vuelve nueva
                {**regla, "id": str(ajena)},
                {**regla, "condiciones": {"dias_semana": [0]}},
            ],
            "estado": "aprobada",  # de solo lectura: se ignora
        }
    )  # fmt: skip
    v, errores = servicio._desde_entrada(V1.id, pedido, {propia})
    ids = [r.id for r in v.reglas]
    assert ids[0] == propia and len(set(ids)) == 4 and ajena not in ids
    assert v.tope_descuento_pct == Decimal("40.00")
    assert v.precios_base[0].monto_centimos == 1800
    assert errores == [
        {"campo": "reglas[3].condiciones.dias_semana", "mensaje": errores[0]["mensaje"]}
    ]


def test_calculadora() -> None:
    calc = servicio.Calculadora(V1, TIPOS)
    r = calc.calcular(funcion(LIMA, "2D", LUNES), "regular", Decimal(0))
    assert r.precios["nino"] == 900
    assert calc.intentar(funcion(LIMA, "2D", JUEVES), "prime", Decimal(0)) is not None
    sin = servicio.Calculadora(None, TIPOS)
    assert sin.intentar(funcion(LIMA, "2D", JUEVES), "regular", Decimal(0)) is None
    with pytest.raises(ErrorDeNegocio):
        sin.calcular(funcion(LIMA, "2D", JUEVES), "regular", Decimal(0))


def test_auxiliares_de_la_simulacion() -> None:
    assert servicio._promedio([]) is None
    assert servicio._promedio([1800, 1250]) == "15.25"
    assert servicio._adulto(None) is None and servicio._nombres(None) == []
    r = servicio.Calculadora(V1, TIPOS).calcular(funcion(LIMA, "2D", LUNES), "regular", Decimal(0))
    assert servicio._adulto(r) == "12.50" and servicio._nombres(r) == ["Lunes a miércoles"]


# --- con un repositorio y fachadas falsos ----------------------------------------------------


class Falso:
    """Lo minimo de ``repositorio``, ``catalogo``, ``parametros``, ``auditoria`` y
    ``aprobaciones`` que usan los casos de uso."""

    def __init__(self) -> None:
        self.tipos = {
            t.codigo: SimpleNamespace(
                codigo=t.codigo,
                abreviatura=t.codigo[:2].upper(),
                nombre=t.codigo,
                descuento_pct=t.descuento_pct,
                requiere_documento=t.descuento_pct > 0,
                documento_texto="DNI" if t.descuento_pct > 0 else None,
                revendible=t.codigo == "adulto",
                activo=True,
            )
            for t in TIPOS
        }
        self.versiones: dict[UUID, tuple[Any, dominio.Version]] = {}
        self.vigente: UUID | None = None
        self.auditoria: list[str] = []
        self.solicitudes: list[UUID] = []
        self.estados: list[tuple[str, str]] = []
        # Pronostico por clase de sala de las funciones de ``_funciones`` (T-049).
        self.pronostico: dict[str, Any] = {}
        self.ids_funciones: dict[UUID, str] = {}

    def instalar(self, mp: pytest.MonkeyPatch) -> None:
        r = repositorio
        mp.setattr(r, "tipos", self._tipos)
        mp.setattr(r, "tipo", self._tipo)
        mp.setattr(r, "tipo_repetido", self._repetido)
        mp.setattr(r, "insertar_tipo", self._insertar_tipo)
        mp.setattr(r, "actualizar_tipo", self._actualizar_tipo)
        mp.setattr(r, "aprobadas_desde", self._aprobadas)
        mp.setattr(r, "versiones", self._versiones)
        mp.setattr(r, "version", self._version)
        mp.setattr(r, "vigente_id", self._vigente)
        mp.setattr(r, "cambiar_estado", self._cambiar_estado)
        mp.setattr(servicio, "_cargar", self._cargar)
        mp.setattr(servicio, "registrar", self._registrar)
        mp.setattr(servicio, "_requeridas", self._requeridas)
        mp.setattr(parametros, "valor", self._valor)
        mp.setattr(aprobaciones, "solicitar", self._solicitar)
        mp.setattr(catalogo, "funciones_entre", self._funciones)
        mp.setattr(servicio, "obtener_version", self._obtener)
        mp.setattr(pronostico, "esperados", self._esperados)
        mp.setattr(pronostico, "ocupaciones_esperadas", self._ocupaciones_esperadas)

    async def _esperados(self, _s: Any, ids: Any) -> dict[UUID, Any]:
        return {
            i: self.pronostico[self.ids_funciones[i]]
            for i in ids
            if self.ids_funciones.get(i) in self.pronostico
        }

    async def _ocupaciones_esperadas(self, s: Any, ids: Any) -> dict[UUID, Decimal]:
        return {i: e.ocupacion for i, e in (await self._esperados(s, ids)).items()}

    async def _tipos(self, _s: Any) -> list[Any]:
        return list(self.tipos.values())

    async def _tipo(self, _s: Any, codigo: str, **_: Any) -> Any:
        return self.tipos.get(codigo)

    async def _repetido(self, _s: Any, codigo: str, abreviatura: str) -> Any:
        for t in self.tipos.values():
            if codigo == t.codigo or abreviatura == t.abreviatura:
                return t
        return None

    async def _insertar_tipo(self, _s: Any, datos: dict[str, Any]) -> None:
        self.tipos[datos["codigo"]] = SimpleNamespace(**datos)

    async def _actualizar_tipo(self, _s: Any, codigo: str, datos: dict[str, Any]) -> None:
        self.tipos[codigo] = SimpleNamespace(**{**vars(self.tipos[codigo]), **datos})

    async def _aprobadas(self, _s: Any, _t: Any) -> list[UUID]:
        return [i for i, (f, _) in self.versiones.items() if f.estado == "aprobada"]

    async def _versiones(self, _s: Any) -> list[Any]:
        return [f for f, _ in self.versiones.values()]

    async def _version(self, _s: Any, i: UUID, **_: Any) -> Any:
        return self.versiones[i][0] if i in self.versiones else None

    async def _vigente(self, _s: Any, _t: Any) -> UUID | None:
        return self.vigente

    async def _cambiar_estado(self, _s: Any, i: UUID, **kw: Any) -> bool:
        self.estados.append((kw["origen"], kw["destino"]))
        self.versiones[i][0].estado = kw["destino"]
        return True

    async def _cargar(self, _s: Any, ids: Any) -> dict[UUID, dominio.Version]:
        return {i: self.versiones[i][1] for i in ids if i in self.versiones}

    async def _registrar(self, _s: Any, _a: Any, accion: str, *_: Any, **__: Any) -> int:
        self.auditoria.append(accion)
        return 1

    async def _requeridas(self, _s: Any) -> set[Any]:
        return set()

    async def _valor(self, _s: Any, _c: str) -> int:
        return 30

    async def _solicitar(self, *_: Any, **__: Any) -> UUID:
        sid = uuid4()
        self.solicitudes.append(sid)
        return sid

    async def _funciones(self, *_: Any) -> list[Any]:
        f = funcion(LIMA, "2D", LUNES)
        filas = [
            SimpleNamespace(
                id=uuid4(), sede_id=LIMA, formato="2D", inicia_en=f.inicia_en, capacidad=150,
                sala_tipo="regular",
            ),
            SimpleNamespace(
                id=uuid4(), sede_id=LIMA, formato="2D", inicia_en=f.inicia_en, capacidad=60,
                sala_tipo="prime",
            ),
        ]  # fmt: skip
        self.ids_funciones = {x.id: x.sala_tipo for x in filas}
        return filas

    async def _obtener(self, _s: Any, i: UUID) -> dict[str, Any]:
        return {"id": str(i), "estado": self.versiones[i][0].estado}

    def agregar(self, v: dominio.Version, estado: str) -> None:
        self.versiones[v.id] = (_fila_version(v, estado), v)


@pytest.fixture
def falso(monkeypatch: pytest.MonkeyPatch) -> Falso:
    f = Falso()
    f.instalar(monkeypatch)
    f.agregar(V1, "aprobada")
    f.vigente = V1.id
    return f


def _tipo(**cambios: Any) -> dict[str, Any]:
    return {"codigo": "estudiante", "abreviatura": "ES", "nombre": "Estudiante",
            "descuento_pct": Decimal(20), "documento_texto": "Carné", **cambios}  # fmt: skip


async def _codigo(coro: Any) -> str:
    with pytest.raises(ErrorDeNegocio) as e:
        await coro
    return e.value.codigo


async def test_crear_tipo(falso: Falso) -> None:
    creado = await servicio.crear_tipo(None, USUARIO, _tipo(), AHORA)  # type: ignore[arg-type]
    assert (creado["revendible"], creado["requiere_documento"]) == (False, True)
    assert falso.auditoria == ["precio.tipo_entrada_creado"]
    for malo in (
        _tipo(abreviatura="CO", codigo="colegio"),
        _tipo(codigo="otro"),  # abreviatura ES repetida
        _tipo(abreviatura="EX"),  # codigo repetido
        _tipo(codigo="docente", abreviatura="DO", documento_texto=None),
    ):
        assert await _codigo(servicio.crear_tipo(None, USUARIO, malo, AHORA)) == "VALIDACION"  # type: ignore[arg-type]


async def test_crear_tipo_que_deja_un_precio_en_cero(falso: Falso) -> None:
    barata = dominio.Version(
        uuid4(), Decimal(50), (dominio.PrecioBase(LIMA, "2D", "regular", 1800, 50, 2700),)
    )
    falso.agregar(barata, "pendiente_aprobacion")
    crear = servicio.crear_tipo(None, USUARIO, _tipo(descuento_pct=Decimal(80)), AHORA)  # type: ignore[arg-type]
    assert await _codigo(crear) == "PRECIO_INVALIDO"


def _cambio(**cambios: Any) -> dict[str, Any]:
    return {"nombre": "Niño", "descuento_pct": Decimal(40), "requiere_documento": True,
            "documento_texto": "DNI", "activo": True, **cambios}  # fmt: skip


async def test_modificar_tipo(falso: Falso) -> None:
    hecho = await servicio.modificar_tipo(None, USUARIO, "nino", _cambio(), AHORA)  # type: ignore[arg-type]
    assert hecho["descuento_pct"] == "40.00"
    sin_doc = await servicio.modificar_tipo(
        None,  # type: ignore[arg-type]
        USUARIO,
        "adulto_mayor",
        _cambio(descuento_pct=Decimal(0), requiere_documento=False),
        AHORA,
    )
    assert sin_doc["documento_texto"] is None
    casos = [
        ("nada", _cambio(), "NO_ENCONTRADO"),
        ("adulto", _cambio(), "VALIDACION"),
        ("adulto", _cambio(descuento_pct=Decimal(0), activo=False), "VALIDACION"),
        ("discapacidad", _cambio(activo=False), "VALIDACION"),
        ("nino", _cambio(documento_texto=None), "VALIDACION"),
        ("nino", _cambio(requiere_documento=False), "VALIDACION"),
    ]
    for codigo, datos, esperado in casos:
        modificar = servicio.modificar_tipo(None, USUARIO, codigo, datos, AHORA)  # type: ignore[arg-type]
        assert await _codigo(modificar) == esperado, (codigo, datos)


async def test_publicar_directo_o_con_aprobacion(falso: Falso) -> None:
    igual = dominio.Version(uuid4(), V1.tope_descuento_pct, V1.precios_base, V1.reglas)
    falso.agregar(igual, "borrador")
    estado, cuerpo = await servicio.publicar(None, USUARIO, igual.id, AHORA, None, AHORA)  # type: ignore[arg-type]
    assert (estado, cuerpo["estado"]) == (200, "aprobada")

    fuerte = dominio.Regla(uuid4(), "Fuerte", 1, Decimal(-45))
    grande = dominio.Version(uuid4(), V1.tope_descuento_pct, V1.precios_base, (*V1.reglas, fuerte))
    falso.agregar(grande, "borrador")
    estado, cuerpo = await servicio.publicar(None, USUARIO, grande.id, AHORA, None, AHORA)  # type: ignore[arg-type]
    assert (estado, cuerpo["codigo"]) == (202, "REQUIERE_APROBACION")
    assert cuerpo["solicitud_aprobacion_id"] == str(falso.solicitudes[0])
    assert falso.estados[-1] == ("borrador", "pendiente_aprobacion")
    assert falso.auditoria == ["precio.version_publicada"] * 2

    otra = servicio.publicar(None, USUARIO, grande.id, AHORA, None, AHORA)  # type: ignore[arg-type]
    assert await _codigo(otra) == "ESTADO_INVALIDO"
    nueva = dominio.Version(uuid4(), V1.tope_descuento_pct, V1.precios_base, V1.reglas)
    falso.agregar(nueva, "borrador")
    al_reves = servicio.publicar(None, USUARIO, nueva.id, AHORA, AHORA, AHORA)  # type: ignore[arg-type]
    assert await _codigo(al_reves) == "VALIDACION"
    assert await _codigo(servicio.publicar(None, USUARIO, uuid4(), AHORA, None, AHORA)) == (  # type: ignore[arg-type]
        "NO_ENCONTRADO"
    )


async def test_resolver_cambio_de_precio(falso: Falso) -> None:
    pendiente = dominio.Version(uuid4(), V1.tope_descuento_pct, V1.precios_base, V1.reglas)
    falso.agregar(pendiente, "pendiente_aprobacion")
    solicitud: Any = SimpleNamespace(id=uuid4(), referencia_id=pendiente.id)
    actor: Any = SimpleNamespace(id=uuid4())
    await servicio.resolver_cambio_precio(None, solicitud, True, actor, AHORA)  # type: ignore[arg-type]
    assert falso.estados[-1] == ("pendiente_aprobacion", "aprobada")
    assert falso.auditoria[-1] == "precio.version_aprobada"
    otra = servicio.resolver_cambio_precio(None, solicitud, False, actor, AHORA)  # type: ignore[arg-type]
    assert await _codigo(otra) == "ESTADO_INVALIDO"

    rechazada = dominio.Version(uuid4(), V1.tope_descuento_pct, V1.precios_base, V1.reglas)
    falso.agregar(rechazada, "pendiente_aprobacion")
    solicitud = SimpleNamespace(id=uuid4(), referencia_id=rechazada.id)
    await servicio.resolver_cambio_precio(None, solicitud, False, actor, AHORA)  # type: ignore[arg-type]
    assert falso.auditoria[-1] == "precio.version_rechazada"


async def test_simular(falso: Falso, monkeypatch: pytest.MonkeyPatch) -> None:
    async def ocupaciones(_s: Any, ids: Any) -> dict[UUID, Decimal]:
        return dict.fromkeys(ids, Decimal("0.10"))

    monkeypatch.setattr(servicio, "_FUENTE_OCUPACION", [])
    servicio.registrar_fuente_ocupacion(ocupaciones)
    sin_prime = dominio.Version(
        uuid4(), V1.tope_descuento_pct, V1.precios_base[:1], V1.reglas
    )  # solo Lima 2D regular
    falso.agregar(sin_prime, "borrador")
    sim = await servicio.simular(None, sin_prime.id, date(2026, 11, 12), AHORA)  # type: ignore[arg-type]
    assert sim["funciones_evaluadas"] == 2
    regular, prime = sim["detalle"]
    assert (regular["precio_adulto_actual"], regular["precio_adulto_nuevo"]) == ("12.50", "12.50")
    assert (prime["precio_adulto_actual"], prime["precio_adulto_nuevo"]) == ("24.50", None)
    assert sim["errores"][0]["motivo"] == "PRECIO_INVALIDO"
    assert sim["resumen"]["ingreso_esperado_nuevo"] == "937.50"  # 12,50 × 75
    assert sim["requiere_aprobacion"] is False


async def test_simular_con_pronostico(falso: Falso, monkeypatch: pytest.MonkeyPatch) -> None:
    """T-049: con pronostico, la ocupacion esperada entra en las reglas de las dos versiones y el
    ingreso usa las entradas esperadas en vez del 50 % de la capacidad."""
    monkeypatch.setattr(servicio, "_FUENTE_OCUPACION", [])
    falso.pronostico = {
        "regular": SimpleNamespace(ocupacion=Decimal("0.250"), entradas=Decimal("37.5")),
        "prime": SimpleNamespace(ocupacion=Decimal("0.900"), entradas=Decimal("54.0")),
    }
    sim = await servicio.simular(None, V1.id, date(2026, 11, 12), AHORA)  # type: ignore[arg-type]
    regular, prime = sim["detalle"]
    # Lunes −30 % y "Baja demanda esperada" −15 %: 18,00 × 0,595 = 10,71 → 10,50.
    assert regular["precio_adulto_nuevo"] == regular["precio_adulto_actual"] == "10.50"
    assert "Baja demanda esperada" in regular["reglas_aplicadas"]
    assert prime["precio_adulto_nuevo"] == "24.50"  # 0,90 esperado: la regla no aplica
    assert "Baja demanda esperada" not in prime["reglas_aplicadas"]
    # 10,50 × 37,5 + 24,50 × 54 = 393,75 + 1 323,00
    assert sim["resumen"]["ingreso_esperado_nuevo"] == "1716.75"


async def test_calculadora_usa_la_ocupacion_esperada_por_id(falso: Falso) -> None:
    f = funcion(LIMA, "2D", JUEVES)
    con_id = dominio.FuncionPrecio(f.sede_id, f.formato, f.inicia_en, uuid4())
    calc = servicio.Calculadora(V1, TIPOS, {con_id.funcion_id: Decimal("0.200")})  # type: ignore[dict-item]
    assert calc.calcular(con_id, "regular", Decimal(0)).adulto_centimos == 1550  # 18 × 0,85
    sin_id = dominio.FuncionPrecio(f.sede_id, f.formato, f.inicia_en)
    assert calc.calcular(sin_id, "regular", Decimal(0)).adulto_centimos == 1800
    # Quien pasa su propia ocupacion esperada manda sobre la del pronostico.
    assert calc.calcular(con_id, "regular", Decimal(0), Decimal("0.90")).adulto_centimos == 1800
