"""Parametros de negocio con PostgreSQL real (T-006, RF-GER-16)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from kuntur.auditoria.fachada import Actor
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio

GERENTE = Actor(id=uuid.UUID("0193a000-0000-7000-8000-0000000000bb"), rol="gerencia_comercial")
AHORA = datetime(2030, 5, 10, 15, 0, tzinfo=UTC)

# E02 §10
VALORES_E02 = {
    "apartado_duracion_seg": 480,
    "pago_gracia_seg": 120,
    "pago_max_intentos": 3,
    "max_asientos_por_compra": 10,
    "preventa_max_asientos_por_cuenta": 6,
    "publicidad_min": 15,
    "limpieza_min": 20,
    "taquilla_venta_hasta_min": 20,
    "cambio_precio_umbral_aprobacion_pct": 30,
    "cortesia_cupo_pct": 5,
    "cortesia_umbral_masiva": 20,
    "boleta_monto_dni_centimos": 70000,
    "yape_max_cargo_centimos": 200000,
    "reembolso_plazo_min": 120,
    "cancelacion_plazo_eleccion_h": 48,
    "reventa_comision_pct": 10,
    "reventa_max_ofertas_por_funcion": 4,
    "ingreso_abre_min_antes": 30,
    "ingreso_cierra_min_despues": 30,
    "aforo_alerta_pct": 90,
    "pase_duracion_seg": 600,
    "fila_max_activos": 2000,
    "fila_ritmo_general_por_min": 500,
    "fila_sondeo_seg": 6,
    "acceso_max_intentos": 5,
    "acceso_bloqueo_min": 15,
    "pago_rechazos_para_bloqueo": 3,
    "pago_bloqueo_min": 30,
    "antifraude_max_compras_hora": 5,
    "limite_cuenta_por_seg": 5,
    "reclamo_plazo_dias_habiles": 15,
    "cuenta_inactividad_dias": 1095,
}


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


async def test_establecer_cambia_al_instante_y_se_audita(app: BaseDatos) -> None:
    async with app.transaccion() as s:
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
