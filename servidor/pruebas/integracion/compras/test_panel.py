"""Panel de gerencia con PostgreSQL, Redis y el simulador reales (T-050; E07 §14, RF-GER-12).
Caja blanca: cada parte se cruza con la base."""

import uuid
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text

from kuntur.plataforma.reloj import ZONA_LIMA
from kuntur.pronostico import dominio as pron_dominio
from pruebas.integracion.compras.test_compras import _compra, _pagar, _sin_violaciones
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

GER = "gerente1@prueba.kuntur"
PARTES = {
    "ventas_por_dia",
    "ocupacion_por_sede",
    "por_medio_de_pago",
    "por_tipo_entrada",
    "pronostico_vs_real",
}


async def _filas(sistema: Sistema, sql: str, **p: Any) -> list[Any]:
    async with sistema.bd.transaccion() as s:
        return list(await s.execute(text(sql), p))


async def _panel(ger: Navegador, **params: str) -> dict[str, Any]:
    r = await ger.get("/admin/panel", params=params)
    assert r.status_code == 200, r.text
    cuerpo: dict[str, Any] = r.json()
    assert set(cuerpo) == PARTES
    return cuerpo


def _ahora(sistema: Sistema) -> datetime:
    ahora: datetime = sistema.app.state.reloj.ahora()
    return ahora


async def test_ventas_medios_y_tipos_cuadran_con_las_compras_completadas(
    sistema: Sistema, simulador: Simulador
) -> None:
    semilla = await sistema.semilla()
    lol = semilla["sedes"]["LOL"]
    n, c = await _compra(sistema, "panel.uno@prueba.kuntur", ["E-1", "E-2"])
    r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    assert r.json()["estado"] == "completada", r.text
    total = r.json()["total"]
    # Una compra iniciada y sin pagar no es una venta.
    await _compra(sistema, "panel.dos@prueba.kuntur", ["A-1", "A-2"])
    ger = await sistema.personal(GER)
    hoy = _ahora(sistema).astimezone(ZONA_LIMA).date().isoformat()

    p = await _panel(ger, desde=hoy, hasta=hoy, sede_id=lol)
    assert p["ventas_por_dia"] == [{"fecha": hoy, "compras": 1, "entradas": 2, "total": total}]
    assert p["por_medio_de_pago"] == [{"medio": "tarjeta", "compras": 1, "total": total}]
    assert p["por_tipo_entrada"] == [{"tipo_entrada": "adulto", "entradas": 2, "total": total}]
    # Otra sede no tiene esas ventas; un rango que no incluye hoy, tampoco.
    otra = await _panel(ger, desde=hoy, hasta=hoy, sede_id=semilla["sedes"]["AQP"])
    assert otra["ventas_por_dia"] == otra["por_medio_de_pago"] == otra["por_tipo_entrada"] == []
    ayer = (_ahora(sistema).astimezone(ZONA_LIMA).date() - timedelta(days=1)).isoformat()
    assert (await _panel(ger, desde=ayer, hasta=ayer))["ventas_por_dia"] == []
    await _sin_violaciones(sistema)


async def test_ocupacion_por_sede_son_los_vendidos_entre_la_capacidad(
    sistema: Sistema, simulador: Simulador
) -> None:
    semilla = await sistema.semilla()
    fn = semilla["funciones"]["fn_normal"]
    n, c = await _compra(sistema, "panel.ocu@prueba.kuntur", ["E-1", "E-2"])
    assert (await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))).status_code == 200
    await _compra(sistema, "panel.ocu2@prueba.kuntur", ["A-1", "A-2"])  # apartados: no cuentan
    (inicio,) = await _filas(sistema, "SELECT inicia_en FROM funcion WHERE id = :f", f=UUID(fn))
    dia = inicio.inicia_en.astimezone(ZONA_LIMA).date()
    desde = datetime.combine(dia, datetime.min.time(), ZONA_LIMA)
    ger = await sistema.personal(GER)

    p = await _panel(ger, desde=dia.isoformat(), hasta=dia.isoformat())
    verdad = await _filas(
        sistema,
        "SELECT d.codigo, count(DISTINCT f.id) AS funciones, "
        "(SELECT sum(g.capacidad) FROM funcion g WHERE g.sede_id = d.id "
        " AND g.estado <> 'cancelada' AND g.inicia_en >= :d AND g.inicia_en < :h) AS capacidad, "
        "count(af.*) FILTER (WHERE af.estado = 'vendido') AS vendidas "
        "FROM funcion f JOIN sede d ON d.id = f.sede_id "
        "LEFT JOIN asiento_funcion af ON af.funcion_id = f.id "
        "WHERE f.estado <> 'cancelada' AND f.inicia_en >= :d AND f.inicia_en < :h "
        "GROUP BY d.id, d.codigo ORDER BY d.codigo",
        d=desde,
        h=desde + timedelta(days=1),
    )
    obtenido = [
        (o["sede_codigo"], o["funciones"], o["capacidad"], o["vendidas"])
        for o in p["ocupacion_por_sede"]
    ]
    assert obtenido == [(v.codigo, v.funciones, v.capacidad, v.vendidas) for v in verdad]
    fila = next(o for o in p["ocupacion_por_sede"] if o["sede_codigo"] == "LOL")
    assert fila["vendidas"] >= 2
    assert fila["ocupacion"] == f"{fila['vendidas'] / fila['capacidad']:.3f}"


