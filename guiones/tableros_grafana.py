"""Genera los cinco tableros de Grafana de E11 §6.3 en ``infra/observabilidad/tableros/``.

    python guiones/tableros_grafana.py

Se versiona el JSON generado (Grafana lo carga al arrancar, ``grafana/tableros.yaml``); este
guion existe para que cambiar una consulta sea editar una linea y no un JSON de 600. Las
consultas usan los nombres de E11 §6.2 tal como los deja Prometheus tras OTLP: contadores con
``_total``, histogramas con ``_bucket`` / ``_count`` / ``_sum`` (la unidad va en el nombre, ``_seg``).

Metas de RNF-REN-02 (requerimientos): cartelera y funciones p95 < 200 ms y p99 < 500 ms; mapa p95
< 300 ms y p99 < 800 ms; apartar p95 < 300 ms y p99 < 1 s; confirmar compra p95 < 1 s y p99 < 2 s.
"""

import json
from pathlib import Path
from typing import Any

SALIDA = Path(__file__).resolve().parent.parent / "infra" / "observabilidad" / "tableros"
PROM = {"type": "prometheus", "uid": "prometheus"}

# Las rutas son plantillas (E11 §6.2): nunca llevan identificadores.
R_PAGOS = "/api/v1/compras/{compra_id}/pagos"
R_APARTAR = "/api/v1/apartados"
R_COMPRAR = "/api/v1/compras"
R_MAPA = "/api/v1/funciones/{funcion_id}/mapa"
R_VALIDAR = "/api/v1/ingreso/validaciones"
LE_1S = 'le=~"1(\\\\.0)?"'  # cubeta de 1 s: Prometheus la escribe "1.0"


def p(
    cuantil: float, serie: str, por: str = "le", filtro: str = "", ventana: str = "$__rate_interval"
) -> str:
    return f"histogram_quantile({cuantil}, sum by ({por}) (rate({serie}_bucket{{{filtro}}}[{ventana}])))"


def destino(expr: str, leyenda: str = "", ref: str = "A", instante: bool = False) -> dict[str, Any]:
    return {
        "datasource": PROM,
        "expr": expr,
        "legendFormat": leyenda,
        "refId": ref,
        "instant": instante,
        "range": not instante,
    }


