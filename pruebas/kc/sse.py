"""Lector de eventos en vivo (E08 §3) en un hilo aparte."""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any

import httpx

from kc import config
from kc.http import Usuario


class Canal:
    """Abre `GET /eventos?canal=…` con las cookies de `usuario` y guarda cada
    evento como (instante monotono, nombre, datos)."""

    def __init__(self, usuario: Usuario, *canales: str) -> None:
        self.eventos: queue.Queue[tuple[float, str, dict[str, Any]]] = queue.Queue()
        self.estado_http: int | None = None
        self.codigo_error: str | None = None
        self._listo = threading.Event()
        self._parar = threading.Event()
        cabeceras = {
            "Accept": "text/event-stream",
            "Cookie": "; ".join(f"{k}={v}" for k, v in usuario.cookies.items()),
        }
        self._cliente = httpx.Client(
            base_url=config.API, verify=config.verificar_tls(), timeout=httpx.Timeout(10, read=None)
        )
        params = [("canal", c) for c in canales]
        self._hilo = threading.Thread(target=self._leer, args=(params, cabeceras), daemon=True)
        self._hilo.start()
        self._listo.wait(15)

    def _leer(self, params: list[tuple[str, str]], cabeceras: dict[str, str]) -> None:
        try:
            with self._cliente.stream("GET", "/eventos", params=params, headers=cabeceras) as r:
                self.estado_http = r.status_code
                if r.status_code != 200:
                    try:
                        self.codigo_error = json.loads(r.read()).get("codigo")
                    except ValueError:
                        pass
                    self._listo.set()
                    return
                self._listo.set()
                nombre, datos = "message", []
                for linea in r.iter_lines():
                    if self._parar.is_set():
                        return
                    if linea == "":
                        if datos:
                            try:
                                cuerpo = json.loads("\n".join(datos))
                            except ValueError:
                                cuerpo = {"_crudo": "\n".join(datos)}
                            self.eventos.put((time.monotonic(), nombre, cuerpo))
                        nombre, datos = "message", []
                    elif linea.startswith(":"):
                        continue
                    elif linea.startswith("event:"):
                        nombre = linea[6:].strip()
                    elif linea.startswith("data:"):
                        datos.append(linea[5:].lstrip())
        except (httpx.HTTPError, RuntimeError):
            self._listo.set()

    def siguiente(self, maximo_s: float) -> tuple[float, str, dict[str, Any]] | None:
        try:
            return self.eventos.get(timeout=maximo_s)
        except queue.Empty:
            return None

    def esperar(self, condicion: Any, maximo_s: float) -> tuple[float, str, dict[str, Any]]:
        """Primer evento que cumple `condicion(nombre, datos)` en `maximo_s` s."""
        limite = time.monotonic() + maximo_s
        vistos = []
        while (resto := limite - time.monotonic()) > 0:
            ev = self.siguiente(resto)
            if ev is None:
                break
            vistos.append(ev[1])
            if condicion(ev[1], ev[2]):
                return ev
        raise AssertionError(f"ningun evento esperado en {maximo_s} s; llegaron: {vistos}")

    def cerrar(self) -> None:
        self._parar.set()
        self._cliente.close()
