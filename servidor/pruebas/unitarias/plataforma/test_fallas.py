"""Puntos de falla (E09 §5.6)."""

import time

import pytest

from kuntur.plataforma.fallas import (
    CLAVE_FALLAS,
    Falla,
    FallaInyectada,
    PuntosDeFalla,
    interpretar_accion,
    interpretar_variable,
)


class AlmacenFalso:
    def __init__(self, valores: dict[str, str] | None = None, roto: bool = False) -> None:
        self.valores = dict(valores or {})
        self.roto = roto

    async def hget(self, name: str, key: str, /) -> bytes | None:
        if self.roto:
            raise ConnectionError
        assert name == CLAVE_FALLAS
        v = self.valores.get(key)
        return v.encode() if v is not None else None

    async def hdel(self, name: str, *keys: str) -> int:
        return sum(1 for k in keys if self.valores.pop(k, None) is not None)


def test_interpretar_variable() -> None:
    fallas = interpretar_variable("despues_de_cobrar:matar, durante_emision:abortar:una_vez")
    assert fallas == {
        "despues_de_cobrar": Falla("matar"),
        "durante_emision": Falla("abortar", una_vez=True),
    }
    assert interpretar_variable("") == {}
    assert interpretar_accion("demorar:250") == Falla("demorar", demora_ms=250)


@pytest.mark.parametrize(
    "texto", ["no_existe:matar", "despues_de_cobrar:explotar", "antes_de_cobrar:demorar:x"]
)
def test_variable_invalida(texto: str) -> None:
    with pytest.raises(ValueError):
        interpretar_variable(texto)


async def test_inactivo_no_hace_nada() -> None:
    await PuntosDeFalla(habilitado=True).punto("antes_de_cobrar")


async def test_nombre_desconocido_es_error_de_programacion() -> None:
    with pytest.raises(ValueError):
        await PuntosDeFalla(habilitado=False).punto("antes_de_pagar")


async def test_abortar_y_matar_desde_variable() -> None:
    salidas: list[int] = []
    p = PuntosDeFalla(
        habilitado=True,
        variable="antes_de_cobrar:abortar,despues_de_cobrar:matar",
        salir=lambda: salidas.append(1),
    )
    with pytest.raises(FallaInyectada):
        await p.punto("antes_de_cobrar")
    with pytest.raises(FallaInyectada):
        await p.punto("antes_de_cobrar")  # sin una_vez, siempre
    await p.punto("despues_de_cobrar")
    assert salidas == [1]


async def test_una_vez_desde_variable() -> None:
    p = PuntosDeFalla(habilitado=True, variable="durante_emision:abortar:una_vez")
    with pytest.raises(FallaInyectada):
        await p.punto("durante_emision")
    await p.punto("durante_emision")


async def test_demorar() -> None:
    p = PuntosDeFalla(habilitado=True, variable="despues_de_emitir:demorar:120")
    inicio = time.perf_counter()
    await p.punto("despues_de_emitir")
    assert time.perf_counter() - inicio >= 0.1


async def test_en_demo_ni_la_variable_ni_redis_cuentan() -> None:
    almacen = AlmacenFalso({"antes_de_cobrar": "abortar"})
    p = PuntosDeFalla(habilitado=False, variable="antes_de_cobrar:abortar", almacen=almacen)
    await p.punto("antes_de_cobrar")


async def test_redis_en_caliente_y_una_vez_compartido() -> None:
    almacen = AlmacenFalso({"outbox_antes_de_marcar": "abortar:una_vez"})
    replica_a = PuntosDeFalla(habilitado=True, almacen=almacen)
    replica_b = PuntosDeFalla(habilitado=True, almacen=almacen)
    with pytest.raises(FallaInyectada):
        await replica_a.punto("outbox_antes_de_marcar")
    # La otra replica ya no la ve: "una vez" es para todo el sistema.
    await replica_b.punto("outbox_antes_de_marcar")
    await replica_a.punto("outbox_antes_de_marcar")


async def test_redis_caido_no_inyecta() -> None:
    p = PuntosDeFalla(habilitado=True, almacen=AlmacenFalso(roto=True))
    await p.punto("antes_de_cobrar")