class Tablero:
    def __init__(
        self, uid: str, titulo: str, descripcion: str, variables: list[dict[str, Any]] | None = None
    ):
        self.uid, self.titulo, self.descripcion = uid, titulo, descripcion
        self.paneles: list[dict[str, Any]] = []
        self.variables = variables or []
        self._id = 0
        self._x = 0
        self._y = 0

    def _poner(self, panel: dict[str, Any], ancho: int, alto: int) -> None:
        if self._x + ancho > 24:
            self._x, self._y = 0, self._y + alto
        self._id += 1
        panel.update(
            {"id": self._id, "gridPos": {"x": self._x, "y": self._y, "w": ancho, "h": alto}}
        )
        self.paneles.append(panel)
        self._x += ancho
        self._fila_alto = alto

    def salto(self) -> None:
        self._x, self._y = 0, self._y + 8

    def fila(self, titulo: str) -> None:
        """Una division entre grupos. Sin panel ``row``: Grafana 13 los muestra plegados y vacios
        cuando se cargan por aprovisionamiento; cada panel ya lleva su grupo en el titulo."""
        self._x, self._y = 0, self._y + 8

    def serie(
        self,
        titulo: str,
        destinos: list[dict[str, Any]],
        unidad: str = "short",
        descripcion: str = "",
        ancho: int = 12,
        umbrales: list[tuple[float, str]] | None = None,
    ) -> None:
        defecto: dict[str, Any] = {
            "unit": unidad,
            "custom": {"lineWidth": 2, "fillOpacity": 8, "showPoints": "never"},
        }
        if umbrales:
            defecto["thresholds"] = {
                "mode": "absolute",
                "steps": [
                    {"color": "green", "value": None},
                    *[{"color": c, "value": v} for v, c in umbrales],
                ],
            }
            defecto["custom"]["thresholdsStyle"] = {"mode": "line"}
        self._poner(
            {
                "type": "timeseries",
                "title": titulo,
                "description": descripcion,
                "datasource": PROM,
                "targets": destinos,
                "fieldConfig": {"defaults": defecto, "overrides": []},
                "options": {
                    "legend": {"displayMode": "list", "placement": "bottom"},
                    "tooltip": {"mode": "multi"},
                },
            },
            ancho,
            8,
        )

    def cifra(
        self,
        titulo: str,
        expr: str,
        unidad: str = "short",
        descripcion: str = "",
        ancho: int = 6,
        umbrales: list[tuple[float | None, str]] | None = None,
        mapeo: list[dict[str, Any]] | None = None,
        decimales: int | None = None,
    ) -> None:
        pasos = [{"color": c, "value": v} for v, c in (umbrales or [(None, "green")])]
        defecto: dict[str, Any] = {
            "unit": unidad,
            "thresholds": {"mode": "absolute", "steps": pasos},
        }
        if mapeo:
            defecto["mappings"] = mapeo
        if decimales is not None:
            defecto["decimals"] = decimales
        self._poner(
            {
                "type": "stat",
                "title": titulo,
                "description": descripcion,
                "datasource": PROM,
                "targets": [destino(expr, instante=True)],
                "fieldConfig": {"defaults": defecto, "overrides": []},
                "options": {
                    "reduceOptions": {"calcs": ["lastNotNull"]},
                    "colorMode": "background",
                    "graphMode": "none",
                },
            },
            ancho,
            4,
        )

    def barras(
        self, titulo: str, destinos: list[dict[str, Any]], descripcion: str = "", ancho: int = 12
    ) -> None:
        self._poner(
            {
                "type": "bargauge",
                "title": titulo,
                "description": descripcion,
                "datasource": PROM,
                "targets": destinos,
                "fieldConfig": {"defaults": {"unit": "short", "min": 0}, "overrides": []},
                "options": {
                    "orientation": "horizontal",
                    "displayMode": "gradient",
                    "reduceOptions": {"calcs": ["lastNotNull"]},
                },
            },
            ancho,
            8,
        )

    def tabla(self, titulo: str, expr: str, descripcion: str = "", ancho: int = 12) -> None:
        self._poner(
            {
                "type": "table",
                "title": titulo,
                "description": descripcion,
                "datasource": PROM,
                "targets": [{**destino(expr, instante=True), "format": "table"}],
                "fieldConfig": {"defaults": {}, "overrides": []},
                "options": {},
            },
            ancho,
            8,
        )

    def texto(self, titulo: str, markdown: str, ancho: int = 24) -> None:
        self._poner(
            {"type": "text", "title": titulo, "options": {"mode": "markdown", "content": markdown}},
            ancho,
            4,
        )

    def json(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "title": self.titulo,
            "description": self.descripcion,
            "tags": ["kuntur"],
            "schemaVersion": 39,
            "version": 1,
            "editable": False,
            "timezone": "browser",
            "refresh": "10s",
            "time": {"from": "now-30m", "to": "now"},
            "templating": {"list": self.variables},
            "annotations": {"list": []},
            "panels": self.paneles,
            "links": [],
        }


def constante(nombre: str, valor: str, etiqueta: str) -> dict[str, Any]:
    return {
        "name": nombre,
        "label": etiqueta,
        "type": "textbox",
        "query": valor,
        "current": {"text": valor, "value": valor},
        "options": [{"selected": True, "text": valor, "value": valor}],
    }


# --- 1. Compra -------------------------------------------------------------------------------


