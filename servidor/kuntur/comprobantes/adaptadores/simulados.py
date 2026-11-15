"""``ComprobantesSimulados``: habla con el proveedor del ``simulador`` por HTTP (E08 §5.5).

Solo traduce: ni reintenta ni escribe en la base (E03 §6). Nunca registra el token ni el
documento (lleva el DNI o RUC del receptor en claro).
"""

from typing import Any

import httpx

from kuntur.comprobantes.puertos import (
    TIEMPO_CONEXION_S,
    TIEMPO_RESPUESTA_S,
    DocumentoFiscal,
    ResultadoEmision,
)
from kuntur.plataforma.errores import ErrorDeProveedor


def cuerpo_de(doc: DocumentoFiscal) -> dict[str, Any]:
    return {
        "tipo": doc.tipo,
        "serie": doc.serie,
        "numero": doc.numero,
        "fecha_emision": doc.fecha_emision.isoformat(),
        "moneda": "PEN",
        "receptor": {
            "doc_tipo": doc.receptor_doc_tipo,
            "doc_numero": doc.receptor_doc_numero,
            "nombre": doc.receptor_nombre,
        },
        "total_centimos": doc.total_centimos,
        "base_imponible_centimos": doc.base_imponible_centimos,
        "igv_centimos": doc.igv_centimos,
        "es_gratuita": doc.es_gratuita,
        "lineas": [
            {
                "descripcion": li.descripcion,
                "cantidad": li.cantidad,
                "precio_centimos": li.precio_centimos,
            }
            for li in doc.lineas
        ],
        "documento_afectado": None
        if doc.documento_afectado is None
        else {
            "tipo": doc.documento_afectado.tipo,
            "serie": doc.documento_afectado.serie,
            "numero": doc.documento_afectado.numero,
        },
    }


def _resultado(datos: Any) -> ResultadoEmision:
    try:
        estado = datos["estado"]
        if estado not in ("aceptado", "rechazado"):
            raise ValueError(estado)
        return ResultadoEmision(
            estado=estado,
            referencia=datos.get("referencia"),
            hash=datos.get("hash"),
            motivo=datos.get("motivo"),
            respuesta={k: datos.get(k) for k in ("referencia", "estado", "hash", "motivo")},
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ErrorDeProveedor(reintentable=False) from exc


class ComprobantesSimulados:
    def __init__(
        self, url: str, token: str, *, transporte: httpx.AsyncBaseTransport | None = None
    ) -> None:
        # KC_COMPROBANTES_URL termina en /comprobantes/v1 (.env.ejemplo); se acepta tambien la raiz.
        base = url.rstrip("/")
        if not base.endswith("/comprobantes/v1"):
            base = f"{base}/comprobantes/v1"
        self._cliente = httpx.AsyncClient(
            base_url=base,
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(TIEMPO_RESPUESTA_S, connect=TIEMPO_CONEXION_S),
            transport=transporte,
        )

    async def cerrar(self) -> None:
        await self._cliente.aclose()

    async def _pedir(self, metodo: str, ruta: str, **kw: Any) -> httpx.Response:
        try:
            r = await self._cliente.request(metodo, ruta, **kw)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise ErrorDeProveedor(reintentable=True) from exc
        if r.status_code >= 500:
            raise ErrorDeProveedor(reintentable=True)
        return r

    @staticmethod
    def _json(r: httpx.Response) -> Any:
        try:
            return r.json()
        except ValueError as exc:
            raise ErrorDeProveedor(reintentable=False) from exc

    async def emitir(self, documento: DocumentoFiscal) -> ResultadoEmision:
        r = await self._pedir(
            "POST",
            "/documentos",
            json=cuerpo_de(documento),
            headers={"Idempotency-Key": documento.clave_idempotencia},
        )
        if r.status_code in (200, 201):
            return _resultado(self._json(r))
        # 401 (token), 422 (documento mal formado): reintentar igual no lo arregla.
        raise ErrorDeProveedor(reintentable=False)

    async def consultar(self, serie: str, numero: int) -> ResultadoEmision | None:
        r = await self._pedir("GET", f"/documentos/{serie}/{numero}")
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise ErrorDeProveedor(reintentable=False)
        return _resultado(self._json(r))
