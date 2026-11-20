"""Derechos del titular sin base de datos (T-048; E07 §3, E10 §7.2, E08 §1.2)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.cuentas import titular
from kuntur.notificaciones import repositorio as repositorio_notificaciones
from kuntur.notificaciones import suscriptores
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.outbox import Evento
from kuntur.principal import crear_app

AHORA = datetime(2026, 11, 20, 12, tzinfo=UTC)


@pytest.fixture
def registros_limpios(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(titular, "_partes", {})
    monkeypatch.setattr(titular, "_impedimentos", {})
    monkeypatch.setattr(titular, "_limpiezas", {})


def test_solo_se_registran_las_partes_de_E07(registros_limpios: None) -> None:
    async def parte(_s: Any, _c: UUID, _a: datetime) -> list[Any]:
        return []

    for nombre in ("compras", "entradas", "reclamos"):
        titular.registrar_parte_datos(nombre, parte)
    with pytest.raises(ValueError, match="E07"):
        titular.registrar_parte_datos("ofertas", parte)


async def test_un_impedimento_corta_el_borrado(registros_limpios: None) -> None:
    vistos: list[str] = []

    def impedimento(nombre: str, impide: bool) -> Any:
        async def fn(_s: Any, _c: UUID, _a: datetime) -> bool:
            vistos.append(nombre)
            return impide

        return fn

    titular.registrar_impedimento_borrado("compras", impedimento("compras", False))
    titular.registrar_impedimento_borrado("entradas", impedimento("entradas", True))
    with pytest.raises(ErrorDeNegocio) as error:
        await titular._impedir(None, uuid4(), AHORA)  # type: ignore[arg-type]
    assert error.value.codigo == "CUENTA_CON_ENTRADAS_VIGENTES"
    assert vistos == ["compras", "entradas"]
    # Registrar otra vez con el mismo nombre reemplaza (varias apps en un proceso de pruebas).
    titular.registrar_impedimento_borrado("entradas", impedimento("entradas", False))
    await titular._impedir(None, uuid4(), AHORA)  # type: ignore[arg-type]


def test_principal_conecta_las_partes_y_las_rutas_son_de_cliente() -> None:
    app = crear_app()
    assert set(titular._partes) == set(titular.PARTES)
    assert set(titular._impedimentos) == {"compras", "entradas"}
    assert set(titular._limpiezas) == {"compras", "notificaciones"}
    rutas = app.openapi()["paths"]
    assert rutas["/api/v1/yo/datos"]["get"]["x-kc-acceso"] == "cliente"
    assert rutas["/api/v1/yo"]["delete"]["x-kc-acceso"] == "cliente"


async def test_el_suscriptor_de_cuenta_eliminada_borra_bandeja_y_correos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    borradas: list[UUID] = []

    async def borrar(_s: Any, cuenta_id: UUID) -> tuple[int, int]:
        borradas.append(cuenta_id)
        return 0, 0

    monkeypatch.setattr(repositorio_notificaciones, "borrar_de_cuenta", borrar)
    cuenta = uuid4()
    ev = Evento(
        id=uuid4(), tipo="cuenta.eliminada", agregado_id=str(cuenta),
        datos={"cuenta_id": str(cuenta)}, traza_id=None, creado_en=AHORA, intentos=0,
    )  # fmt: skip
    await suscriptores.SUSCRIPTORES["cuenta.eliminada"](None, ev)  # type: ignore[arg-type]
    await suscriptores.SUSCRIPTORES["cuenta.eliminada"](None, ev)  # type: ignore[arg-type]
    assert borradas == [cuenta, cuenta]