def compra() -> Tablero:
    t = Tablero(
        "kuntur-compra",
        "Kuntur · Compra",
        "Embudo apartado → compra → pago → entrada, latencias frente a RNF-REN-02 y errores (E11 §6.3).",
    )
    t.fila("Embudo del rango seleccionado")
    t.barras(
        "Embudo: apartado → compra → pago → entrada",
        [
            destino(
                'sum(increase(kc_apartar_total{resultado="ok"}[$__range]))',
                "1 apartados",
                "A",
                True,
            ),
            destino(
                'sum(increase(kc_compras_total{estado="iniciada"}[$__range]))',
                "2 compras iniciadas",
                "B",
                True,
            ),
            destino(
                'sum(increase(kc_pagos_total{resultado="aprobado"}[$__range]))',
                "3 pagos aprobados",
                "C",
                True,
            ),
            destino(
                'sum(increase(kc_compras_total{estado="completada"}[$__range]))',
                "4 entradas (compras completadas)",
                "D",
                True,
            ),
        ],
        "Cada barra cuenta lo ocurrido en el rango de tiempo elegido arriba a la derecha.",
    )
    t.serie(
        "Compras por estado final (por minuto)",
        [
            destino(
                'sum by (estado) (rate(kc_compras_total{estado!="iniciada"}[$__rate_interval])) * 60',
                "{{estado}}",
            )
        ],
        "short",
    )
    t.fila("Latencias por ruta frente a las metas de RNF-REN-02 (sin contar la pasarela)")
    metas = [
        ("Cartelera y funciones", 'ruta=~"/api/v1/(cartelera|funciones|peliculas)"', 0.2, 0.5),
        ("Mapa de asientos", f'ruta="{R_MAPA}"', 0.3, 0.8),
        ("Apartar asiento", f'ruta="{R_APARTAR}",metodo="POST"', 0.3, 1.0),
    ]
    for nombre, filtro, p95, p99 in metas:
        t.serie(
            f"{nombre}: p95 (meta {int(p95 * 1000)} ms) y p99 (meta {int(p99 * 1000)} ms)",
            [
                destino(p(0.95, "kc_http_duracion_seg", filtro=filtro), "p95", "A"),
                destino(p(0.99, "kc_http_duracion_seg", filtro=filtro), "p99", "B"),
            ],
            "s",
            f"Meta de RNF-REN-02: p95 < {p95} s, p99 < {p99} s. La línea roja es la meta de p99.",
            umbrales=[(p99, "red")],
        )
    t.serie(
        "Confirmar compra, duración propia: p95 (meta 1 s) y p99 (meta 2 s)",
        [
            destino(p(0.95, "kc_compra_duracion_seg", filtro='tramo="pagar"'), "p95 pagar", "A"),
            destino(p(0.99, "kc_compra_duracion_seg", filtro='tramo="pagar"'), "p99 pagar", "B"),
            destino(p(0.95, "kc_compra_duracion_seg", filtro='tramo="emitir"'), "p95 emitir", "C"),
        ],
        "s",
        "Sin la pasarela (E11 §6.4, SLO-2). Meta de RNF-REN-02: p95 < 1 s, p99 < 2 s.",
        umbrales=[(2.0, "red")],
    )
    t.serie(
        "Pasarela: p95 por operación",
        [destino(p(0.95, "kc_pasarela_duracion_seg", por="le, operacion"), "{{operacion}}")],
        "s",
        "Lo que espera quien paga; no cuenta para las metas.",
    )
    t.fila("Errores")
    t.serie(
        "Respuestas 5xx por ruta (por segundo)",
        [
            destino(
                'sum by (ruta, estado) (rate(kc_http_peticiones_total{estado=~"5.."}[$__rate_interval]))',
                "{{estado}} {{ruta}}",
            )
        ],
        "reqps",
        "ErroresAltos salta con más del 2 % de 5xx durante 5 minutos.",
    )
    t.serie(
        "Proporción de 5xx (alerta ErroresAltos: 2 %)",
        [
            destino(
                'sum(rate(kc_http_peticiones_total{estado=~"5.."}[5m])) / sum(rate(kc_http_peticiones_total[5m]))',
                "5xx / total",
            )
        ],
        "percentunit",
        umbrales=[(0.02, "red")],
    )
    t.serie(
        "Pagos por resultado y quién lo resolvió",
        [
            destino(
                "sum by (resultado, resuelto_por) (rate(kc_pagos_total[$__rate_interval])) * 60",
                "{{resultado}} · {{resuelto_por}}",
            )
        ],
        "short",
        "Por minuto. `resuelto_por`: respuesta, aviso, conciliacion, caja o ninguno (sin respuesta).",
    )
    t.serie(
        "Apartar: resultados (por minuto)",
        [
            destino(
                "sum by (resultado) (rate(kc_apartar_total[$__rate_interval])) * 60",
                "{{resultado}}",
            )
        ],
        "short",
    )
    return t


# --- 2. Preventa -----------------------------------------------------------------------------


