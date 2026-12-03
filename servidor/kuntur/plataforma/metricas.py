"""Las 28 metricas de E11 §6.2, con sus nombres y etiquetas exactos.

Cada proceso exporta las suyas por OTLP cada 10 s (``telemetria.configurar``). Reglas:

- **Las etiquetas nunca llevan identificadores** (E11 §6.2): ``ruta`` es la plantilla, ``ambito``
  de la fila es ``general`` o ``preventa`` (no el id de la preventa), ``nombre`` del cortacircuitos
  es el de la pasarela. Una prueba de integracion revisa que ninguna serie traiga una etiqueta
  prohibida.
- **Medir no puede romper el negocio.** El SDK no lanza al registrar; aun asi, ningun llamador
  depende del resultado, y sin proveedor configurado (pruebas de caja blanca) todo es no-op.
- **Un contador sin ningun evento no aparece en Prometheus.** ``sembrar_ceros`` suma ``0`` a las
  combinaciones canonicas para que la serie exista desde el arranque (y ``increase`` funcione desde
  la primera ocurrencia).
- **Los medidores que leen la base los calcula el worker** (``fijar``); los que son del proceso
  (conexiones en vivo, conexiones de la base) se leen al exportar (``fuente``).
"""

import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Counter, Histogram, Meter, Observation

# Segundos: de 5 ms a 30 s (RNF-REN-02 mide en cientos de ms; la pasarela tiene su propio plazo).
CUBETAS_SEG = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0]

Etiquetas = dict[str, str]
Valores = Iterable[tuple[float, Etiquetas]]

# Etiquetas que identifican a una entidad o a una persona: jamas en una metrica (E11 §6.2).
ETIQUETAS_PROHIBIDAS: frozenset[str] = frozenset(
    {
        "cuenta_id", "compra_id", "funcion_id", "entrada_id", "apartado_id", "usuario", "correo",
        "traza_id", "intento_id", "asiento_id", "sesion", "preventa_id", "evento_id",
    }
)  # fmt: skip

# Tiempo que la compra paso esperando a la pasarela dentro de la peticion en curso: E11 §6.4
# (SLO-2) mide la duracion "propia", sin ella.
_pasarela_seg: ContextVar[float | None] = ContextVar("kc_pasarela_seg", default=None)

_MEDIDORES = (
    "kc_apartados_activos",
    "kc_cortacircuitos_estado",
    "kc_compras_atascadas",
    "kc_fila_en_espera",
    "kc_fila_activos",
    "kc_vivo_conexiones",
    "kc_outbox_pendientes",
    "kc_outbox_retraso_seg",
    "kc_bd_conexiones_en_uso",
)


