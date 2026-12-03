# Caos: simulador-lento

## escenario

```json
"simulador-lento"
```

## acciones

```json
[
  {
    "t": 1796300064.0770574,
    "minuto": 2,
    "accion": "simulador lenta 5000 ms",
    "salida": [
      "200 {\"alcance\":\"pasarela\",\"modo\":\"lenta\",\"demora_ms\":5000,\"hasta\":null}"
    ]
  }
]
```

## ventanas_de_degradacion (<= 30 s)

```json
[
  {
    "accion": "simulador lenta 5000 ms",
    "ventana_s": 0,
    "cumple_30_s": true
  }
]
```

## FIA-07/FIA-05 completadas perdidas (= 0)

```json
{
  "vistas_completadas": 20,
  "perdidas": 0,
  "ejemplos": [],
  "cumple": true
}
```

## FIA-01-3 invariantes

```json
{
  "ok": true,
  "violaciones": []
}
```

## FIA-02 cuadre de dinero

```json
{
  "ok": true,
  "cobros_sin_destino": 0
}
```

## FIA-03-2 sonda sintetica (>= 99,5 %)

```json
{
  "muestras": 10,
  "disponibilidad_pct": 100.0,
  "cumple": true
}
```

## umbrales de 4.1 (generador.analisis)

```json
{
  "Cartelera y funciones": {
    "rutas": [
      "GET /sedes",
      "GET /cartelera",
      "GET /peliculas/{id}",
      "GET /funciones/{id}"
    ],
    "n": 297,
    "p50_ms": 1.8,
    "p95_ms": 15.2,
    "p99_ms": 21.8,
    "umbral_p95_ms": 200,
    "umbral_p99_ms": 500,
    "cumple": true
  },
  "Mapa de asientos": {
    "rutas": [
      "GET /funciones/{id}/mapa"
    ],
    "n": 149,
    "p50_ms": 12.6,
    "p95_ms": 16.6,
    "p99_ms": 22.2,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 800,
    "cumple": true
  },
  "Apartar": {
    "rutas": [
      "POST /apartados"
    ],
    "n": 17,
    "p50_ms": 20.6,
    "p95_ms": 23.2,
    "p99_ms": 24.6,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 1000,
    "cumple": true
  },
  "Confirmar compra (POST …/pagos completo, incluye la pasarela)": {
    "rutas": [
      "POST /compras/{id}/pagos"
    ],
    "n": 12,
    "p50_ms": 5060.8,
    "p95_ms": 5073.2,
    "p99_ms": 5074.3,
    "umbral_p95_ms": 1000,
    "umbral_p99_ms": 2000,
    "cumple": false
  }
}
```

## cortacircuitos abierto por lentitud (PASARELA_NO_DISPONIBLE = 0)

```json
{
  "valor": 0,
  "cumple": true
}
```

## apartados vencidos durante el pago (APARTADO_VENCIDO)

```json
0
```