def preventa() -> Tablero:
    t = Tablero(
        "kuntur-preventa",
        "Kuntur · Preventa",
        "Fila virtual: en espera, activos, admitidos por minuto frente al ritmo y conexiones en vivo (E11 §6.3).",
        variables=[constante("ritmo", "500", "Ritmo configurado (admisiones/min)")],
    )
    t.cifra("En espera", "sum(kc_fila_en_espera)", ancho=6)
    t.cifra("Activos con pase", "sum(kc_fila_activos)", ancho=6)
    t.cifra("Conexiones en vivo", "sum(kc_vivo_conexiones)", ancho=6)
    t.cifra("Apartados activos", "max(kc_apartados_activos)", ancho=6)
    t.serie(
        "En espera y activos por ámbito",
        [
            destino("sum by (ambito) (kc_fila_en_espera)", "en espera · {{ambito}}", "A"),
            destino("sum by (ambito) (kc_fila_activos)", "activos · {{ambito}}", "B"),
        ],
        "short",
        "`general` es la fila del sitio; `preventa` suma las preventas vivas (el id no es etiqueta).",
    )
    t.serie(
        "Admitidos por minuto frente al ritmo configurado",
        [
            destino(
                "sum by (ambito) (rate(kc_fila_admitidos_total[1m])) * 60",
                "admitidos/min · {{ambito}}",
                "A",
            ),
            destino("vector($ritmo)", "ritmo configurado", "B"),
        ],
        "short",
        "El ritmo de la fila general es el parámetro fila_ritmo_general_por_min (500 por omisión); cámbialo arriba.",
    )
    t.serie(
        "Conexiones en vivo por réplica",
        [destino("sum by (service_instance_id) (kc_vivo_conexiones)", "{{service_instance_id}}")],
        "short",
    )
    t.serie(
        "Mensajes y resincronizaciones en vivo (por minuto)",
        [
            destino(
                "sum by (tipo) (rate(kc_vivo_mensajes_total[$__rate_interval])) * 60",
                "mensajes · {{tipo}}",
                "A",
            ),
            destino(
                "sum by (tipo) (rate(kc_vivo_resincronizaciones_total[$__rate_interval])) * 60",
                "resincronizar · {{tipo}}",
                "B",
            ),
        ],
        "short",
        "Una resincronización por «mensajes_perdidos» indica clientes que no alcanzan el ritmo.",
    )
    return t


# --- 3. Salud --------------------------------------------------------------------------------


def salud() -> Tablero:
    t = Tablero(
        "kuntur-salud",
        "Kuntur · Salud",
        "Conexiones a la base, bandeja de salida, trabajos, cortacircuitos y compras atascadas (E11 §6.3).",
    )
    mapeo = [
        {
            "type": "value",
            "options": {
                "0": {"text": "cerrado", "color": "green"},
                "1": {"text": "semiabierto", "color": "yellow"},
                "2": {"text": "abierto", "color": "red"},
            },
        }
    ]
    t.cifra(
        "Cortacircuitos de la pasarela",
        "max(kc_cortacircuitos_estado)",
        mapeo=mapeo,
        umbrales=[(None, "green"), (1, "yellow"), (2, "red")],
        descripcion="PasarelaAbierta salta con el circuito abierto más de 2 minutos.",
    )
    t.cifra(
        "Compras atascadas",
        "sum(kc_compras_atascadas)",
        umbrales=[(None, "green"), (1, "red")],
        descripcion="ComprasAtascadas salta con más de 0 durante 5 minutos (RNF-FIA-06).",
    )
    t.cifra(
        "Retraso de la bandeja de salida",
        "max(kc_outbox_retraso_seg)",
        "s",
        umbrales=[(None, "green"), (30, "yellow"), (60, "red")],
        descripcion="OutboxRetrasado salta con más de 60 s durante 2 minutos.",
    )
    t.cifra("Eventos pendientes", "max(kc_outbox_pendientes)")
    t.serie(
        "Conexiones a la base en uso",
        [
            destino(
                "sum by (proceso, service_instance_id) (kc_bd_conexiones_en_uso)",
                "{{proceso}} {{service_instance_id}}",
            )
        ],
        "short",
        "api: 10 + 5 de desborde por réplica; worker: 5 + 10 (E03 §9).",
    )
    t.serie(
        "Retraso y pendientes de la bandeja de salida",
        [
            destino("max(kc_outbox_retraso_seg)", "retraso (s)", "A"),
            destino("max(kc_outbox_pendientes)", "pendientes", "B"),
        ],
        "short",
        umbrales=[(60, "red")],
    )
    t.serie(
        "Duración de los trabajos del worker: p95",
        [destino(p(0.95, "kc_trabajo_duracion_seg", por="le, trabajo"), "{{trabajo}}")],
        "s",
    )
    t.serie(
        "Errores de los trabajos (por minuto)",
        [
            destino(
                "sum by (trabajo) (rate(kc_trabajo_errores_total[$__rate_interval])) * 60",
                "{{trabajo}}",
            )
        ],
        "short",
        "Para ComprasAtascadas: mira conciliar_pagos.",
    )
    t.serie(
        "Compras atascadas por estado",
        [destino("sum by (estado) (kc_compras_atascadas)", "{{estado}}")],
        "short",
        "iniciada: apartado vencido sin expirar; cobrada: sin emitir; reembolsando: reembolso sin completar. Más de 5 min.",
    )
    t.serie(
        "Avisos con firma inválida, bloqueos y accesos denegados (por minuto)",
        [
            destino(
                "sum(rate(kc_avisos_firma_invalida_total[$__rate_interval])) * 60",
                "firmas inválidas",
                "A",
            ),
            destino(
                "sum by (tipo) (rate(kc_bloqueos_total[$__rate_interval])) * 60",
                "bloqueos · {{tipo}}",
                "B",
            ),
            destino(
                "sum by (tipo) (rate(kc_accesos_denegados_total[$__rate_interval])) * 60",
                "denegados · {{tipo}}",
                "C",
            ),
        ],
        "short",
        "Métricas de seguridad (CS-37).",
    )
    t.serie(
        "Reembolsos y diferencias de conciliación (por hora)",
        [
            destino(
                "sum by (estado, motivo) (rate(kc_reembolsos_total[$__rate_interval])) * 3600",
                "reembolso {{estado}} · {{motivo}}",
                "A",
            ),
            destino(
                "sum by (tipo) (rate(kc_conciliacion_diferencias_total[$__rate_interval])) * 3600",
                "diferencia · {{tipo}}",
                "B",
            ),
        ],
        "short",
    )
    t.tabla(
        "Alertas activas",
        'ALERTS{alertstate="firing"}',
        "Alertas de infra/observabilidad/reglas.yml en estado firing.",
    )
    return t


