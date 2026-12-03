# Caos: simulador-lento

## escenario

```json
"simulador-lento"
```

## acciones

```json
[
  {
    "t": 1796300395.3560882,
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
    "ventana_s": 279,
    "cumple_30_s": false
  }
]
```

## FIA-07/FIA-05 completadas perdidas (= 0)

```json
{
  "vistas_completadas": 7191,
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
  "muestras": 141,
  "disponibilidad_pct": 95.745,
  "cumple": false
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
    "n": 137814,
    "p50_ms": 1.9,
    "p95_ms": 288.5,
    "p99_ms": 2576.3,
    "umbral_p95_ms": 200,
    "umbral_p99_ms": 500,
    "cumple": false
  },
  "Mapa de asientos": {
    "rutas": [
      "GET /funciones/{id}/mapa"
    ],
    "n": 49588,
    "p50_ms": 1004.8,
    "p95_ms": 4485.9,
    "p99_ms": 7333.4,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 800,
    "cumple": false
  },
  "Apartar": {
    "rutas": [
      "POST /apartados"
    ],
    "n": 7403,
    "p50_ms": 839.2,
    "p95_ms": 4488.2,
    "p99_ms": 7031.9,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 1000,
    "cumple": false
  },
  "Confirmar compra (POST …/pagos completo, incluye la pasarela)": {
    "rutas": [
      "POST /compras/{id}/pagos"
    ],
    "n": 4960,
    "p50_ms": 10361.1,
    "p95_ms": 14277.8,
    "p99_ms": 14866.4,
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
