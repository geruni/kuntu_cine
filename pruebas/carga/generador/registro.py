"""Mediciones en bruto de un proceso del generador.

Todo se escribe en CSV a medida que ocurre (memoria constante). Los instantes
son `time.time()` (reloj real de la PC, compartido por todos los procesos):
asi se pueden cruzar los apartados de un proceso con los eventos que reciben
los usuarios de otro.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


class Registro:
    def __init__(self, carpeta: Path, proceso: int) -> None:
        carpeta.mkdir(parents=True, exist_ok=True)
        self._archivos: list[Any] = []

        def abrir(nombre: str, columnas: list[str]) -> Any:
            f = open(carpeta / f"{nombre}-{proceso:02d}.csv", "w", newline="", buffering=1 << 20)
            self._archivos.append(f)
            w = csv.writer(f)
            w.writerow(columnas)
            return w

        # una fila por peticion HTTP (incluida la apertura del SSE)
        self.peticiones = abrir(
            "peticiones", ["t", "ruta", "ms", "estado", "clase", "codigo", "usuario"]
        )
        # una fila por recorrido terminado
        self.recorridos = abrir(
            "recorridos",
            ["usuario", "llegada", "fin", "fase", "resultado", "medio", "compra_estado",
             "pago_estado", "peticiones", "asientos", "intentos_apartar", "funcion_id", "compra_id"],
        )
        # una fila por asiento apartado con exito
        self.apartados = abrir(
            "apartados", ["usuario", "funcion_id", "asiento_id", "t_envio", "t_respuesta"]
        )
        # una fila por cambio de asiento recibido por SSE
        self.eventos = abrir(
            "eventos",
            ["usuario", "funcion_id", "asiento_id", "estado", "version", "t_recibido", "cambios_en_mensaje"],
        )
        # intervalos de conexion SSE (para saber quien deberia haber recibido un cambio)
        self.conexiones = abrir(
            "conexiones_sse", ["usuario", "funcion_id", "t_abierta", "t_cerrada", "motivo_cierre"]
        )
        # una fila por turno pedido (fila de 4.2; en `general` solo si existe la fila)
        self.turnos = abrir(
            "turnos",
            ["usuario", "ambito", "llegada", "t_turno", "estado_inicial", "ordinal", "t_admitido",
             "t_agotada", "reintentos", "error_visible", "max_hueco_estado_s", "sondeos"],
        )
        # muestras cada segundo
        self.muestras = abrir("muestras", ["t", "sse_abiertas", "usuarios_activos"])
        # otros mensajes SSE (resincronizar, fin) para el informe
        self.otros = abrir("sse_otros", ["t", "usuario", "evento", "detalle"])

    def cerrar(self) -> None:
        for f in self._archivos:
            f.flush()
            f.close()
