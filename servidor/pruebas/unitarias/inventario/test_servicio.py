"""Servicio de inventario con un repositorio en memoria: el orden de las reglas, precios
congelados, liberar, vender, y el mapa (E09 §3–4, §5.3; E07 §4.2, §6.1). El trabajo de expirar
esta en ``compras`` (T-023)."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.catalogo import fachada as catalogo
from kuntur.inventario import repositorio, servicio
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.precios import fachada as precios
from pruebas.unitarias.inventario.test_dominio import SALA
from pruebas.unitarias.precios.semilla_v1 import LIMA, TIPOS, V1

AHORA = datetime(2026, 11, 19, 15, tzinfo=UTC)  # jueves 10:00 en Lima
FUNCION: Any = SimpleNamespace(
    id=uuid4(),
    sala_id=uuid4(),
    sede_id=LIMA,
    formato="2D",
    inicia_en=datetime(2026, 11, 19, 22, tzinfo=UTC),  # jueves 17:00 en Lima
)
CUENTA = uuid4()


class Sesion:
    def __init__(self) -> None:
        self.info: dict[str, Any] = {}  # como AsyncSession: ahi guarda al_confirmar sus acciones

    @asynccontextmanager
    async def begin_nested(self) -> Any:
        yield self


class Memoria:
    def __init__(self) -> None:
        self.estados = {
            a.id: SimpleNamespace(asiento_id=a.id, estado="libre", version=0, apartado_id=None)
            for a in SALA.values()
        }
        self.apartados: dict[UUID, Any] = {}
        self.asientos: dict[UUID, list[Any]] = {}
        self.eventos: list[str] = []
        self.bloqueados_por_otro: set[UUID] = set()

    def instalar(self, mp: pytest.MonkeyPatch) -> None:
        r = repositorio
        mp.setattr(r, "estados", self._estados)
        mp.setattr(r, "bloquear_libres", self._bloquear)
        mp.setattr(r, "insertar_apartado", self._insertar)
        mp.setattr(r, "insertar_asientos_apartado", self._insertar_asientos)
        mp.setattr(r, "marcar_apartados", self._marcar)
        mp.setattr(r, "apartado", self._apartado)
        mp.setattr(r, "apartado_activo_de", self._activo_de)
        mp.setattr(r, "asientos_de_apartado", self._de_apartado)
        mp.setattr(r, "cerrar_apartado", self._cerrar)
        mp.setattr(r, "liberar_asientos", self._liberar)
        mp.setattr(r, "vencidos", self._vencidos)
        mp.setattr(catalogo, "plano_de_sala", self._plano)
        mp.setattr(catalogo, "obtener_funcion", self._funcion)
        mp.setattr(parametros, "valor", self._valor)
        mp.setattr(precios, "calculadora", self._calculadora)
        mp.setattr(outbox, "publicar", self._publicar)

    async def _estados(self, *_: Any) -> list[Any]:
        return list(self.estados.values())

    async def _bloquear(self, _s: Any, _f: Any, ids: list[UUID]) -> list[UUID]:
        return [
            i
            for i in ids
            if self.estados[i].estado == "libre" and i not in self.bloqueados_por_otro
        ]

    async def _insertar(self, _s: Any, datos: dict[str, Any]) -> None:
        self.apartados[datos["id"]] = SimpleNamespace(**datos, estado="activo")

    async def _insertar_asientos(self, _s: Any, filas: list[dict[str, Any]]) -> None:
        for f in filas:
            self.asientos.setdefault(f["apartado_id"], []).append(SimpleNamespace(**f))

    async def _marcar(self, _s: Any, _f: Any, ids: list[UUID], a: UUID, _t: Any) -> list[Any]:
        for i in ids:
            e = self.estados[i]
            e.estado, e.apartado_id, e.version = "apartado", a, e.version + 1
        return [self.estados[i] for i in ids]

    async def _apartado(self, _s: Any, i: UUID, **_: Any) -> Any:
        return self.apartados.get(i)

    async def _activo_de(self, _s: Any, _f: Any, cuenta: UUID) -> Any:
        return next(
            (a for a in self.apartados.values() if a.cuenta_id == cuenta and a.estado == "activo"),
            None,
        )

    async def _de_apartado(self, _s: Any, a: UUID) -> list[Any]:
        return self.asientos.get(a, [])

    async def _cerrar(self, _s: Any, a: UUID, destino: str, _t: Any) -> bool:
        self.apartados[a].estado = destino
        return True

    async def _liberar(self, _s: Any, a: UUID, _t: Any) -> list[Any]:
        liberados = [e for e in self.estados.values() if e.apartado_id == a]
        for e in liberados:
            e.estado, e.apartado_id, e.version = "libre", None, e.version + 1
        return liberados

    async def _vencidos(self, _s: Any, ahora: datetime, _n: int) -> list[UUID]:
        return [
            i for i, a in self.apartados.items() if a.estado == "activo" and a.vence_en <= ahora
        ]

    async def _plano(self, *_: Any, solo: Any = None) -> list[Any]:
        return [
            SimpleNamespace(
                id=a.id, fila=a.fila, numero=a.numero, etiqueta=a.etiqueta, tipo=a.tipo,
                clase_precio=a.clase_precio, columna=a.columna,
                pareja_asiento_id=a.pareja_asiento_id,
            )
            for a in SALA.values()
            if solo is None or a.id in solo
        ]  # fmt: skip

    async def _funcion(self, *_: Any) -> Any:
        return FUNCION

    async def _valor(self, _s: Any, clave: str) -> int:
        return {"max_asientos_por_compra": 10, "apartado_duracion_seg": 480}[clave]

    async def _calculadora(self, *_: Any) -> Any:
        from kuntur.precios.servicio import Calculadora

        return Calculadora(V1, TIPOS)

    async def _publicar(self, _s: Any, tipo: str, *_: Any, **__: Any) -> UUID:
        self.eventos.append(tipo)
        return uuid4()


@pytest.fixture
def mem(monkeypatch: pytest.MonkeyPatch) -> Memoria:
    m = Memoria()
    m.instalar(monkeypatch)
    return m


def _ids(*etiquetas: str) -> list[UUID]:
    return [SALA[e].id for e in etiquetas]


async def _apartar(etiquetas: list[str], cuenta: UUID = CUENTA) -> servicio.Resultado:
    return await servicio.apartar(
        Sesion(),  # type: ignore[arg-type]
        FUNCION,
        _ids(*etiquetas),
        servicio.Titular("web", cuenta_id=cuenta),
        "general",
        AHORA,
    )


async def _codigo(etiquetas: list[str], cuenta: UUID | None = None) -> tuple[str, Any]:
    with pytest.raises(ErrorDeNegocio) as e:
        await _apartar(etiquetas, cuenta or uuid4())
    return e.value.codigo, e.value.datos


async def test_apartar_congela_precios_y_publica(mem: Memoria) -> None:
    r = await _apartar(["J-1", "J-2"])
    assert r.vence_en == AHORA + timedelta(seconds=480)
    por = {a["etiqueta"]: a for a in r.apartado["asientos"]}
    assert por["J-1"]["tipos_permitidos"] == ["discapacidad"]
    assert por["J-2"]["precios_por_tipo"]["nino"] == "12.50"
    assert {c.estado for c in r.cambios} == {"apartado"}
    assert r.cambios[0].a_json()["version"] == 1
    assert mem.eventos == ["apartado.creado"]
    (fila, _) = mem.asientos[UUID(r.apartado["id"])]
    assert fila.precio_adulto_centimos == 1800


async def test_orden_de_las_reglas(mem: Memoria) -> None:
    await _apartar(["F-8"], uuid4())
    assert (await _codigo([]))[0] == "LIMITE_ASIENTOS"
    assert (await _codigo(["A-1", "A-1"]))[0] == "LIMITE_ASIENTOS"
    codigo, datos = await _codigo(["J-2"])
    assert (codigo, datos["asiento_ids"]) == ("ASIENTO_RESTRINGIDO", [str(SALA["J-2"].id)])
    codigo, datos = await _codigo(["F-7", "F-8"])
    assert (codigo, datos["asiento_ids"]) == ("ASIENTO_NO_DISPONIBLE", [str(SALA["F-8"].id)])
    mem.bloqueados_por_otro.add(SALA["A-5"].id)  # SKIP LOCKED: lo tiene otra transaccion
    assert (await _codigo(["A-5"]))[0] == "ASIENTO_NO_DISPONIBLE"
    with pytest.raises(ErrorDeNegocio) as e:
        await servicio.apartar(
            Sesion(), FUNCION, [uuid4()], servicio.Titular("web", cuenta_id=uuid4()),  # type: ignore[arg-type]
            "general", AHORA,
        )  # fmt: skip
    assert e.value.codigo == "ASIENTO_NO_DISPONIBLE"  # un asiento de otra sala
    codigo, datos = await _codigo(["F-5", "F-6"])
    assert (codigo, datos["asientos_aislados"]) == ("ASIENTO_AISLADO", ["F-7"])
    await _apartar(["G-1"])
    assert (await _codigo(["G-12"], CUENTA))[0] == "APARTADO_ACTIVO_EXISTENTE"


async def test_liberar_y_vencidos(mem: Memoria) -> None:
    r = await _apartar(["D-1", "D-2"])
    apartado_id = UUID(r.apartado["id"])
    assert await servicio.vencidos(Sesion(), AHORA) == []  # type: ignore[arg-type]
    despues = AHORA + timedelta(seconds=481)
    assert await servicio.vencidos(Sesion(), despues) == [apartado_id]  # type: ignore[arg-type]
    cambios = await servicio.liberar_apartado(Sesion(), apartado_id, "vencido", despues)  # type: ignore[arg-type]
    assert cambios is not None and {c.estado for c in cambios} == {"libre"}
    assert mem.apartados[apartado_id].estado == "vencido"
    assert mem.eventos == ["apartado.creado", "apartado.liberado"]
    # Ya no esta activo: liberar otra vez no hace nada.
    otra = await servicio.liberar_apartado(Sesion(), apartado_id, "cancelado", AHORA)  # type: ignore[arg-type]
    assert otra is None
    assert await servicio.liberar_apartado(Sesion(), uuid4(), "cancelado", AHORA) is None  # type: ignore[arg-type]


async def test_vender(mem: Memoria, monkeypatch: pytest.MonkeyPatch) -> None:
    """T3 (E09 §5.3): asientos congelados, bloqueo en orden y ``apartado → vendido``."""
    r = await _apartar(["E-1", "E-2"])
    apartado_id = UUID(r.apartado["id"])
    ap = mem.apartados[apartado_id]
    congelados = await servicio.asientos_congelados(Sesion(), ap)  # type: ignore[arg-type]
    assert sorted(a.etiqueta for a in congelados) == ["E-1", "E-2"]
    assert all(a.precios_por_tipo["adulto"] == a.precio_adulto_centimos for a in congelados)
    assert all("adulto" in a.tipos_permitidos for a in congelados)

    async def bloquear(_s: Any, a: UUID) -> list[UUID]:
        return sorted(e.asiento_id for e in mem.estados.values() if e.apartado_id == a)

    async def vender(_s: Any, a: UUID, ids: list[UUID], entradas: list[UUID], _t: Any) -> Any:
        hechos = []
        for i, e in zip(ids, entradas, strict=True):
            fila = mem.estados[i]
            if fila.apartado_id != a or fila.estado != "apartado":
                continue  # como el WHERE del UPDATE real
            fila.estado, fila.apartado_id, fila.version = "vendido", None, fila.version + 1
            fila.entrada_id = e
            hechos.append(fila)
        return hechos

    monkeypatch.setattr(repositorio, "bloquear_asientos_de_apartado", bloquear)
    monkeypatch.setattr(repositorio, "marcar_vendidos", vender)
    ids = await servicio.bloquear_asientos_de_apartado(Sesion(), apartado_id)  # type: ignore[arg-type]
    assert ids == sorted(ids) and len(ids) == 2
    entradas = {i: uuid4() for i in ids}
    cambios = await servicio.marcar_vendidos(Sesion(), apartado_id, entradas, AHORA)  # type: ignore[arg-type]
    assert {c.estado for c in cambios} == {"vendido"}
    assert ap.estado == "convertido"
    assert {mem.estados[i].entrada_id for i in ids} == set(entradas.values())
    # Si algo cambio con el bloqueo tomado, no se vende a medias.
    with pytest.raises(RuntimeError):
        await servicio.marcar_vendidos(Sesion(), apartado_id, entradas, AHORA)  # type: ignore[arg-type]


async def test_mapa(mem: Memoria) -> None:
    r = await _apartar(["C-1", "C-2"])
    m = await servicio.mapa(Sesion(), FUNCION, CUENTA, AHORA)  # type: ignore[arg-type]
    por = {a["etiqueta"]: a for a in m["asientos"]}
    assert por["C-1"]["estado"] == "apartado" and por["A-1"]["estado"] == "libre"
    assert por["J-2"]["pareja_asiento_id"] == str(SALA["J-1"].id)
    assert m["mi_apartado"]["id"] == r.apartado["id"]
    assert m["precios"]["regular"]["adulto"] == "18.00"
    otro = await servicio.mapa(Sesion(), FUNCION, None, AHORA)  # type: ignore[arg-type]
    assert otro["mi_apartado"] is None
    vista = await servicio.vista_apartado(Sesion(), mem.apartados[UUID(r.apartado["id"])])  # type: ignore[arg-type]
    assert [a["etiqueta"] for a in vista["asientos"]] == ["C-1", "C-2"]