async def test_pronostico_vs_real_usa_la_ultima_corrida_completada_de_la_semana(
    sistema: Sistema,
) -> None:
    lol = (await sistema.semilla())["sedes"]["LOL"]
    semana = pron_dominio.semana_siguiente(_ahora(sistema))
    ger = await sistema.personal(GER)
    rango = {"desde": semana.isoformat(), "hasta": (semana + timedelta(days=6)).isoformat()}

    p = await _panel(ger, **rango, sede_id=lol)
    (corrida,) = await _filas(sistema, "SELECT * FROM corrida_pronostico")
    parte = p["pronostico_vs_real"]
    assert [c["id"] for c in parte["corridas"]] == [str(corrida.id)]
    assert parte["corridas"][0]["supera_linea_base"] is True
    de_lol = await _filas(
        sistema,
        "SELECT pf.funcion_id, pf.entradas_esperadas FROM pronostico_funcion pf "
        "JOIN funcion f ON f.id = pf.funcion_id WHERE f.sede_id = :s",
        s=UUID(lol),
    )
    assert de_lol
    esperadas = {str(f.funcion_id): str(f.entradas_esperadas) for f in de_lol}
    assert {i["funcion_id"]: i["entradas_esperadas"] for i in parte["items"]} == esperadas
    assert all(i["entradas_vendidas"] == 0 for i in parte["items"])
    # Lo que muestra la ruta de pronostico es lo mismo.
    r = await ger.get(
        "/admin/pronosticos/funciones", params={"semana_inicio": semana.isoformat(), "sede_id": lol}
    )
    assert {i["funcion_id"] for i in r.json()["items"]} == set(esperadas)

    # Una corrida posterior de la misma semana que no supera la linea base: el panel la muestra
    # (E09 §15.3 paso 4) con solo las funciones que pronostico.
    una = parte["items"][0]["funcion_id"]
    nueva = uuid.uuid4()
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text(
                "INSERT INTO corrida_pronostico (id, semana_inicio, ejecutada_en, estado, modelo, "
                "metricas, supera_linea_base) VALUES (:id, :s, :e, 'completada', 'm', '{}', false)"
            ),
            {"id": nueva, "s": semana, "e": corrida.ejecutada_en + timedelta(minutes=1)},
        )
        await s.execute(
            text(
                "INSERT INTO pronostico_funcion VALUES (:c, :f, 12.5, 0.083)",
            ),
            {"c": nueva, "f": UUID(una)},
        )
    parte = (await _panel(ger, **rango, sede_id=lol))["pronostico_vs_real"]
    assert [(c["id"], c["supera_linea_base"]) for c in parte["corridas"]] == [(str(nueva), False)]
    assert [(i["funcion_id"], i["entradas_esperadas"]) for i in parte["items"]] == [(una, "12.5")]
    assert parte["items"][0]["supera_linea_base"] is False


async def test_permiso_rango_y_sin_filtros(sistema: Sistema) -> None:
    ger = await sistema.personal(GER)
    assert set((await ger.get("/admin/panel")).json()) == PARTES
    r = await ger.get("/admin/panel", params={"desde": "2026-12-02", "hasta": "2026-12-01"})
    assert r.json()["codigo"] == "VALIDACION", r.text
    fin = await sistema.personal("finanzas@prueba.kuntur")
    assert (await fin.get("/admin/panel")).json()["codigo"] == "SIN_PERMISO"
    assert (await sistema.http.get("/api/v1/admin/panel")).json()["codigo"] == "NO_AUTENTICADO"


async def test_una_funcion_cancelada_no_cuenta_en_la_ocupacion_pero_su_venta_si(
    sistema: Sistema, simulador: Simulador
) -> None:
    semilla = await sistema.semilla()
    fn = semilla["funciones"]["fn_normal"]
    n, c = await _compra(sistema, "panel.cancel@prueba.kuntur", ["E-1", "E-2"])
    total = (await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))).json()["total"]
    (f,) = await _filas(
        sistema, "SELECT inicia_en, capacidad FROM funcion WHERE id = :f", f=UUID(fn)
    )
    dia = f.inicia_en.astimezone(ZONA_LIMA).date().isoformat()
    hoy = _ahora(sistema).astimezone(ZONA_LIMA).date().isoformat()
    ger = await sistema.personal(GER)

    def lol(p: dict[str, Any]) -> dict[str, Any]:
        return next(o for o in p["ocupacion_por_sede"] if o["sede_codigo"] == "LOL")

    antes = lol(await _panel(ger, desde=dia, hasta=dia))
    # Caja blanca: solo el estado; la cancelacion de verdad (reembolsos) es de T-040.
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text("UPDATE funcion SET estado = 'cancelada', cancelada_en = :a WHERE id = :f"),
            {"a": _ahora(sistema), "f": UUID(fn)},
        )
    despues = lol(await _panel(ger, desde=dia, hasta=dia))
    assert despues["funciones"] == antes["funciones"] - 1
    assert despues["capacidad"] == antes["capacidad"] - f.capacidad
    assert despues["vendidas"] == antes["vendidas"] - 2
    # La venta ya ocurrio: sigue en las ventas del dia en que se hizo (como ventas.csv).
    p = await _panel(ger, desde=hoy, hasta=hoy, sede_id=semilla["sedes"]["LOL"])
    assert p["ventas_por_dia"] == [{"fecha": hoy, "compras": 1, "entradas": 2, "total": total}]
