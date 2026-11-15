"""Suscriptores de comprobantes sobre un repositorio en memoria (E09 §17.1; F19; duda 119)."""

import base64
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.comprobantes import repositorio, servicio
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.outbox import Evento

SESION: Any = None
AHORA = datetime(2026, 11, 19, 12, tzinfo=UTC)


class Memoria:
    def __init__(self) -> None:
        self.filas: dict[UUID, SimpleNamespace] = {}

    async def insertar(self, _: Any, fila: dict[str, Any]) -> UUID | None:
        if any(f.clave_idempotencia == fila["clave_idempotencia"] for f in self.filas.values()):
            return None
        self.filas[fila["id"]] = SimpleNamespace(
            **fila, estado="pendiente", serie=None, numero=None, emitido_en=None
        )
        return UUID(str(fila["id"]))

    async def por_clave(self, _: Any, clave: str) -> Any:
        return next((f for f in self.filas.values() if f.clave_idempotencia == clave), None)

    async def obtener(self, _: Any, cid: UUID) -> Any:
        return self.filas.get(cid)

    async def de_compra(self, _: Any, compra_id: UUID) -> list[Any]:
        return [f for f in self.filas.values() if f.compra_id == compra_id]


@pytest.fixture
def mem(monkeypatch: pytest.MonkeyPatch) -> Memoria:
    m = Memoria()
    for nombre in ("insertar", "por_clave", "obtener", "de_compra"):
        monkeypatch.setattr(repositorio, nombre, getattr(m, nombre))
    return m


def _configurar(ventas: dict[UUID, servicio.DatosVenta]) -> Cifrador:
    cifrador = Cifrador(base64.b64decode(base64.b64encode(b"k" * 32)))

    async def fuente(_: Any, compra_id: UUID) -> servicio.DatosVenta | None:
        return ventas.get(compra_id)

    async def dueno(_: Any, compra_id: UUID) -> tuple[bool, UUID | None]:
        return compra_id in ventas, None

    servicio.configurar(cifrador, fuente, dueno)
    return cifrador


def _venta(compra_id: UUID, **kw: Any) -> servicio.DatosVenta:
    return servicio.DatosVenta(
        compra_id=compra_id, tipo=kw.pop("tipo", "boleta"), total_centimos=3600,
        lineas=[{"descripcion": "Entrada adulto", "cantidad": 2, "precio_centimos": 1800}],
        **kw,
    )  # fmt: skip


def _evento(tipo: str, **datos: Any) -> Evento:
    return Evento(uuid4(), tipo, "x", datos, None, AHORA, 0)


async def test_compra_completada_dos_veces_crea_una_boleta(mem: Memoria) -> None:
    compra = uuid4()
    _configurar({compra: _venta(compra)})
    ev = _evento("compra.completada", compra_id=str(compra))
    await servicio.al_completar_compra(SESION, ev)
    await servicio.al_completar_compra(SESION, ev)
    (boleta,) = mem.filas.values()
    assert (boleta.tipo, boleta.total_centimos, boleta.base_imponible_centimos) == (
        "boleta", 3600, 3051,
    )  # fmt: skip
    assert boleta.clave_idempotencia == f"compra:{compra}" and boleta.proximo_intento_en == AHORA


async def test_factura_guarda_el_ruc_cifrado_con_su_propio_aad(mem: Memoria) -> None:
    compra = uuid4()
    cifrador = _configurar({compra: _venta(compra, tipo="factura", receptor_doc_tipo="ruc",
                                           receptor_doc_numero="20100070970",
                                           receptor_nombre="X S.A.C.")})  # fmt: skip
    await servicio.al_completar_compra(SESION, _evento("compra.completada", compra_id=str(compra)))
    (f,) = mem.filas.values()
    assert b"20100070970" not in f.receptor_doc_cifrado
    assert cifrador.descifrar(f.receptor_doc_cifrado, "comprobante.receptor_doc_cifrado") == (
        "20100070970"
    )
    assert servicio.vista(f, {})["receptor"]["doc_numero_enmascarado"] == "********970"


async def test_pago_sin_compra_no_tiene_nota(mem: Memoria) -> None:
    _configurar({})
    await servicio.al_completar_reembolso(
        SESION, _evento("reembolso.completado", reembolso_id=str(uuid4()), compra_id=None,
                      motivo="pago_sin_compra", monto_centimos=500),
    )  # fmt: skip
    assert mem.filas == {}


async def test_compra_cobrada_que_nunca_se_completo_tiene_boleta_y_nota(mem: Memoria) -> None:
    """Duda 119 (V02 CA-RF-CLI-08-2): ``falla_post_cobro`` cobro y devolvio todo."""
    compra = uuid4()
    _configurar({compra: _venta(compra)})
    await servicio.al_completar_reembolso(
        SESION, _evento("reembolso.completado", reembolso_id=str(uuid4()), compra_id=str(compra),
                      motivo="falla_post_cobro", monto_centimos=3600),
    )  # fmt: skip
    assert sorted(f.tipo for f in mem.filas.values()) == ["boleta", "nota_credito"]


async def test_reembolso_de_una_compra_que_no_existe_no_crea_nada(mem: Memoria) -> None:
    _configurar({})
    await servicio.al_completar_reembolso(
        SESION, _evento("reembolso.completado", reembolso_id=str(uuid4()), compra_id=str(uuid4()),
                      motivo="cancelacion_cliente", monto_centimos=3600),
    )  # fmt: skip
    assert mem.filas == {}


async def test_reembolso_antes_que_la_boleta_crea_las_dos_y_una_sola_vez(mem: Memoria) -> None:
    compra, reembolso = uuid4(), uuid4()
    _configurar({compra: _venta(compra)})
    ev = _evento("reembolso.completado", reembolso_id=str(reembolso), compra_id=str(compra),
                 motivo="cancelacion_cliente", monto_centimos=1800)  # fmt: skip
    await servicio.al_completar_reembolso(SESION, ev)
    await servicio.al_completar_reembolso(SESION, ev)
    await servicio.al_completar_compra(SESION, _evento("compra.completada", compra_id=str(compra)))
    boleta, nota = sorted(mem.filas.values(), key=lambda f: f.tipo)
    assert (boleta.tipo, nota.tipo) == ("boleta", "nota_credito")
    assert nota.comprobante_afectado_id == boleta.id and nota.reembolso_id == reembolso
    assert (nota.total_centimos, nota.base_imponible_centimos, nota.igv_centimos) == (
        1800,
        1525,
        275,
    )
    assert nota.clave_idempotencia == f"reembolso:{reembolso}"
