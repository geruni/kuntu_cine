"""``PasarelaSimulada``: habla con el ``simulador`` por HTTP (E08 §5.2 y §5.3).

Solo traduce: ni reintenta ni lleva el cortacircuitos (eso es de ``pagos.servicio``), ni escribe
en la base (E03 §6 regla 4). Nunca registra el token, la clave secreta ni el cuerpo.
"""

import hashlib
import hmac
import json
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

import httpx

from kuntur.pagos.puertos import (
    TIEMPO_CONEXION_S,
    TIEMPO_RESPUESTA_S,
    AvisoPasarela,
    FirmaInvalida,
    ResultadoCargo,
    ResultadoReembolso,
)
from kuntur.plataforma.errores import ErrorDeProveedor

CABECERA_FIRMA = "x-sim-firma"
TOLERANCIA_FIRMA_S = 300  # RF-SIS-02, E08 §5.3

# 422 del simulador al cobrar: el cargo no se creo y el cliente puede corregirlo.
_RECHAZOS_DE_ENTRADA = {"token_invalido", "validacion"}


def _tiempos() -> httpx.Timeout:
    return httpx.Timeout(TIEMPO_RESPUESTA_S, connect=TIEMPO_CONEXION_S)


def _cargo(datos: Mapping[str, Any]) -> ResultadoCargo:
    try:
        estado = datos["estado"]
        if estado not in ("aprobado", "rechazado", "pendiente"):
            raise ValueError(estado)
        return ResultadoCargo(
            estado=estado,
            referencia_pasarela=str(datos["id"]),
            clave_idempotencia=str(datos["clave_idempotencia"]),
            monto_centimos=int(datos["monto_centimos"]),
            motivo=datos.get("motivo"),
            reintentable=bool(datos.get("reintentable", False)),
            medio=datos.get("medio"),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ErrorDeProveedor(reintentable=False) from exc


def _reembolso(datos: Mapping[str, Any]) -> ResultadoReembolso:
    try:
        estado = datos["estado"]
        if estado not in ("completado", "pendiente", "rechazado"):
            raise ValueError(estado)
        return ResultadoReembolso(
            estado=estado,
            referencia_pasarela=str(datos["id"]),
            clave_idempotencia=str(datos["clave_idempotencia"]),
            monto_centimos=int(datos["monto_centimos"]),
            referencia_cargo=datos.get("cargo_id"),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ErrorDeProveedor(reintentable=False) from exc


def _fecha(texto: Any) -> datetime | None:
    if not isinstance(texto, str):
        return None
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        return None


class PasarelaSimulada:
    nombre = "simulada"

    def __init__(
        self,
        url: str,
        clave_secreta: str,
        secreto_webhook: str,
        *,
        transporte: httpx.AsyncBaseTransport | None = None,
        reloj_real: Callable[[], float] = time.time,
    ) -> None:
        # KC_PASARELA_URL termina en /pasarela/v1 (.env.ejemplo, y asi la exige el reinicio del
        # simulador); las pruebas de contrato pasan la raiz. Se aceptan las dos formas.
        self._url = url.rstrip("/").removesuffix("/pasarela/v1")
        self._secreto_webhook = secreto_webhook.encode()
        # La marca del aviso es de la hora real del simulador, no del reloj de negocio: moverlo en
        # una prueba no debe volver invalida una firma recien hecha (duda 80).
        self._reloj_real = reloj_real
        self._cliente = httpx.AsyncClient(
            base_url=f"{self._url}/pasarela/v1",
            headers={"Authorization": f"Bearer {clave_secreta}"},
            timeout=_tiempos(),
            transport=transporte,
        )

    async def cerrar(self) -> None:
        await self._cliente.aclose()

    async def _pedir(
        self,
        metodo: str,
        ruta: str,
        *,
        json_: Mapping[str, Any] | None = None,
        params: Mapping[str, str] | None = None,
        clave: str | None = None,
    ) -> httpx.Response:
        cabeceras = {} if clave is None else {"Idempotency-Key": clave}
        try:
            respuesta = await self._cliente.request(
                metodo, ruta, json=json_, params=params, headers=cabeceras
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            # Conexion rechazada o cortada, o tiempo agotado: no sabemos si cobro.
            raise ErrorDeProveedor(reintentable=True) from exc
        if respuesta.status_code >= 500:
            raise ErrorDeProveedor(reintentable=True)
        return respuesta

    @staticmethod
    def _cuerpo(respuesta: httpx.Response) -> dict[str, Any]:
        try:
            datos = respuesta.json()
        except ValueError as exc:
            raise ErrorDeProveedor(reintentable=False) from exc
        if not isinstance(datos, dict):
            raise ErrorDeProveedor(reintentable=False)
        return datos

    # --- cargos ---------------------------------------------------------------------------

    async def crear_cargo(
        self,
        *,
        clave_idempotencia: str,
        monto_centimos: int,
        medio: str,
        token: str,
        referencia: str,
    ) -> ResultadoCargo:
        r = await self._pedir(
            "POST",
            "/cargos",
            json_={
                "monto_centimos": monto_centimos,
                "moneda": "PEN",
                "medio": medio,
                "token": token,
                "referencia": referencia,
            },
            clave=clave_idempotencia,
        )
        if r.status_code in (200, 201):
            return _cargo(self._cuerpo(r))
        if r.status_code == 422:
            codigo = self._cuerpo(r).get("error")
            if codigo in _RECHAZOS_DE_ENTRADA:
                # Token vencido, ya usado o de otro medio: la pasarela no cobro. Se trata como un
                # rechazo de negocio que el cliente corrige con otro token (duda 81).
                return ResultadoCargo(
                    estado="rechazado",
                    referencia_pasarela=None,
                    clave_idempotencia=clave_idempotencia,
                    monto_centimos=monto_centimos,
                    motivo="token_invalido",
                    reintentable=True,
                )
        raise ErrorDeProveedor(reintentable=False)

    async def consultar_cargo(self, *, clave_idempotencia: str) -> ResultadoCargo | None:
        r = await self._pedir("GET", "/cargos", params={"clave_idempotencia": clave_idempotencia})
        if r.status_code != 200:
            raise ErrorDeProveedor(reintentable=False)
        items = self._cuerpo(r).get("items") or []
        return _cargo(items[0]) if items else None

    async def listar_cargos(self, *, desde: datetime, hasta: datetime) -> list[ResultadoCargo]:
        r = await self._pedir(
            "GET", "/cargos", params={"desde": desde.isoformat(), "hasta": hasta.isoformat()}
        )
        if r.status_code != 200:
            raise ErrorDeProveedor(reintentable=False)
        return [_cargo(c) for c in self._cuerpo(r).get("items") or []]

    # --- reembolsos -----------------------------------------------------------------------

    async def crear_reembolso(
        self, *, clave_idempotencia: str, referencia_pasarela: str, monto_centimos: int
    ) -> ResultadoReembolso:
        r = await self._pedir(
            "POST",
            "/reembolsos",
            json_={"cargo_id": referencia_pasarela, "monto_centimos": monto_centimos},
            clave=clave_idempotencia,
        )
        if r.status_code in (200, 201):
            return _reembolso(self._cuerpo(r))
        # 404 (cargo desconocido) o 422 (supera el saldo, cargo no aprobado): reintentar con la
        # misma clave no lo arregla; lo revisa una persona (estado requiere_revision, E09 §5.8).
        raise ErrorDeProveedor(reintentable=False)

    async def consultar_reembolso(self, *, clave_idempotencia: str) -> ResultadoReembolso | None:
        r = await self._pedir(
            "GET", "/reembolsos", params={"clave_idempotencia": clave_idempotencia}
        )
        if r.status_code != 200:
            raise ErrorDeProveedor(reintentable=False)
        items = self._cuerpo(r).get("items") or []
        return _reembolso(items[0]) if items else None

    async def listar_reembolsos(
        self, *, desde: datetime, hasta: datetime
    ) -> list[ResultadoReembolso]:
        r = await self._pedir(
            "GET", "/reembolsos", params={"desde": desde.isoformat(), "hasta": hasta.isoformat()}
        )
        if r.status_code != 200:
            raise ErrorDeProveedor(reintentable=False)
        return [_reembolso(x) for x in self._cuerpo(r).get("items") or []]

    # --- avisos ---------------------------------------------------------------------------

    def verificar_aviso(self, *, cabeceras: Mapping[str, str], cuerpo: bytes) -> AvisoPasarela:
        """Verifica sobre el cuerpo **exacto** y antes de interpretar el JSON (E08 §5.3)."""
        firma = next((v for k, v in cabeceras.items() if k.lower() == CABECERA_FIRMA), None)
        if firma is None:
            raise FirmaInvalida
        partes: dict[str, str] = {}
        for trozo in firma.split(","):
            nombre, _, valor = trozo.strip().partition("=")
            partes.setdefault(nombre, valor)
        t_texto, v1 = partes.get("t", ""), partes.get("v1", "")
        if not t_texto.isdigit() or not v1:
            raise FirmaInvalida
        esperada = hmac.new(
            self._secreto_webhook, t_texto.encode() + b"." + cuerpo, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(esperada, v1):
            raise FirmaInvalida
        if abs(self._reloj_real() - int(t_texto)) > TOLERANCIA_FIRMA_S:
            raise FirmaInvalida
        try:
            datos = json.loads(cuerpo)
            evento_id, tipo = str(datos["id"]), str(datos["tipo"])
            contenido = datos.get("datos") or {}
            cargo = _cargo(contenido) if tipo.startswith("cargo.") else None
            reembolso = _reembolso(contenido) if tipo.startswith("reembolso.") else None
        except (ValueError, KeyError, TypeError, AttributeError, ErrorDeProveedor) as exc:
            # Firmado por quien tiene el secreto pero ilegible: no se puede procesar.
            raise FirmaInvalida from exc
        return AvisoPasarela(
            evento_id=evento_id,
            tipo=tipo,
            creado_en=_fecha(datos.get("creado_en")),
            cuerpo=datos,
            cargo=cargo,
            reembolso=reembolso,
        )
