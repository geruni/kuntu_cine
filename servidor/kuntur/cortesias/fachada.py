"""Cortesias: lo que ``principal`` y el ``worker`` usan de aqui (E03 §5: "solo HTTP").

El resolutor de ``cortesia_masiva`` (E03 §7.3) y el contexto del correo ``cortesia_emitida`` se
registran en los dos procesos: una aprobacion corre en la API, y el correo lo arma el ``worker``.
"""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cortesias import repositorio
from kuntur.cortesias.dominio import TIPO_SOLICITUD
from kuntur.cortesias.servicio import configurar, contexto_correo, resolver_masiva

__all__ = [
    "TIPO_SOLICITUD",
    "configurar",
    "contexto_correo",
    "cortesias_entre",
    "resolver_masiva",
]

REPORTE_MAX = 100_000


async def cortesias_entre(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None
) -> list[tuple[Any, list[Any]]]:
    """Para ``cortesias.csv`` (``reportes``, RF-FIN-03): cada cortesia creada en
    ``[desde, hasta)`` con sus asientos (``funcion_id, asiento_id, entrada_id``)."""
    filas = await repositorio.listar(sesion, None, desde, hasta, REPORTE_MAX)
    asientos: dict[Any, list[Any]] = {}
    for a in await repositorio.asientos(sesion, [f.id for f in filas]):
        asientos.setdefault(a.cortesia_id, []).append(a)
    return [(f, asientos.get(f.id, [])) for f in reversed(filas)]