# --- 4. Ingreso ------------------------------------------------------------------------------


def ingreso() -> Tablero:
    t = Tablero(
        "kuntur-ingreso",
        "Kuntur · Ingreso",
        "Validaciones de entradas en la puerta: resultado, latencia y conflictos (E11 §6.3).",
    )
    t.serie(
        "Validaciones por resultado (por minuto)",
        [
            destino(
                "sum by (resultado, modo) (rate(kc_validaciones_total[$__rate_interval])) * 60",
                "{{resultado}} · {{modo}}",
            )
        ],
        "short",
    )
    t.serie(
        "Latencia de la validación en línea: p50, p95 y p99",
        [
            destino(p(0.5, "kc_validacion_duracion_seg"), "p50", "A"),
            destino(p(0.95, "kc_validacion_duracion_seg"), "p95", "B"),
            destino(p(0.99, "kc_validacion_duracion_seg"), "p99", "C"),
        ],
        "s",
        "SLO-3: respuesta ≤ 1 s.",
        umbrales=[(1.0, "red")],
    )
    t.serie(
        "Conflictos de la sincronización sin conexión (por hora)",
        [
            destino(
                'sum by (conflicto) (rate(kc_validaciones_total{conflicto!="ninguno"}[$__rate_interval])) * 3600',
                "{{conflicto}}",
            )
        ],
        "short",
        "Entrada ya usada, no vigente… detectados al sincronizar lo validado sin conexión.",
    )
    t.serie(
        "Validaciones sin conexión sincronizadas (por minuto)",
        [
            destino(
                'sum(rate(kc_validaciones_total{modo="sin_conexion"}[$__rate_interval])) * 60',
                "sincronizadas",
            )
        ],
        "short",
    )
    t.serie(
        "Respuestas 5xx de ingreso (por minuto)",
        [
            destino(
                f'sum by (estado) (rate(kc_http_peticiones_total{{ruta="{R_VALIDAR}",estado=~"5.."}}[$__rate_interval])) * 60',
                "{{estado}}",
            )
        ],
        "short",
    )
    t.texto(
        "Lectores sin sincronizar",
        "E11 §6.2 no define una métrica de lectores sin sincronizar (duda 380). Hoy se ve en la pantalla de gestión "
        "«Lectores» (`GET /sedes/{sede_id}/lectores`) y, de forma indirecta, en las validaciones sin conexión que llegan.",
        12,
    )
    return t


# --- 5. SLO ----------------------------------------------------------------------------------


