"""Suscriptor de ``aforo.umbral_alcanzado`` (T-032; E08 §1.2, §3.2; RN-38)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.cuentas import fachada as cuentas
from kuntur.notificaciones import servicio, suscriptores
from kuntur.plataforma import bd
from kuntur.plataforma.outbox import Evento

AHORA = datetime(2026, 11, 19, 12, tzinfo=UTC)
SEDE, FUNCION = uuid4(), uuid4()
SUP1, SUP2 = uuid4(), uuid4()


class Vivo:
    def __init__(self) -> None:
        self.publicados: list[tuple[str, str, dict[str, Any]]] = []

    async def publicar(self, canal: str, tipo: str, datos: dict[str, Any]) -> None:
        self.publicados.append((canal, tipo, datos))


class Sesion:
    """Lo minimo de ``AsyncSession`` que usa ``bd.al_confirmar``."""

    def __init__(self) -> None:
        self.info: dict[str, Any] = {}

    async def confirmar(self) -> None:
        await bd._ejecutar_posteriores(self)  # type: ignore[arg-type]


@pytest.fixture
def entorno(monkeypatch: pytest.MonkeyPatch) -> tuple[Vivo, list[tuple[UUID, str]], set[str]]:
    vivo, avisos, claves = Vivo(), [], set()

    async def con_rol(_s: Any, rol: str, sede_id: UUID | None = None) -> list[UUID]:
        assert rol == "supervisor_sede" and sede_id == SEDE
        return [SUP1, SUP2]

    async def notificar(_s: Any, cuenta: UUID, tipo: str, _t: str, cuerpo: str, _d: Any,
                        clave: str, _a: datetime) -> bool:  # fmt: skip
        if clave in claves:
            return False
        claves.add(clave)
        avisos.append((cuenta, cuerpo))
        assert tipo == "aforo.umbral_alcanzado"
        return True

    monkeypatch.setattr(cuentas, "cuentas_con_rol", con_rol)
    monkeypatch.setattr(servicio, "notificar", notificar)
    monkeypatch.setattr(servicio.config(), "vivo", vivo)
    return vivo, avisos, claves


def _evento() -> Evento:
    datos = {"funcion_id": str(FUNCION), "sede_id": str(SEDE), "dentro": 54, "capacidad": 60,
             "sala_numero": 9}  # fmt: skip
    return Evento(uuid4(), "aforo.umbral_alcanzado", str(FUNCION), datos, None, AHORA, 0)


async def test_bandeja_a_los_supervisores_y_alerta_tras_el_commit(entorno: Any) -> None:
    vivo, avisos, _ = entorno
    sesion, ev = Sesion(), _evento()
    await suscriptores.aforo_umbral(sesion, ev)  # type: ignore[arg-type]
    assert [c for c, _ in avisos] == [SUP1, SUP2]
    assert "54 de 60" in avisos[0][1] and "sala 9" in avisos[0][1]
    assert vivo.publicados == [], "la alerta en vivo sale despues del COMMIT"
    await sesion.confirmar()
    assert vivo.publicados == [
        (f"aforo:{SEDE}", "aforo.alerta",
         {"funcion_id": str(FUNCION), "sala_numero": 9, "dentro": 54, "capacidad": 60,
          "porcentaje": 90}),
    ]  # fmt: skip


async def test_la_segunda_entrega_no_repite_ni_bandeja_ni_alerta(entorno: Any) -> None:
    vivo, avisos, _ = entorno
    ev = _evento()
    for _ in range(2):
        sesion = Sesion()
        await suscriptores.aforo_umbral(sesion, ev)  # type: ignore[arg-type]
        await sesion.confirmar()
    assert len(avisos) == 2 and len(vivo.publicados) == 1
