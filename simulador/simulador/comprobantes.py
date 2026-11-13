"""Proveedor de comprobantes simulado (E08 §5.5)."""

import hashlib
import hmac
import json
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from simulador.almacen import DOCUMENTO, DOCUMENTOS, Almacen
from simulador.errores import ErrorSim
from simulador.ids import nuevo_id

# "La boleta supera S/ 700 sin documento" (E08 §5.5). Es la regla del proveedor, fija: no lee el
# parametro boleta_monto_dni_centimos del servidor, que es otro sistema.
BOLETA_MAX_SIN_DOCUMENTO_CENTIMOS = 70000


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Receptor(_Estricto):
    doc_tipo: str | None = None
    doc_numero: str | None = None
    nombre: str | None = None


class Linea(_Estricto):
    descripcion: str = Field(min_length=1, max_length=250)
    cantidad: int = Field(ge=1)
    precio_centimos: int = Field(ge=0)


class DocumentoAfectado(_Estricto):
    """E08 §5.5 no fija su forma; se acepta ``{tipo?, serie, numero}`` (duda 29)."""

    tipo: Literal["boleta", "factura"] | None = None
    serie: str = Field(pattern=r"^[A-Z0-9]{4}$")
    numero: int = Field(ge=1)


class Documento(_Estricto):
    tipo: Literal["boleta", "factura", "nota_credito"]
    serie: str = Field(pattern=r"^[A-Z0-9]{4}$")
    numero: int = Field(ge=1)
    fecha_emision: date
    moneda: Literal["PEN"]
    receptor: Receptor
    total_centimos: int = Field(ge=0)
    base_imponible_centimos: int = Field(ge=0)
    igv_centimos: int = Field(ge=0)
    es_gratuita: bool
    lineas: list[Linea] = Field(min_length=1)
    documento_afectado: DocumentoAfectado | None = None


def motivo_rechazo(doc: Documento, afectado_aceptado: bool) -> str | None:
    """Reglas de rechazo de E08 §5.5, en ese orden. ``None`` si el documento se acepta."""
    if doc.total_centimos != doc.base_imponible_centimos + doc.igv_centimos:
        return "total_no_cuadra"
    numero = doc.receptor.doc_numero
    if doc.tipo == "factura" and (numero is None or not (len(numero) == 11 and numero.isdigit())):
        return "ruc_invalido"
    if (
        doc.tipo == "boleta"
        and doc.total_centimos > BOLETA_MAX_SIN_DOCUMENTO_CENTIMOS
        and not numero
    ):
        return "documento_requerido"
    if doc.tipo == "nota_credito" and (doc.documento_afectado is None or not afectado_aceptado):
        return "documento_afectado_invalido"
    return None


def huella(doc: Documento) -> str:
    canonico = json.dumps(doc.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode()).hexdigest()


class Proveedor:
    def __init__(self, almacen: Almacen, token: str) -> None:
        self.almacen = almacen
        self.token = token

    async def emitir(self, doc: Documento) -> tuple[dict[str, Any], bool]:
        """Devuelve ``(resultado, es_nuevo)``: la misma ``serie`` y ``numero`` da lo mismo."""
        clave = f"{DOCUMENTO}{doc.serie}:{doc.numero}"
        existente = await self.almacen.leer(clave)
        if existente is not None:
            return _resultado(existente), False
        afectado_aceptado = False
        if doc.documento_afectado is not None:
            afectado = await self.almacen.leer(
                f"{DOCUMENTO}{doc.documento_afectado.serie}:{doc.documento_afectado.numero}"
            )
            afectado_aceptado = afectado is not None and afectado["estado"] == "aceptado"
        motivo = motivo_rechazo(doc, afectado_aceptado)
        ahora = datetime.now(UTC)
        registro = {
            **doc.model_dump(mode="json"),
            "referencia": nuevo_id("doc"),
            "estado": "rechazado" if motivo else "aceptado",
            "hash": huella(doc),
            "motivo": motivo,
            "recibido_en": ahora.isoformat(),
        }
        if not await self.almacen.guardar_si_no_existe(clave, registro):
            # Otro envio del mismo numero gano la carrera: vale el suyo.
            ganador = await self.almacen.leer(clave)
            assert ganador is not None  # noqa: S101
            return _resultado(ganador), False
        await self.almacen.indexar(
            DOCUMENTOS, f"{doc.serie}:{doc.numero}", int(ahora.timestamp() * 1000)
        )
        return _resultado(registro), True

    async def documento(self, serie: str, numero: int) -> dict[str, Any]:
        registro = await self.almacen.leer(f"{DOCUMENTO}{serie}:{numero}")
        if registro is None:
            raise ErrorSim(404, "no_encontrado", "Ese documento no existe")
        return registro

    async def todos(self) -> list[dict[str, Any]]:
        return await self.almacen.todos(DOCUMENTOS, DOCUMENTO)


def _resultado(registro: dict[str, Any]) -> dict[str, Any]:
    return {k: registro[k] for k in ("referencia", "estado", "hash", "motivo")}


router = APIRouter(prefix="/comprobantes/v1", tags=["comprobantes"])


def _proveedor(request: Request, autorizacion: str | None) -> Proveedor:
    proveedor: Proveedor = request.app.state.proveedor
    prefijo = "Bearer "
    if (
        autorizacion is None
        or not autorizacion.startswith(prefijo)
        or not hmac.compare_digest(autorizacion[len(prefijo) :].encode(), proveedor.token.encode())
    ):
        raise ErrorSim(401, "no_autorizado", "Token incorrecto")
    return proveedor


@router.post("/documentos", status_code=201)
async def emitir(
    doc: Documento,
    request: Request,
    response: Response,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    resultado, nuevo = await _proveedor(request, authorization).emitir(doc)
    if not nuevo:
        response.status_code = 200
    return resultado


@router.get("/documentos/{serie}/{numero}")
async def ver(
    serie: str, numero: int, request: Request, authorization: Annotated[str | None, Header()] = None
) -> dict[str, Any]:
    return await _proveedor(request, authorization).documento(serie, numero)
