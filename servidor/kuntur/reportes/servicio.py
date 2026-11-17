"""Reportes CSV de finanzas (RF-FIN-03, E07 §14). Solo lectura, por las fachadas de cada modulo.

Lo que E07 no fija (duda 93 de la verificadora; duda 307):

- ``desde``/``hasta`` son dias de Lima, los dos incluidos, sobre la fecha del **hecho** de cada
  reporte: la venta (``completada_en``), la solicitud del reembolso (``creado_en``) y la de la
  cortesia (``creado_en``). ``sede_id`` es la sede de la funcion (de la base).
- ``ventas.csv``: una fila por compra que llego a ``completada``, aunque luego se reembolsara (el
  reembolso sale en ``reembolsos.csv``). Montos en soles con punto (E07 §1).
- La razon social solo sale en las facturas: en una boleta ``receptor_nombre`` es el nombre de una
  persona. Nunca salen documentos, correos ni telefonos.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import fachada as compras
from kuntur.cortesias import fachada as cortesias
from kuntur.pagos import fachada as pagos
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.reloj import en_lima
from kuntur.reportes.dominio import a_csv

TIPOS = ("ventas", "reembolsos", "cortesias")


def _fecha(momento: datetime | None) -> str | None:
    return None if momento is None else en_lima(momento)


async def _funciones(sesion: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, Any]:
    return await catalogo.funciones_para_entradas(sesion, list(set(ids))) if ids else {}


async def ventas(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None, sede_id: UUID | None
) -> bytes:
    filas = await compras.ventas_entre(sesion, desde, hasta)
    funciones = await _funciones(sesion, [f.funcion_id for f in filas])
    if sede_id is not None:
        filas = [
            f for f in filas if getattr(funciones.get(f.funcion_id), "sede_id", None) == sede_id
        ]
    medios = await pagos.medios_aprobados(sesion, [f.id for f in filas])
    encabezado = (
        "codigo", "compra_id", "fecha", "sede", "funcion_id", "pelicula", "canal", "origen",
        "medio", "entradas", "total", "comprobante", "razon_social",
    )  # fmt: skip
    cuerpo = []
    for f in filas:
        fn = funciones.get(f.funcion_id)
        cuerpo.append((
            f.codigo, f.id, _fecha(f.completada_en), getattr(fn, "sede_codigo", None),
            f.funcion_id, getattr(fn, "pelicula_titulo", None), f.canal, f.origen,
            medios.get(f.id), int(f.items), a_texto(int(f.total_centimos)), f.comprobante_tipo,
            f.receptor_nombre if f.comprobante_tipo == "factura" else None,
        ))  # fmt: skip
    return a_csv(encabezado, cuerpo)


async def reembolsos(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None, sede_id: UUID | None
) -> bytes:
    filas = list(reversed(await pagos.reembolsos_entre(sesion, None, desde, hasta)))
    datos = await compras.codigos_y_funciones(
        sesion, [r.compra_id for r in filas if r.compra_id is not None]
    )
    funciones = await _funciones(sesion, [d.funcion_id for d in datos.values()])

    def sede_de(compra_id: UUID | None) -> Any:
        d = None if compra_id is None else datos.get(compra_id)
        return None if d is None else funciones.get(d.funcion_id)

    if sede_id is not None:
        # Un pago sin compra no es de ninguna sede: solo sale en el reporte de todas.
        filas = [r for r in filas if getattr(sede_de(r.compra_id), "sede_id", None) == sede_id]
    encabezado = ("reembolso_id", "compra_codigo", "fecha", "sede", "motivo", "medio", "estado",
                  "monto", "completado_en", "motivo_texto")  # fmt: skip
    cuerpo = []
    for r in filas:
        d = None if r.compra_id is None else datos.get(r.compra_id)
        cuerpo.append((
            r.id, None if d is None else d.codigo, _fecha(r.creado_en),
            getattr(sede_de(r.compra_id), "sede_codigo", None), r.motivo, r.medio, r.estado,
            a_texto(r.monto_centimos), _fecha(r.completado_en), r.motivo_texto,
        ))  # fmt: skip
    return a_csv(encabezado, cuerpo)


async def cortesias_csv(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None, sede_id: UUID | None
) -> bytes:
    filas = await cortesias.cortesias_entre(sesion, desde, hasta)
    funciones = await _funciones(sesion, [a.funcion_id for _, asientos in filas for a in asientos])
    encabezado = ("cortesia_id", "fecha", "estado", "sedes", "funciones", "cantidad",
                  "emitida_en", "motivo")  # fmt: skip
    cuerpo = []
    for c, asientos in filas:
        propias = [funciones[a.funcion_id] for a in asientos if a.funcion_id in funciones]
        sedes = {f.sede_id: f.sede_codigo for f in propias}
        if sede_id is not None and sede_id not in sedes:
            continue
        cuerpo.append((
            c.id, _fecha(c.creado_en), c.estado, ",".join(sorted(set(sedes.values()))),
            len({a.funcion_id for a in asientos}), int(c.cantidad), _fecha(c.emitida_en),
            c.motivo,
        ))  # fmt: skip
    return a_csv(encabezado, cuerpo)


async def reporte(
    sesion: AsyncSession,
    tipo: str,
    desde: datetime | None,
    hasta: datetime | None,
    sede_id: UUID | None,
) -> bytes:
    if tipo == "ventas":
        return await ventas(sesion, desde, hasta, sede_id)
    if tipo == "reembolsos":
        return await reembolsos(sesion, desde, hasta, sede_id)
    return await cortesias_csv(sesion, desde, hasta, sede_id)
