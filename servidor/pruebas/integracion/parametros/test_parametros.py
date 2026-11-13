"""Parametros de negocio con PostgreSQL real (T-006, RF-GER-16)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor
from kuntur.parametros import fachada as parametros
from kuntur.parametros.dominio import VALORES_E02
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio

GERENTE = Actor(id=uuid.UUID("0193a000-0000-7000-8000-0000000000bb"), rol="gerencia_comercial")
AHORA = datetime(2030, 5, 10, 15, 0, tzinfo=UTC)


@pytest.fixture
async def app(url_bd: str, url_bd_app: str) -> AsyncIterator[BaseDatos]:
    admin = BaseDatos(url_bd)
    base = BaseDatos(url_bd_app)
    yield base
    # Deja los valores de E02 para la siguiente prueba.
    async with admin.transaccion() as s:
        for clave, valor in VALORES_E02.items():
            await s.execute(
                text("UPDATE parametro SET valor = to_jsonb(CAST(:v AS int)) WHERE clave = :c"),
                {"c": clave, "v": valor},
            )
    parametros.olvidar_cache()
    await admin.cerrar()
    await base.cerrar()


async def test_semilla_con_los_valores_de_E02(app: BaseDatos) -> None:
    async with app.transaccion() as s:
        lista = await parametros.listar(s)
        assert {p.clave: p.valor for p in lista} == VALORES_E02
        assert all(p.descripcion for p in lista)
        assert await parametros.valor(s, "apartado_duracion_seg") == 480
        with pytest.raises(KeyError):
            await parametros.valor(s, "no_existe")


async def crear_cuenta(s: AsyncSession, actor: Actor) -> None:
    """``parametro.actualizado_por`` referencia a ``cuenta`` (desde la migracion 0003)."""
    await s.execute(
        text(
            "INSERT INTO cuenta (id, tipo, correo, nombre, creado_en) "
            "VALUES (:id, 'personal', :correo, 'Gerente', :ahora) ON CONFLICT DO NOTHING"
        ),
        {"id": actor.id, "correo": f"{actor.id}@prueba.kuntur", "ahora": AHORA},
    )


async def test_establecer_cambia_al_instante_y_se_audita(app: BaseDatos) -> None:
    async with app.transaccion() as s:
        await crear_cuenta(s, GERENTE)
        assert await parametros.valor(s, "apartado_duracion_seg") == 480  # llena la cache
        p = await parametros.establecer(s, "apartado_duracion_seg", 120, GERENTE, ahora=AHORA)
        assert p.valor == 120
    async with app.transaccion() as s:
        assert await parametros.valor(s, "apartado_duracion_seg") == 120
        fila = (
            await s.execute(
                text(
                    "SELECT actor_id, actor_rol, accion, entidad, entidad_id, datos FROM auditoria "
                    "WHERE entidad_id = 'apartado_duracion_seg' ORDER BY seq DESC LIMIT 1"
                )
            )
        ).one()
        actualizado = (
            await s.execute(
                text(
                    "SELECT actualizado_por, actualizado_en FROM parametro "
                    "WHERE clave = 'apartado_duracion_seg'"
                )
            )
        ).one()
    assert (fila.actor_id, fila.actor_rol, fila.accion, fila.entidad) == (
        GERENTE.id,
        "gerencia_comercial",
        "parametro.modificado",
        "parametro",
    )
    assert fila.datos == {"clave": "apartado_duracion_seg", "antes": 480, "despues": 120}
    assert (actualizado.actualizado_por, actualizado.actualizado_en) == (GERENTE.id, AHORA)


async def test_otro_proceso_lo_ve_cuando_vence_la_cache(app: BaseDatos, url_bd: str) -> None:
    async with app.transaccion() as s:
        assert await parametros.valor(s, "pase_duracion_seg") == 600
    # Otro proceso cambia el valor: este lo vera al vencer su cache (sin reiniciar nada).
    admin = BaseDatos(url_bd)
    async with admin.transaccion() as s:
        await s.execute(
            text("UPDATE parametro SET valor = '300' WHERE clave = 'pase_duracion_seg'")
        )
    await admin.cerrar()
    async with app.transaccion() as s:
        assert await parametros.valor(s, "pase_duracion_seg") == 600  # aun en cache
        parametros.olvidar_cache()  # equivale a esperar CACHE_SEG
        assert await parametros.valor(s, "pase_duracion_seg") == 300


@pytest.mark.parametrize(
    ("clave", "valor"),
    [
        ("max_asientos_por_compra", 0),  # CA-RF-GER-16-2
        ("aforo_alerta_pct", 101),
        ("apartado_duracion_seg", "120"),
        ("apartado_duracion_seg", 120.5),
        ("apartado_duracion_seg", True),
    ],
)
async def test_valor_invalido_es_validacion_y_no_cambia_nada(
    app: BaseDatos, clave: str, valor: object
) -> None:
    with pytest.raises(ErrorDeNegocio) as exc:
        async with app.transaccion() as s:
            await parametros.establecer(s, clave, valor, GERENTE, ahora=AHORA)
    assert exc.value.codigo == "VALIDACION"
    assert exc.value.datos["errores"][0]["campo"] == "valor"
    async with app.transaccion() as s:
        assert await parametros.valor(s, clave) == VALORES_E02[clave]


async def test_clave_desconocida_es_no_encontrado(app: BaseDatos) -> None:
    with pytest.raises(ErrorDeNegocio) as exc:
        async with app.transaccion() as s:
            await parametros.establecer(s, "no_existe", 1, GERENTE, ahora=AHORA)
    assert exc.value.codigo == "NO_ENCONTRADO"
