"""``intento_pago`` y sus indices unicos en PostgreSQL real (E06 §7, RF-SIS-01, INV-04)."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, Literal

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError

from kuntur.pagos import fachada as pagos
from kuntur.pagos.puertos import ResultadoCargo
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio

AHORA = datetime(2026, 11, 14, 15, 0, tzinfo=UTC)


@pytest.fixture
async def bd(url_bd: str) -> AsyncIterator[BaseDatos]:
    """Desde T-023, ``intento_pago.compra_id`` tiene FK a ``compra`` (duda 85). Estas pruebas miden
    los indices unicos del intento, no la compra: su conexion (superusuario) desactiva los
    disparadores de FK con ``session_replication_role = replica``, solo en esta conexion."""
    base = BaseDatos(url_bd, tamano=12, desborde=4)

    @event.listens_for(base.motor.sync_engine, "connect")
    def _sin_fk(conexion: Any, _registro: Any) -> None:
        cursor = conexion.cursor()
        cursor.execute("SET session_replication_role = replica")
        cursor.close()

    try:
        yield base
    finally:
        async with base.transaccion() as s:
            await s.execute(
                text("DELETE FROM intento_pago WHERE compra_id NOT IN (SELECT id FROM compra)")
            )
        await base.cerrar()


async def _registrar(
    bd: BaseDatos,
    compra: uuid.UUID,
    clave: uuid.UUID,
    token: str = "tok",  # noqa: S107
) -> pagos.IntentoPago:
    async with bd.transaccion() as s:
        return await pagos.registrar_intento(
            s,
            compra_id=compra,
            clave_idempotencia=clave,
            medio="yape",
            token=token,
            pasarela="simulada",
            monto_centimos=3750,
            ahora=AHORA,
        )


def _resultado(estado: str, ref: str | None = "car_1", motivo: str | None = None) -> ResultadoCargo:
    return ResultadoCargo(estado, ref, "x", 3750, motivo, motivo is not None)  # type: ignore[arg-type]


async def test_registrar_y_buscar_por_clave(bd: BaseDatos) -> None:
    compra, clave = uuid.uuid4(), uuid.uuid4()
    intento = await _registrar(bd, compra, clave)
    assert intento.id != clave  # la clave hacia la pasarela es un id nuevo, no la del cliente
    async with bd.transaccion() as s:
        hallado = await pagos.intento_por_clave(s, compra, clave)
        assert hallado == intento
        assert hallado.estado == "en_proceso"
        assert pagos.misma_peticion(hallado, "yape", "tok")
        assert not pagos.misma_peticion(hallado, "yape", "otro")
        assert await pagos.intento_por_clave(s, compra, uuid.uuid4()) is None
        assert await pagos.intento(s, intento.id, para_actualizar=True) == intento
        assert await pagos.intentos_de_compra(s, compra) == [intento]


async def test_misma_clave_es_idempotencia_en_curso_y_la_transaccion_sigue_usable(
    bd: BaseDatos,
) -> None:
    compra, clave = uuid.uuid4(), uuid.uuid4()
    await _registrar(bd, compra, clave)
    async with bd.transaccion() as s:
        with pytest.raises(ErrorDeNegocio) as exc:
            await pagos.registrar_intento(
                s, compra_id=compra, clave_idempotencia=clave, medio="yape", token="tok",
                pasarela="simulada", monto_centimos=3750, ahora=AHORA,
            )  # fmt: skip
        assert exc.value.codigo == "IDEMPOTENCIA_EN_CURSO"
        assert (await s.execute(text("SELECT 1"))).scalar() == 1


async def test_otra_clave_con_un_intento_en_proceso_es_estado_invalido(bd: BaseDatos) -> None:
    compra = uuid.uuid4()
    await _registrar(bd, compra, uuid.uuid4())
    with pytest.raises(ErrorDeNegocio) as exc:
        await _registrar(bd, compra, uuid.uuid4())
    assert exc.value.codigo == "ESTADO_INVALIDO"


async def test_diez_peticiones_simultaneas_con_la_misma_clave_crean_un_intento(
    bd: BaseDatos,
) -> None:
    compra, clave = uuid.uuid4(), uuid.uuid4()

    async def una() -> str:
        try:
            await _registrar(bd, compra, clave)
        except ErrorDeNegocio as exc:
            return exc.codigo
        return "creado"

    resultados = await asyncio.gather(*(una() for _ in range(10)))
    assert sorted(resultados) == ["IDEMPOTENCIA_EN_CURSO"] * 9 + ["creado"]
    async with bd.transaccion() as s:
        assert len(await pagos.intentos_de_compra(s, compra)) == 1


async def test_dos_caminos_a_la_vez_resuelven_una_sola_vez(bd: BaseDatos) -> None:
    """La respuesta y el aviso llegan juntos: solo uno lleva el intento a ``aprobado``."""
    intento = await _registrar(bd, uuid.uuid4(), uuid.uuid4())

    async def resolver(origen: Literal["respuesta", "aviso"]) -> bool:
        async with bd.transaccion() as s:
            return await pagos.aplicar_resultado(
                s, intento.id, _resultado("aprobado"), origen, AHORA
            )

    ganadores = await asyncio.gather(resolver("respuesta"), resolver("aviso"))
    assert sorted(ganadores) == [False, True]
    async with bd.transaccion() as s:
        final = await pagos.intento(s, intento.id)
    assert final is not None
    assert (final.estado, final.referencia_pasarela, final.resuelto_en) == (
        "aprobado",
        "car_1",
        AHORA,
    )
    assert final.resuelto_por in ("respuesta", "aviso")
    assert final.motivo_rechazo is None and final.reintentable is None


async def test_pendiente_guarda_la_referencia_sin_resolver(bd: BaseDatos) -> None:
    intento = await _registrar(bd, uuid.uuid4(), uuid.uuid4())
    async with bd.transaccion() as s:
        assert not await pagos.aplicar_resultado(
            s, intento.id, _resultado("pendiente", "car_p"), "respuesta", AHORA
        )
        assert not await pagos.aplicar_resultado(
            s, intento.id, _resultado("pendiente", None), "respuesta", AHORA
        )
    async with bd.transaccion() as s:
        final = await pagos.intento(s, intento.id)
    assert final is not None and (final.estado, final.referencia_pasarela) == (
        "en_proceso",
        "car_p",
    )


async def test_rechazo_permite_otro_intento_y_nunca_dos_aprobados(bd: BaseDatos) -> None:
    compra = uuid.uuid4()
    primero = await _registrar(bd, compra, uuid.uuid4())
    async with bd.transaccion() as s:
        assert await pagos.aplicar_resultado(
            s,
            primero.id,
            _resultado("rechazado", "car_r", "fondos_insuficientes"),
            "respuesta",
            AHORA,
        )
    async with bd.transaccion() as s:
        r = await pagos.intento(s, primero.id)
    assert r is not None and (r.motivo_rechazo, r.reintentable) == ("fondos_insuficientes", True)

    segundo = await _registrar(bd, compra, uuid.uuid4())
    async with bd.transaccion() as s:
        assert await pagos.aplicar_resultado(
            s, segundo.id, _resultado("aprobado", "car_a"), "aviso", AHORA
        )
    # Un tercero no puede quedar aprobado tambien (intento_pago_aprobado_uq, INV-04).
    tercero = await _registrar(bd, compra, uuid.uuid4())
    with pytest.raises(IntegrityError):
        async with bd.transaccion() as s:
            await pagos.aplicar_resultado(
                s, tercero.id, _resultado("aprobado", "car_b"), "aviso", AHORA
            )
    # Ni dos intentos con la misma referencia de la pasarela.
    with pytest.raises(IntegrityError):
        async with bd.transaccion() as s:
            await pagos.aplicar_resultado(
                s, tercero.id, _resultado("rechazado", "car_a", "x"), "aviso", AHORA
            )