def slo() -> Tablero:
    t = Tablero(
        "kuntur-slo",
        "Kuntur · SLO",
        "Cumplimiento y presupuesto de errores consumido de SLO-1 a SLO-4 (E11 §6.4, RNF-OPE-03). "
        "El periodo es el rango elegido: 30 días en producción, la duración de la prueba en laboratorio (S-39).",
    )

    def seccion(
        nombre: str, indicador: str, objetivo: str, presupuesto: float, malo_ratio: str, nota: str
    ) -> None:
        t.fila(f"{nombre}: {indicador}")
        t.cifra(
            f"{nombre} · indicador (cumplimiento)",
            f"1 - ({malo_ratio})",
            "percentunit",
            f"Objetivo: {objetivo}.",
            6,
            umbrales=[(None, "red"), (1 - presupuesto, "green")],
            decimales=3,
        )
        t.cifra(
            f"{nombre} · objetivo",
            f"vector({1 - presupuesto})",
            "percentunit",
            ancho=6,
            decimales=3,
        )
        t.cifra(
            f"{nombre} · presupuesto de errores consumido",
            f"100 * ({malo_ratio}) / {presupuesto}",
            "percent",
            f"Presupuesto: {presupuesto * 100:g} % de los intentos. Si consume más del 50 % en una semana, la siguiente tarea es de fiabilidad.",
            6,
            umbrales=[(None, "green"), (50, "yellow"), (100, "red")],
            decimales=1,
        )
        t.cifra(
            f"{nombre} · presupuesto restante",
            f"clamp_min(100 - 100 * ({malo_ratio}) / {presupuesto}, 0)",
            "percent",
            nota,
            6,
            umbrales=[(None, "red"), (50, "yellow"), (75, "green")],
            decimales=1,
        )
        t.serie(
            f"{nombre} · tasa de error (ventana de 5 min) frente al presupuesto",
            [
                destino(malo_ratio.replace("$__range", "5m"), "tasa de error", "A"),
                destino(f"vector({presupuesto})", "presupuesto", "B"),
            ],
            "percentunit",
            umbrales=[(presupuesto, "red")],
        )

    pagos = f'ruta="{R_PAGOS}",metodo="POST"'
    seccion(
        "SLO-1",
        "compra correcta",
        "99,5 % en 30 días",
        0.005,
        # E11 §6.4: un rechazo de la pasarela o un 503 del cortacircuitos no son error; un 500 sí.
        f'sum(increase(kc_http_peticiones_total{{{pagos},estado=~"5..",estado!="503"}}[$__range])) / sum(increase(kc_http_peticiones_total{{{pagos}}}[$__range]))',
        "Proporción de POST /compras/{id}/pagos que no responden 5xx. Un rechazo de la pasarela (respuesta 200 o 422) y un 503 del cortacircuitos no cuentan; un 500 sí.",
    )
    seccion(
        "SLO-2",
        "compra rápida",
        "95 %",
        0.05,
        '(sum(increase(kc_compra_duracion_seg_count{tramo="pagar"}[$__range]))'
        ' - sum(increase(kc_compra_duracion_seg_bucket{tramo="pagar",' + LE_1S + "}[$__range])))"
        ' / sum(increase(kc_compra_duracion_seg_count{tramo="pagar"}[$__range]))',
        "Confirmaciones con duración propia (sin la pasarela) < 1 s.",
    )
    seccion(
        "SLO-3",
        "validación",
        "99,9 % en 30 días",
        0.001,
        f"(sum(increase(kc_validacion_duracion_seg_count[$__range])) - sum(increase(kc_validacion_duracion_seg_bucket{{{LE_1S}}}[$__range]))"
        f' + sum(increase(kc_http_peticiones_total{{ruta="{R_VALIDAR}",estado=~"5.."}}[$__range])))'
        " / sum(increase(kc_validacion_duracion_seg_count[$__range]))",
        "Validaciones en línea con respuesta ≤ 1 s y sin 5xx. Cota superior del error: una validación lenta y 5xx a la vez cuenta dos veces.",
    )
    seccion(
        "SLO-4",
        "ventana de preventa",
        "99,9 % (RNF-FIA-03)",
        0.001,
        'sum(increase(kc_http_peticiones_total{estado=~"5.."}[$__range])) / sum(increase(kc_http_peticiones_total[$__range]))',
        "Peticiones sin 5xx. E11 pide medirlo de 15 min antes a 60 min después de abrir la preventa: elige ese rango arriba (duda 381: no hay métrica de la hora de apertura).",
    )
    return t


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    for tablero in (compra(), preventa(), salud(), ingreso(), slo()):
        destino_json = SALIDA / f"{tablero.uid.removeprefix('kuntur-')}.json"
        destino_json.write_text(
            json.dumps(tablero.json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(destino_json.relative_to(SALIDA.parent.parent.parent))


if __name__ == "__main__":
    main()
