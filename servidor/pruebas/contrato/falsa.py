"""``PasarelaFalsa``: una pasarela en memoria que cumple el contrato (``pasarela.CASOS``).

La usan las unitarias del servicio. ``fallas`` es una cola de lo que pasa en las proximas llamadas
a ``crear_cargo``: ``"conexion"`` (sin respuesta, no cobra), ``"500_despues"`` (cobra y responde
``5xx``), ``"definitiva"`` (``ErrorDeProveedor(reintentable=False)``) o un segundo de demora.
"""

import asyncio
import hashlib
import hmac
import itertools
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from kuntur.pagos.puertos import (
    AvisoPasarela,
    FirmaInvalida,
    ResultadoCargo,
    ResultadoReembolso,
)
from kuntur.plataforma.errores import ErrorDeProveedor

SECRETO = b"secreto-falso"

_COMPORTAMIENTOS: dict[str, tuple[str, str | None, bool]] = {
    "aprobado": ("aprobado", None, False),
    "fondos_insuficientes": ("rechazado", "fondos_insuficientes", True),
    "sospecha_fraude": ("rechazado", "sospecha_fraude", False),
    "pendiente": ("pendiente", None, False),
}


@dataclass
class PasarelaFalsa:
    nombre: str = "simulada"
    fallas: list[str | float] = field(default_factory=list)
    llamadas: list[str] = field(default_factory=list)  # claves de crear_cargo, en orden
    cargos: dict[str, tuple[ResultadoCargo, datetime]] = field(default_factory=dict)
    reembolsos: dict[str, ResultadoReembolso] = field(default_factory=dict)
    _tokens: dict[str, str] = field(default_factory=dict)
    _serie: Any = field(default_factory=lambda: itertools.count(1))

    def emitir_token(self, comportamiento: str) -> str:
        token = f"tok_{next(self._serie)}"
        self._tokens[token] = comportamiento
        return token

    async def crear_cargo(
        self,
        *,
        clave_idempotencia: str,
        monto_centimos: int,
        medio: str,
        token: str,
        referencia: str,
    ) -> ResultadoCargo:
        self.llamadas.append(clave_idempotencia)
        falla = self.fallas.pop(0) if self.fallas else None
        if isinstance(falla, float):
            await asyncio.sleep(falla)
        if falla == "conexion":
            raise ErrorDeProveedor(reintentable=True)
        if falla == "definitiva":
            raise ErrorDeProveedor(reintentable=False)
        if clave_idempotencia in self.cargos:
            resultado = self.cargos[clave_idempotencia][0]
        else:
            comportamiento = self._tokens.pop(token, None)
            if comportamiento is None:
                return ResultadoCargo(
                    "rechazado", None, clave_idempotencia, monto_centimos, "token_invalido", True
                )
            estado, motivo, reintentable = _COMPORTAMIENTOS[comportamiento]
            resultado = ResultadoCargo(
                estado,  # type: ignore[arg-type]
                f"car_{next(self._serie)}",
                clave_idempotencia,
                monto_centimos,
                motivo,
                reintentable,
            )
            self.cargos[clave_idempotencia] = (resultado, datetime.now(UTC))
        if falla == "500_despues":
            raise ErrorDeProveedor(reintentable=True)
        return resultado

    def cobros(self) -> int:
        return len(self.cargos)

    async def consultar_cargo(self, *, clave_idempotencia: str) -> ResultadoCargo | None:
        hallado = self.cargos.get(clave_idempotencia)
        return None if hallado is None else hallado[0]

    async def listar_cargos(self, *, desde: datetime, hasta: datetime) -> list[ResultadoCargo]:
        return [c for c, creado in self.cargos.values() if desde <= creado <= hasta]

    async def crear_reembolso(
        self, *, clave_idempotencia: str, referencia_pasarela: str, monto_centimos: int
    ) -> ResultadoReembolso:
        if clave_idempotencia in self.reembolsos:
            return self.reembolsos[clave_idempotencia]
        cargo = next(
            (c for c, _ in self.cargos.values() if c.referencia_pasarela == referencia_pasarela),
            None,
        )
        if cargo is None or cargo.estado != "aprobado":
            raise ErrorDeProveedor(reintentable=False)
        devuelto = sum(
            r.monto_centimos
            for r in self.reembolsos.values()
            if r.referencia_cargo == referencia_pasarela
        )
        if devuelto + monto_centimos > cargo.monto_centimos:
            raise ErrorDeProveedor(reintentable=False)
        r = ResultadoReembolso(
            "completado",
            f"ree_{next(self._serie)}",
            clave_idempotencia,
            monto_centimos,
            referencia_pasarela,
        )
        self.reembolsos[clave_idempotencia] = r
        return r

    async def consultar_reembolso(self, *, clave_idempotencia: str) -> ResultadoReembolso | None:
        return self.reembolsos.get(clave_idempotencia)

    async def listar_reembolsos(
        self, *, desde: datetime, hasta: datetime
    ) -> list[ResultadoReembolso]:
        # La falsa no fecha sus reembolsos: devuelve todos (basta para las unitarias).
        return list(self.reembolsos.values())

    def verificar_aviso(self, *, cabeceras: Mapping[str, str], cuerpo: bytes) -> AvisoPasarela:
        firma = {k.lower(): v for k, v in cabeceras.items()}.get("x-falsa-firma", "")
        t, _, v1 = firma.partition(":")
        if not t.isdigit():
            raise FirmaInvalida
        esperada = hmac.new(SECRETO, t.encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(esperada, v1) or abs(time.time() - int(t)) > 300:
            raise FirmaInvalida
        datos = json.loads(cuerpo)
        c = datos["datos"]
        cargo = ResultadoCargo(
            c["estado"], c["id"], c["clave_idempotencia"], c["monto_centimos"], c["motivo"], False
        )
        return AvisoPasarela(datos["id"], datos["tipo"], None, datos, cargo=cargo)


@dataclass
class PreparadorFalso:
    pasarela: PasarelaFalsa
    medio: str = "tarjeta"

    async def token(self, comportamiento: str) -> str:
        return self.pasarela.emitir_token(comportamiento)

    def aviso(
        self, datos: Mapping[str, Any], *, edad_s: int = 0, secreto_ajeno: bool = False
    ) -> tuple[dict[str, str], bytes]:
        cuerpo = json.dumps(
            {"id": "evt_falso", "tipo": "cargo.aprobado", "datos": dict(datos)},
            separators=(",", ":"),
        ).encode()
        t = str(int(time.time()) - edad_s)
        secreto = b"otro" if secreto_ajeno else SECRETO
        v1 = hmac.new(secreto, t.encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
        return {"X-Falsa-Firma": f"{t}:{v1}"}, cuerpo