@dataclass
class Metricas:
    """Los instrumentos de un ``Meter``. Se crea uno por proceso (``m()``)."""

    meter: Meter
    # Lo que calculo el worker leyendo la base: ultimo valor por medidor.
    instantaneas: dict[str, list[tuple[float, Etiquetas]]] = field(default_factory=dict)
    # Lo que el proceso lee en el momento de exportar.
    fuentes: dict[str, Callable[[], Valores]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        crear = self.meter.create_counter
        self.http_peticiones: Counter = crear("kc_http_peticiones_total")
        self.apartar: Counter = crear("kc_apartar_total")
        self.compras: Counter = crear("kc_compras_total")
        self.pagos: Counter = crear("kc_pagos_total")
        self.reembolsos: Counter = crear("kc_reembolsos_total")
        self.conciliacion_diferencias: Counter = crear("kc_conciliacion_diferencias_total")
        self.fila_admitidos: Counter = crear("kc_fila_admitidos_total")
        self.vivo_mensajes: Counter = crear("kc_vivo_mensajes_total")
        self.vivo_resincronizaciones: Counter = crear("kc_vivo_resincronizaciones_total")
        self.validaciones: Counter = crear("kc_validaciones_total")
        self.avisos_firma_invalida: Counter = crear("kc_avisos_firma_invalida_total")
        self.bloqueos: Counter = crear("kc_bloqueos_total")
        self.accesos_denegados: Counter = crear("kc_accesos_denegados_total")
        self.trabajo_errores: Counter = crear("kc_trabajo_errores_total")

        def histograma(nombre: str) -> Histogram:
            return self.meter.create_histogram(
                nombre, explicit_bucket_boundaries_advisory=CUBETAS_SEG
            )

        self.http_duracion = histograma("kc_http_duracion_seg")
        self.compra_duracion = histograma("kc_compra_duracion_seg")
        self.pasarela_duracion = histograma("kc_pasarela_duracion_seg")
        self.validacion_duracion = histograma("kc_validacion_duracion_seg")
        self.trabajo_duracion = histograma("kc_trabajo_duracion_seg")

        for nombre in _MEDIDORES:
            self.meter.create_observable_gauge(nombre, callbacks=[self._leer(nombre)])

    def _leer(self, nombre: str) -> Callable[[CallbackOptions], Iterator[Observation]]:
        def callback(_opciones: CallbackOptions) -> Iterator[Observation]:
            fuente = self.fuentes.get(nombre)
            try:
                valores = fuente() if fuente is not None else self.instantaneas.get(nombre, ())
                yield from (Observation(v, e) for v, e in valores)
            except Exception:
                return

        return callback

    def fijar(self, nombre: str, valores: Valores) -> None:
        """Deja el ultimo valor calculado de un medidor (lo exporta el siguiente ciclo)."""
        if nombre not in _MEDIDORES:
            raise ValueError(f"medidor fuera de E11 §6.2: {nombre}")
        self.instantaneas[nombre] = list(valores)

    def fuente(self, nombre: str, funcion: Callable[[], Valores]) -> None:
        if nombre not in _MEDIDORES:
            raise ValueError(f"medidor fuera de E11 §6.2: {nombre}")
        self.fuentes[nombre] = funcion

    def sembrar_ceros(self, proceso: str) -> None:
        """Una serie en cero por contador (ver el docstring del modulo)."""
        self.http_peticiones.add(0, {"ruta": "(sin_ruta)", "metodo": "GET", "estado": "200"})
        self.apartar.add(0, {"resultado": "ok"})
        self.compras.add(0, {"estado": "completada", "canal": "web", "origen": "venta"})
        self.pagos.add(
            0, {"resultado": "aprobado", "medio": "tarjeta", "resuelto_por": "respuesta"}
        )
        self.reembolsos.add(0, {"estado": "completado", "motivo": "falla_post_cobro"})
        self.conciliacion_diferencias.add(0, {"tipo": "pago_sin_compra"})
        self.fila_admitidos.add(0, {"ambito": "general"})
        self.vivo_mensajes.add(0, {"tipo": "enviado"})
        self.vivo_resincronizaciones.add(0, {"tipo": "mensajes_perdidos"})
        self.validaciones.add(0, {"modo": "en_linea", "resultado": "valida", "conflicto": "no"})
        self.avisos_firma_invalida.add(0, {"tipo": "webhook_pasarela"})
        self.bloqueos.add(0, {"tipo": "cuenta"})
        self.accesos_denegados.add(0, {"tipo": "sin_permiso"})
        # Solo el worker corre trabajos; en la API una serie en cero no dice nada.
        if proceso == "worker":
            self.trabajo_errores.add(0, {"trabajo": "despachar_outbox"})


_actual: Metricas | None = None


def m() -> Metricas:
    """Los instrumentos del proceso. Sin proveedor configurado son no-op."""
    global _actual
    if _actual is None:
        _actual = Metricas(metrics.get_meter("kuntur"))
    return _actual


def usar(instancia: Metricas | None) -> None:
    """Cambia los instrumentos (las pruebas usan un proveedor propio con lector en memoria)."""
    global _actual
    _actual = instancia


# --- medir un tramo ------------------------------------------------------------------------


@contextmanager
def medir(histograma: Histogram, etiquetas: Etiquetas | None = None) -> Iterator[None]:
    """Registra la duracion del bloque, tambien si lanza."""
    inicio = time.perf_counter()
    try:
        yield
    finally:
        histograma.record(time.perf_counter() - inicio, etiquetas or {})


@contextmanager
def medir_pasarela(operacion: str) -> Iterator[None]:
    """``kc_pasarela_duracion_seg`` y suma el tiempo a lo que la compra espero a la pasarela."""
    inicio = time.perf_counter()
    try:
        yield
    finally:
        seg = time.perf_counter() - inicio
        m().pasarela_duracion.record(seg, {"operacion": operacion})
        acumulado = _pasarela_seg.get()
        if acumulado is not None:
            _pasarela_seg.set(acumulado + seg)


@contextmanager
def medir_compra(tramo: str) -> Iterator[None]:
    """``kc_compra_duracion_seg{tramo}``: la duracion **propia** (sin la pasarela, E11 §6.4)."""
    ficha = _pasarela_seg.set(0.0)
    inicio = time.perf_counter()
    try:
        yield
    finally:
        total = time.perf_counter() - inicio
        esperada = _pasarela_seg.get() or 0.0
        _pasarela_seg.reset(ficha)
        m().compra_duracion.record(max(0.0, total - esperada), {"tramo": tramo})
