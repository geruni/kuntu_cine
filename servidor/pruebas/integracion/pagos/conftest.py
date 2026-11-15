"""El ``simulador`` real, en su propio proceso (como en compose), contra el Redis de la sesion.

Base 1 de Redis, como en E11 §2.1: el servidor usa la 0. Los avisos van a un puerto cerrado: aqui
no se prueban (los recibe ``POST /webhooks/pasarela/simulada``, T-024).
"""

import hashlib
import hmac
import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest

SIMULADOR = Path(__file__).resolve().parents[4] / "simulador"
SECRETA = "contrato-secreta"
PUBLICA = "contrato-publica"
SECRETO_WEBHOOK = "contrato-avisos"
TOKEN_COMPROBANTES = "contrato-comprobantes"

TARJETAS = {
    "aprobado": "4111111111111111",
    "fondos_insuficientes": "4000000000000002",
    "sospecha_fraude": "4000000000000069",
    "pendiente": "4000000000000143",
    "error_500_despues": "4000000000000127",
    "cortar": "4000000000000135",
}


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@dataclass
class Simulador:
    url: str

    def _c(self) -> httpx.Client:
        return httpx.Client(base_url=self.url, timeout=5)

    def reiniciar(self) -> None:
        with self._c() as c:
            c.post("/control/reinicio").raise_for_status()

    def falla(self, modo: str, duracion_seg: float | None = None) -> None:
        cuerpo: dict[str, Any] = {"alcance": "pasarela", "modo": modo}
        if duracion_seg is not None:
            cuerpo["duracion_seg"] = duracion_seg
        with self._c() as c:
            c.post("/control/fallas", json=cuerpo).raise_for_status()

    def cargos(self) -> list[dict[str, Any]]:
        with self._c() as c:
            r = c.get("/control/cargos")
            r.raise_for_status()
            datos = r.json()
        return list(datos["items"] if isinstance(datos, dict) else datos)

    def token_tarjeta(self, comportamiento: str) -> str:
        with self._c() as c:
            r = c.post(
                "/pasarela/v1/tokens",
                headers={"Authorization": f"Bearer {PUBLICA}"},
                json={
                    "medio": "tarjeta",
                    "numero": TARJETAS[comportamiento],
                    "vencimiento": "12/30",
                    "cvv": "123",
                    "titular": "PRUEBA CONTRATO",
                },
            )
            r.raise_for_status()
            return str(r.json()["token"])


@pytest.fixture(scope="session")
def simulador(url_redis: str) -> Iterator[Simulador]:
    puerto = _puerto_libre()
    entorno = {
        **os.environ,
        "KC_REDIS_URL": url_redis.rsplit("/", 1)[0] + "/1",
        "KC_PASARELA_CLAVE_SECRETA": SECRETA,
        "KC_PASARELA_CLAVE_PUBLICA": PUBLICA,
        "KC_PASARELA_SECRETO_WEBHOOK": SECRETO_WEBHOOK,
        "KC_COMPROBANTES_TOKEN": TOKEN_COMPROBANTES,
        "KC_URL_PUBLICA": f"http://127.0.0.1:{_puerto_libre()}",
    }
    entorno.pop("VIRTUAL_ENV", None)
    uv = shutil.which("uv") or "uv"
    orden = [uv, "run", "--frozen", "--directory", str(SIMULADOR), "uvicorn", "--factory"]
    orden += ["simulador.principal:crear_app", "--host", "127.0.0.1", "--port", str(puerto)]
    orden += ["--log-level", "warning"]
    proceso = subprocess.Popen(orden, env=entorno)  # noqa: S603
    url = f"http://127.0.0.1:{puerto}"
    try:
        limite = time.monotonic() + 60
        while True:
            try:
                if httpx.get(f"{url}/salud", timeout=1).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            if proceso.poll() is not None or time.monotonic() > limite:
                raise RuntimeError("el simulador no arranco")
            time.sleep(0.2)
        yield Simulador(url)
    finally:
        proceso.terminate()
        proceso.wait(timeout=10)


@dataclass
class PreparadorSimulado:
    """El ``Preparador`` de la bateria de contrato para el ``simulador``."""

    sim: Simulador
    medio: str = "tarjeta"

    async def token(self, comportamiento: str) -> str:
        return self.sim.token_tarjeta(comportamiento)

    def aviso(
        self, datos: Mapping[str, Any], *, edad_s: int = 0, secreto_ajeno: bool = False
    ) -> tuple[dict[str, str], bytes]:
        # Igual que el simulador (E08 §5.3): JSON compacto, firma del cuerpo exacto.
        cuerpo = json.dumps(
            {
                "id": "evt_contrato",
                "tipo": "cargo.aprobado",
                "creado_en": None,
                "datos": dict(datos),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
        t = int(time.time()) - edad_s
        secreto = ("otro-" + SECRETO_WEBHOOK) if secreto_ajeno else SECRETO_WEBHOOK
        v1 = hmac.new(secreto.encode(), str(t).encode() + b"." + cuerpo, hashlib.sha256)
        return {"X-Sim-Firma": f"t={t},v1={v1.hexdigest()}"}, cuerpo
