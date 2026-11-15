"""``/apartados`` sin base de datos: orden de venta, pase y taquilla; dueno del apartado; lo que
queda para despues del ``COMMIT`` (E07 §6, E09 §4.1)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import repositorio, servicio
from kuntur.cuentas.fachada import Usuario
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.errores import ErrorDeNegocio

AHORA = datetime(2026, 11, 19, 15, tzinfo=UTC)
CLIENTE: Any = SimpleNamespace(cuenta_id=uuid4(), es_cliente=True, rol="cliente", sede_id=None)


def _funcion(estado: str = "en_venta", **otros: Any) -> Any:
    return SimpleNamespace(
        id=uuid4(), sede_id=uuid4(), estado=estado, inicia_en=AHORA + timedelta(hours=2),
        preventa_id=None, **otros,
    )  # fmt: skip


@pytest.fixture
def entorno(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    estado: dict[str, Any] = {"funcion": _funcion(), "pase": True, "apartado": None}

    async def obtener(*_: Any) -> Any:
        return estado["funcion"]

    async def exigir_pase(_r: Any, ambito: str, *_: Any) -> None:
        estado["ambito"] = ambito
        if not estado["pase"]:
            raise ErrorDeNegocio("PASE_REQUERIDO")

    async def apartar(
        _s: Any, funcion: Any, ids: Any, titular: Any, ambito: str, ahora: Any
    ) -> Any:
        cambio = inventario.Cambio(ids[0], "apartado", 1)
        return inventario.Resultado(
            {"id": "x"}, funcion.id, [cambio], ahora + timedelta(seconds=480)
        )

    async def apartado_de(*_: Any) -> Any:
        return estado["apartado"]

    async def liberar(*_: Any) -> Any:
        return estado.get("liberados")

    async def vista(_s: Any, ap: Any) -> dict[str, Any]:
        return {"id": str(ap.id)}

    async def valor(*_: Any) -> int:
        return 120

    monkeypatch.setattr(catalogo, "obtener_funcion", obtener)
    monkeypatch.setattr(fila, "exigir_pase", exigir_pase)
    monkeypatch.setattr(inventario, "apartar", apartar)
    monkeypatch.setattr(inventario, "apartado_de", apartado_de)
    monkeypatch.setattr(inventario, "liberar_apartado", liberar)
    monkeypatch.setattr(inventario, "vista_apartado", vista)
    monkeypatch.setattr(parametros, "valor", valor)

    async def sin_compra(*_: Any, **__: Any) -> Any:
        return None

    monkeypatch.setattr(repositorio, "de_apartado", sin_compra)
    return estado


async def _apartar(usuario: Any = CLIENTE) -> Any:
    return await servicio.apartar(None, None, usuario, uuid4(), [uuid4()], AHORA)  # type: ignore[arg-type]


async def _codigo(coro: Any) -> str:
    with pytest.raises(ErrorDeNegocio) as e:
        await coro
    return e.value.codigo


async def test_apartar_deja_el_aviso_y_el_cupo_para_despues(entorno: dict[str, Any]) -> None:
    apartado, posterior = await _apartar()
    assert apartado == {"id": "x"}
    assert posterior.canal == f"funcion:{entorno['funcion'].id}"
    assert posterior.cambios[0]["estado"] == "apartado"
    ambito, cuenta, hasta = posterior.cupo
    assert (ambito, cuenta) == ("general", CLIENTE.cuenta_id)
    assert hasta == AHORA + timedelta(seconds=480 + 120)  # vence_en + pago_gracia_seg


async def test_venta_cerrada_antes_que_el_pase(entorno: dict[str, Any]) -> None:
    entorno["pase"] = False
    assert await _codigo(_apartar()) == "PASE_REQUERIDO"
    for estado, inicio in (("en_curso", -1), ("programada", 2), ("en_venta", -1)):
        entorno["funcion"] = _funcion(estado)
        entorno["funcion"].inicia_en = AHORA + timedelta(hours=inicio)
        assert await _codigo(_apartar()) == "VENTA_CERRADA", estado
    entorno["funcion"] = None
    assert await _codigo(_apartar()) == "NO_ENCONTRADO"


async def test_personal(entorno: dict[str, Any]) -> None:
    def personal(rol: str, sede: Any) -> Usuario:
        return Usuario(uuid4(), uuid4(), "personal", rol, sede, AHORA, False)

    assert await _codigo(_apartar(personal("gerencia_comercial", None))) == "SIN_PERMISO"
    cajero = personal("cajero", entorno["funcion"].sede_id)
    assert await _codigo(_apartar(cajero)) == "TURNO_CAJA_REQUERIDO"


async def test_obtener_y_cancelar(entorno: dict[str, Any]) -> None:
    propio = SimpleNamespace(id=uuid4(), cuenta_id=CLIENTE.cuenta_id, funcion_id=uuid4())
    for ap in (
        None,
        SimpleNamespace(id=uuid4(), cuenta_id=uuid4()),
        SimpleNamespace(id=uuid4(), cuenta_id=None),
    ):
        entorno["apartado"] = ap
        assert await _codigo(servicio.obtener(None, CLIENTE, uuid4())) == "NO_ENCONTRADO"  # type: ignore[arg-type]
    entorno["apartado"] = propio
    assert await servicio.obtener(None, CLIENTE, propio.id) == {"id": str(propio.id)}  # type: ignore[arg-type]
    assert await _codigo(servicio.cancelar(None, CLIENTE, propio.id, AHORA)) == "ESTADO_INVALIDO"  # type: ignore[arg-type]
    entorno["liberados"] = [inventario.Cambio(uuid4(), "libre", 2)]
    posterior = await servicio.cancelar(None, CLIENTE, propio.id, AHORA)  # type: ignore[arg-type]
    assert posterior.canal == f"funcion:{propio.funcion_id}" and posterior.cupo is None
    assert posterior.compra is None
