"""``POST /webhooks/pasarela/{pasarela}`` (E07 §15, E08 §5.3).

Publica de forma explicita: la autentica la firma del aviso, no una sesion. Sin ``SesionBD``: el
procesamiento abre y confirma sus propias transacciones (puede llegar hasta emitir las entradas).
"""

from typing import Any

from fastapi import APIRouter, Request

from kuntur.cuentas.fachada import PUBLICA
from kuntur.pagos import avisos

router = APIRouter(tags=["pagos"])


@router.post("/webhooks/pasarela/{pasarela}", openapi_extra=PUBLICA)
async def aviso_pasarela(pasarela: str, request: Request) -> dict[str, Any]:
    estado = request.app.state
    cuerpo = await request.body()  # el cuerpo exacto: la firma se calcula sobre estos bytes
    await avisos.recibir_aviso(
        avisos.EntornoAvisos(bd=estado.bd, reloj=estado.reloj, fallas=estado.fallas,
                             servicio=estado.pagos),
        pasarela,
        request.headers,
        cuerpo,
    )  # fmt: skip
    return {"recibido": True}
