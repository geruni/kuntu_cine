"""Avisos (webhooks) firmados hacia el servidor (E08 §5.3).

Cada envio vive en Redis (``sim:avisos`` ordena por hora de envio), asi que un reinicio del
contenedor no pierde los reintentos pendientes. Se envia ≈ 1 s despues de resolverse el cargo; si
la respuesta no es ``2xx`` se reintenta a los 5 s, 30 s, 2 min y 10 min, y despues se abandona.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from simulador.almacen import AVISO_DE, AVISOS, ENVIO, Almacen
from simulador.config import Config
from simulador.fallas import falla_activa
from simulador.ids import nuevo_id

registro = logging.getLogger("simulador.avisos")


def firmar(secreto: str, t: int, cuerpo: bytes) -> str:
    """``v1 = HMAC-SHA-256(secreto, "<t>.<cuerpo exacto>")`` en hexadecimal."""
    mensaje = str(t).encode() + b"." + cuerpo
    return hmac.new(secreto.encode(), mensaje, hashlib.sha256).hexdigest()


def cabecera_firma(secreto: str, t: int, cuerpo: bytes) -> str:
    return f"t={t},v1={firmar(secreto, t, cuerpo)}"


def ahora_iso() -> str:
    return datetime.now(UTC).isoformat()


class Avisos:
    def __init__(
        self,
        almacen: Almacen,
        config: Config,
        cliente: httpx.AsyncClient,
        reloj: Callable[[], float] = time.time,
    ) -> None:
        self.almacen = almacen
        self.config = config
        self.cliente = cliente
        self.reloj = reloj

    def _ms(self, retraso_s: float = 0.0) -> int:
        return int((self.reloj() + retraso_s) * 1000)

    async def programar(
        self, tipo: str, datos: dict[str, Any], *, cargo_id: str | None = None, forzar: bool = False
    ) -> str | None:
        """Agenda el aviso. Devuelve su ``id`` o ``None`` si el modo ``sin_avisos`` lo suprime.

        El modo de falla se decide al agendar: lo que vale es la falla activa cuando el cargo se
        resolvio, no cuando sale el envio. ``forzar`` (reenvio por control) ignora ``sin_avisos``.
        Un reenvio del mismo cargo reutiliza el ``id`` del aviso: es un duplicado de verdad.
        """
        falla = await falla_activa(self.almacen, "pasarela", self.reloj())
        modo = falla.modo if falla is not None else "ninguna"
        if modo == "sin_avisos" and not forzar:
            return None
        aviso_id = None
        if cargo_id is not None:
            aviso_id = await self.almacen.texto(f"{AVISO_DE}{cargo_id}:{tipo}")
        if aviso_id is None:
            aviso_id = nuevo_id("evt")
            if cargo_id is not None:
                await self.almacen.poner_texto(f"{AVISO_DE}{cargo_id}:{tipo}", aviso_id)
        aviso = {"id": aviso_id, "tipo": tipo, "creado_en": ahora_iso(), "datos": datos}
        copias = 3 if modo == "avisos_duplicados" else 1
        for _ in range(copias):
            envio_id = nuevo_id("env")
            envio = {
                "aviso": aviso,
                "intento": 0,
                "firma_invalida": modo == "avisos_firma_invalida",
            }
            await self.almacen.guardar(f"{ENVIO}{envio_id}", envio)
            await self.almacen.indexar(
                AVISOS, envio_id, self._ms(self.config.tiempos.aviso_demora_s)
            )
        return aviso_id

    async def ciclo(self) -> int:
        """Envia los avisos vencidos, en paralelo. Devuelve cuantos intento enviar."""
        envios = await self.almacen.vencidos(AVISOS, self._ms())
        await asyncio.gather(*(self._enviar(e) for e in envios))
        return len(envios)

    async def _enviar(self, envio_id: str) -> None:
        envio = await self.almacen.leer(f"{ENVIO}{envio_id}")
        if envio is None:
            return
        cuerpo = json.dumps(envio["aviso"], ensure_ascii=False, separators=(",", ":")).encode()
        t = int(self.reloj())
        secreto = self.config.secreto_webhook
        if envio["firma_invalida"]:
            secreto = "no-es-el-secreto-" + secreto
        cabeceras = {
            "X-Sim-Firma": cabecera_firma(secreto, t, cuerpo),
            "Content-Type": "application/json",
        }
        try:
            respuesta = await self.cliente.post(
                self.config.url_avisos,
                content=cuerpo,
                headers=cabeceras,
                timeout=self.config.tiempos.aviso_tiempo_limite_s,
            )
            entregado = 200 <= respuesta.status_code < 300
        except httpx.HTTPError:
            entregado = False
        if entregado:
            await self.almacen.borrar(f"{ENVIO}{envio_id}")
            return
        reintentos = self.config.tiempos.reintentos_aviso_s
        intento = int(envio["intento"])
        if intento >= len(reintentos):
            registro.warning("aviso abandonado tras %d reintentos", intento)
            await self.almacen.borrar(f"{ENVIO}{envio_id}")
            return
        envio["intento"] = intento + 1
        await self.almacen.guardar(f"{ENVIO}{envio_id}", envio)
        await self.almacen.indexar(AVISOS, envio_id, self._ms(reintentos[intento]))
