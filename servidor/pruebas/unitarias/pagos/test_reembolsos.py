"""``procesar_reembolsos`` y ``solicitar_reembolso`` sin base de datos (T-025, E09 §5.8).

El almacen en memoria respeta ``UPDATE … WHERE estado = <origen>`` como el SQL real.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.auditoria import fachada as auditoria
from kuntur.pagos import reembolsos, trabajos
from kuntur.pagos import repositorio as repositorio_pagos
from kuntur.pagos.puertos import ResultadoReembolso
from kuntur.pagos.servicio import SinRespuesta
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeProveedor
from kuntur.plataforma.fallas import FallaInyectada

AHORA = datetime(2026, 11, 19, 15, tzinfo=UTC)


class Reloj:
    def __init__(self) -> None:
        self.momento = AHORA

    def ahora(self) -> datetime:
        return self.momento


class Fallas:
    def __init__(self) -> None:
        self.activo: str | None = None

    async def punto(self, nombre: str) -> None:
        if nombre == self.activo:
            self.activo = None
            raise FallaInyectada(nombre)


class BD:
    @asynccontextmanager
    async def transaccion(self) -> AsyncIterator[None]:
        yield None


class Pasarela:
    """``ServicioPagos`` falso: guarda los reembolsos por clave, como la pasarela."""

    def __init__(self) -> None:
        self.hechos: dict[str, ResultadoReembolso] = {}
        self.llamadas: list[str] = []
        self.falla: Exception | None = None

    async def reembolsar(self, *, clave_idempotencia: str, referencia_pasarela: str,
                         monto_centimos: int) -> ResultadoReembolso:  # fmt: skip
        self.llamadas.append(clave_idempotencia)
        if self.falla is not None:
            raise self.falla
        return self.hechos.setdefault(
            clave_idempotencia,
            ResultadoReembolso(
                estado="completado", referencia_pasarela=f"ree_{len(self.hechos)}",
                clave_idempotencia=clave_idempotencia, monto_centimos=monto_centimos,
                referencia_cargo=referencia_pasarela,
            ),
        )  # fmt: skip

    async def consultar_reembolso(self, clave: str) -> ResultadoReembolso | None:
        if self.falla is not None:
            raise self.falla
        return self.hechos.get(clave)


def _reembolso(medio: str = "tarjeta") -> reembolsos.Reembolso:
    return reembolsos.Reembolso(
        id=uuid4(), compra_id=uuid4(), intento_pago_id=uuid4(), pasarela="simulada",
        cargo_referencia="car_1", diferencia_conciliacion_id=None, motivo="cancelacion_cliente",
        monto_centimos=3600, medio=medio, estado="pendiente", clave_idempotencia="c:1",
        referencia_pasarela=None, solicitado_por=None, motivo_texto=None, oferta_reventa_id=None,
        intentos=0, proximo_intento_en=AHORA, ultimo_error=None, creado_en=AHORA,
        completado_en=None,
    )  # fmt: skip


class Almacen:
    def __init__(self, mp: pytest.MonkeyPatch) -> None:
        self.filas: dict[UUID, reembolsos.Reembolso] = {}
        self.completados: list[UUID] = []
        mp.setattr(reembolsos, "pendientes", self._pendientes)
        mp.setattr(reembolsos, "en_proceso_antes_de", self._en_proceso)
        mp.setattr(reembolsos, "a_taquilla", self._mover("pendiente", "pendiente_en_taquilla"))
        mp.setattr(reembolsos, "tomar", self._tomar)
        mp.setattr(reembolsos, "devolver", self._devolver)
        mp.setattr(reembolsos, "a_revision", self._revision)
        mp.setattr(reembolsos, "completar", self._completar)

    def agregar(self, r: reembolsos.Reembolso) -> reembolsos.Reembolso:
        self.filas[r.id] = r
        return r

    def estado(self, r: reembolsos.Reembolso) -> str:
        return self.filas[r.id].estado

    async def _pendientes(self, _s: Any, ahora: datetime, _n: int) -> list[Any]:
        return [r for r in self.filas.values()
                if r.estado == "pendiente" and r.proximo_intento_en <= ahora]  # fmt: skip

    async def _en_proceso(self, _s: Any, limite: datetime, _n: int) -> list[Any]:
        return [r for r in self.filas.values()
                if r.estado == "en_proceso" and r.proximo_intento_en < limite]  # fmt: skip

    def _mover(self, origen: str, destino: str) -> Any:
        async def mover(_s: Any, rid: UUID, *_a: Any) -> bool:
            if self.filas[rid].estado != origen:
                return False
            self.filas[rid] = replace(self.filas[rid], estado=destino)
            return True

        return mover

    async def _tomar(self, _s: Any, rid: UUID, ahora: datetime) -> int | None:
        r = self.filas[rid]
        if r.estado != "pendiente":
            return None
        self.filas[rid] = replace(r, estado="en_proceso", intentos=r.intentos + 1,
                                  proximo_intento_en=ahora)  # fmt: skip
        return r.intentos + 1

    async def _devolver(self, _s: Any, rid: UUID, proximo: datetime, error: Any) -> bool:
        r = self.filas[rid]
        if r.estado != "en_proceso":
            return False
        self.filas[rid] = replace(r, estado="pendiente", proximo_intento_en=proximo,
                                  ultimo_error=error or r.ultimo_error)  # fmt: skip
        return True

    async def _revision(self, _s: Any, rid: UUID, error: str, ahora: Any) -> bool:
        ok = await self._mover("en_proceso", "requiere_revision")(None, rid)
        if ok:
            self.filas[rid] = replace(self.filas[rid], ultimo_error=error)
        return bool(ok)

    async def _completar(self, _s: Any, rid: UUID, _ref: Any, _a: Any, **_: Any) -> bool:
        ok = await self._mover("en_proceso", "completado")(None, rid)
        if ok:
            self.completados.append(rid)
        return bool(ok)


@pytest.fixture
def mundo(monkeypatch: pytest.MonkeyPatch) -> tuple[Almacen, Pasarela, Any]:
    almacen = Almacen(monkeypatch)
    pasarela = Pasarela()
    ctx = SimpleNamespace(bd=BD(), reloj=Reloj(), fallas=Fallas(), extras={"pagos": pasarela})
    return almacen, pasarela, ctx


async def test_envia_con_la_clave_del_reembolso_y_completa(mundo: Any) -> None:
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(_reembolso())
    assert await trabajos.procesar_reembolsos(ctx) is False
    assert almacen.estado(r) == "completado" and pasarela.llamadas == [str(r.id)]
    await trabajos.procesar_reembolsos(ctx)  # nada mas que hacer
    assert pasarela.llamadas == [str(r.id)] and almacen.completados == [r.id]


async def test_efectivo_queda_para_taquilla(mundo: Any) -> None:
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(_reembolso("efectivo"))
    await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "pendiente_en_taquilla" and pasarela.llamadas == []


async def test_falla_reintentable_espera_con_retroceso_y_a_los_10_va_a_revision(
    mundo: Any,
) -> None:
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(_reembolso())
    pasarela.falla = SinRespuesta("crear_reembolso")
    await trabajos.procesar_reembolsos(ctx)
    fila = almacen.filas[r.id]
    assert fila.estado == "pendiente" and fila.intentos == 1
    assert fila.proximo_intento_en == AHORA + timedelta(seconds=60)  # 30 s × 2^1
    assert trabajos.espera(10) == timedelta(hours=1)
    almacen.filas[r.id] = replace(fila, intentos=9, proximo_intento_en=AHORA)
    await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "requiere_revision"


async def test_rechazo_definitivo_va_a_revision(mundo: Any) -> None:
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(_reembolso())
    pasarela.falla = ErrorDeProveedor(reintentable=False)
    await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "requiere_revision"


async def test_cae_antes_de_reembolsar_y_se_reenvia_con_la_misma_clave(mundo: Any) -> None:
    """F17: queda en_proceso sin reembolso; a los 2 min vuelve a pendiente y se envia."""
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(_reembolso())
    ctx.fallas.activo = "antes_de_reembolsar"
    with pytest.raises(FallaInyectada):
        await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "en_proceso" and pasarela.llamadas == []
    await trabajos.procesar_reembolsos(ctx)  # menos de 2 min: no se toca
    assert almacen.estado(r) == "en_proceso"
    ctx.reloj.momento += timedelta(seconds=121)
    await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "completado" and pasarela.llamadas == [str(r.id)]


async def test_cae_despues_de_reembolsar_y_no_reembolsa_dos_veces(mundo: Any) -> None:
    """F18: la pasarela ya lo hizo; la consulta lo completa sin volver a pedirlo."""
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(_reembolso())
    ctx.fallas.activo = "despues_de_reembolsar"
    with pytest.raises(FallaInyectada):
        await trabajos.procesar_reembolsos(ctx)
    ctx.reloj.momento += timedelta(seconds=121)
    await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "completado" and pasarela.llamadas == [str(r.id)]
    assert len(pasarela.hechos) == 1


async def test_sin_pasarela_o_caida_al_recuperar(mundo: Any) -> None:
    almacen, pasarela, ctx = mundo
    r = almacen.agregar(replace(_reembolso(), estado="en_proceso", proximo_intento_en=AHORA))
    ctx.reloj.momento += timedelta(seconds=121)
    pasarela.falla = SinRespuesta("consultar_reembolso")
    await trabajos.procesar_reembolsos(ctx)
    assert almacen.estado(r) == "en_proceso"
    assert await trabajos.procesar_reembolsos(SimpleNamespace(extras={})) is False


# --- solicitar_reembolso -------------------------------------------------------------------


class Sesion:
    def __init__(self, previos: int) -> None:
        self.previos = previos
        self.info: dict[str, Any] = {}
        self.insertados: list[dict[str, Any]] = []

    async def execute(self, sql: Any, p: dict[str, Any] | None = None) -> Any:
        texto = " ".join(str(sql).split())
        if texto.startswith("SELECT COALESCE(sum"):
            return SimpleNamespace(scalar_one=lambda: self.previos)
        if texto.startswith("INSERT INTO reembolso ("):
            self.insertados.append(dict(p or {}))
            return SimpleNamespace(scalar_one_or_none=lambda: (p or {})["id"])
        return SimpleNamespace()


@pytest.fixture
def intento(monkeypatch: pytest.MonkeyPatch) -> Any:
    fila = SimpleNamespace(
        id=uuid4(), compra_id=uuid4(), estado="aprobado", monto_centimos=3600, medio="yape",
        pasarela="simulada", referencia_pasarela="car_9",
    )  # fmt: skip

    async def obtener(*_a: Any, **_k: Any) -> Any:
        return fila

    async def nada(*_a: Any, **_k: Any) -> Any:
        return None

    monkeypatch.setattr(repositorio_pagos, "obtener", obtener)
    monkeypatch.setattr(reembolsos, "por_clave", nada)
    monkeypatch.setattr(auditoria, "registrar", nada)
    monkeypatch.setattr(outbox, "publicar", nada)
    return fila


async def test_solicitar_copia_medio_y_cargo_del_intento(intento: Any) -> None:
    sesion = Sesion(previos=0)
    rid = await reembolsos.solicitar_reembolso(
        sesion, intento.id, 1800, "cancelacion_cliente", [uuid4()], "cancelacion:x", AHORA,  # type: ignore[arg-type]
    )  # fmt: skip
    (fila,) = sesion.insertados
    assert rid == fila["id"]
    assert (fila["medio"], fila["ref"], fila["pasarela"], fila["monto"]) == (
        "yape", "car_9", "simulada", 1800,
    )  # fmt: skip


async def test_solicitar_no_supera_el_monto_del_intento(intento: Any) -> None:
    with pytest.raises(reembolsos.ReembolsoExcedido):
        await reembolsos.solicitar_reembolso(
            Sesion(previos=1800), intento.id, 1801, "manual_reclamo", [], "m:1", AHORA,  # type: ignore[arg-type]
        )  # fmt: skip
    intento.estado = "rechazado"
    with pytest.raises(ValueError, match="aprobado"):
        await reembolsos.solicitar_reembolso(Sesion(0), intento.id, 1, "x", [], "k", AHORA)  # type: ignore[arg-type]


async def test_solicitar_dos_veces_devuelve_el_mismo(
    intento: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    existente = SimpleNamespace(id=uuid4())

    async def ya(*_a: Any, **_k: Any) -> Any:
        return existente

    monkeypatch.setattr(reembolsos, "por_clave", ya)
    sesion = Sesion(previos=3600)  # aunque ya no quede saldo: es el mismo pedido
    assert await reembolsos.solicitar_reembolso(sesion, intento.id, 3600, "x", [], "k", AHORA) == (  # type: ignore[arg-type]
        existente.id
    )
    assert sesion.insertados == []
