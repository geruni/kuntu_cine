"""Panel de gerencia (RF-GER-12, E07 §14, CU-36). Solo lectura, por las fachadas de cada modulo.

Todo se agrega en SQL dentro de cada modulo: aqui solo llegan totales por dia, por tipo, por medio
y por funcion, nunca filas de asientos ni de compras sueltas. Lo que E07 no fija (duda 99 de la
verificadora; dudas 346 a 350):

- ``desde``/``hasta`` son dias de Lima, los dos incluidos (como los CSV de T-046). Filtran la
  fecha del **hecho** de cada parte: la venta (``completada_en``) en ``ventas_por_dia``,
  ``por_medio_de_pago`` y ``por_tipo_entrada``; el inicio de la funcion en ``ocupacion_por_sede``
  y ``pronostico_vs_real``. Sin ``desde`` o sin ``hasta``, ese extremo no limita.
- ``sede_id`` es la sede de la funcion, leida de la base.
- Una venta es una compra que llego a ``completada``, aunque luego se reembolsara: las mismas filas
  que ``ventas.csv``, para que el panel y el reporte cuadren.
- Ocupacion = asientos ``vendido`` / capacidad de las funciones no canceladas del rango, sin los
  apartados (lo conservador: un apartado aun no es una venta), como fraccion de 3 decimales.
- ``pronostico_vs_real`` compara **entradas**: las esperadas de la ultima corrida completada de la
  semana de cada funcion (la que muestra ``GET /admin/pronosticos/funciones``, la supere o no la
  linea base, E09 §15.3 paso 4) frente a los asientos vendidos.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import fachada as compras
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.reloj import en_lima
from kuntur.pronostico import fachada as pronostico
from kuntur.reportes.dominio import fraccion


def _ventas_por_dia(filas: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "fecha": f.fecha.isoformat(),
            "compras": int(f.compras),
            "entradas": int(f.entradas),
            "total": a_texto(int(f.total_centimos)),
        }
        for f in filas
    ]


def _ocupacion_por_sede(funciones: list[Any], vendidos: dict[UUID, int]) -> list[dict[str, Any]]:
    sedes: dict[UUID, dict[str, Any]] = {}
    for f in funciones:
        s = sedes.setdefault(
            f.sede_id,
            {"sede_codigo": f.sede_codigo, "funciones": 0, "capacidad": 0, "vendidas": 0},
        )
        s["funciones"] += 1
        s["capacidad"] += int(f.capacidad)
        s["vendidas"] += vendidos.get(f.id, 0)
    return [
        {
            "sede_id": str(sede_id),
            **s,
            "ocupacion": fraccion(s["vendidas"], s["capacidad"]),
        }
        for sede_id, s in sorted(sedes.items(), key=lambda par: par[1]["sede_codigo"])
    ]


def _por_medio(filas: list[Any]) -> list[dict[str, Any]]:
    return [
        {"medio": f.medio, "compras": int(f.compras), "total": a_texto(int(f.total_centimos))}
        for f in filas
    ]


def _por_tipo(filas: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "tipo_entrada": f.tipo_entrada,
            "entradas": int(f.entradas),
            "total": a_texto(int(f.total_centimos)),
        }
        for f in filas
    ]


def _pronostico_vs_real(
    funciones: list[Any], vendidos: dict[UUID, int], pron: pronostico.PronosticoPanel
) -> dict[str, Any]:
    items = []
    for f in funciones:
        par = pron.por_funcion.get(f.id)
        if par is None:
            continue
        esperado, corrida_id = par
        vendidas = vendidos.get(f.id, 0)
        items.append(
            {
                "funcion_id": str(f.id),
                "sede_id": str(f.sede_id),
                "sede_codigo": f.sede_codigo,
                "pelicula_titulo": f.pelicula_titulo,
                "inicia_en": en_lima(f.inicia_en),
                "capacidad": int(f.capacidad),
                "corrida_id": corrida_id,
                "supera_linea_base": pron.corridas[corrida_id]["supera_linea_base"],
                # Texto, como en las rutas de pronostico: ``numeric(7,1)`` sin pasar por float.
                "entradas_esperadas": str(esperado.entradas),
                "entradas_vendidas": vendidas,
                "diferencia": str(Decimal(vendidas) - esperado.entradas),
            }
        )
    usadas = {i["corrida_id"] for i in items}
    corridas = sorted(
        (c for c in pron.corridas.values() if c["id"] in usadas),
        key=lambda c: (c["semana_inicio"], c["id"]),
    )
    return {"corridas": corridas, "items": items}


async def panel(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None, sede_id: UUID | None
) -> dict[str, Any]:
    funciones = await catalogo.funciones_para_panel(sesion, desde, hasta, sede_id)
    ids = [f.id for f in funciones]
    vendidos = await inventario.vendidos(sesion, ids)
    # Las ventas se filtran por la fecha de venta, no por la de la funcion: con sede, son las de
    # cualquier funcion de esa sede.
    de_la_sede = (
        None if sede_id is None else await catalogo.ids_de_funciones_de_sede(sesion, sede_id)
    )
    ventas = await compras.ventas_para_panel(sesion, desde, hasta, de_la_sede)
    medios = await pagos.totales_por_medio(sesion, ventas.compra_ids)
    pron = await pronostico.para_panel(sesion, ids)
    return {
        "ventas_por_dia": _ventas_por_dia(ventas.por_dia),
        "ocupacion_por_sede": _ocupacion_por_sede(funciones, vendidos),
        "por_medio_de_pago": _por_medio(medios),
        "por_tipo_entrada": _por_tipo(ventas.por_tipo),
        "pronostico_vs_real": _pronostico_vs_real(funciones, vendidos, pron),
    }
