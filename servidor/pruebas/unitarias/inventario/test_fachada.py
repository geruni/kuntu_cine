"""Fachada de inventario sin base de datos: alta de ``asiento_funcion`` y ocupacion (E09 §2.1)."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from kuntur.inventario import fachada, repositorio


async def test_ocupaciones(monkeypatch: pytest.MonkeyPatch) -> None:
    a, b, c = uuid4(), uuid4(), uuid4()

    async def conteos(_s: Any, ids: list[Any]) -> list[Any]:
        assert ids == [a, b, c]
        return [
            SimpleNamespace(funcion_id=a, total=150, ocupados=120, bloqueados=0),
            SimpleNamespace(funcion_id=b, total=150, ocupados=10, bloqueados=50),
            SimpleNamespace(funcion_id=c, total=60, ocupados=0, bloqueados=60),
        ]

    monkeypatch.setattr(repositorio, "conteos", conteos)
    assert await fachada.ocupaciones(None, [a, b, c]) == {  # type: ignore[arg-type]
        a: Decimal("0.8"),
        b: Decimal("0.1"),
        c: Decimal(1),
    }


async def test_crear_asientos_de_funciones(monkeypatch: pytest.MonkeyPatch) -> None:
    llamadas: list[Any] = []

    async def insertar(_s: Any, funciones: Any, asientos: Any, ahora: Any) -> None:
        llamadas.append((list(funciones), list(asientos), ahora))

    monkeypatch.setattr(repositorio, "insertar_libres", insertar)
    f1, f2, x, y = uuid4(), uuid4(), uuid4(), uuid4()
    ahora = datetime(2026, 11, 13, tzinfo=UTC)
    creadas = [
        SimpleNamespace(funcion_id=f1, asiento_ids=[x, y]),
        SimpleNamespace(funcion_id=f2, asiento_ids=[x]),
    ]
    await fachada.crear_asientos_de_funciones(None, creadas, ahora)  # type: ignore[arg-type]
    assert llamadas == [([f1, f1, f2], [x, y, x], ahora)]
