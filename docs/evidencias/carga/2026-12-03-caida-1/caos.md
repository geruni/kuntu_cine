# Caos: caida

## escenario

```json
"caida"
```

## acciones

```json
[
  {
    "t": 1796297790.6841073,
    "minuto": 4,
    "accion": "kill api-2",
    "salida": [
      "Container kuntur-api-2-1 Killing \n Container kuntur-api-2-1 Killed"
    ]
  },
  {
    "t": 1796297970.6841,
    "minuto": 7,
    "accion": "start api-2",
    "salida": [
      "Container kuntur-redis-1 Waiting \n Container kuntur-db-1 Waiting \n Container kuntur-redis-1 Healthy \n Container kuntur-db-1 Healthy \n Container kuntur-migrar-1 Starting \n Container kuntur-migrar-1 Started \n Container kuntur-migrar-1 Waiting \n Container kuntur-migrar-1 Exited \n Container kuntur-api-2-1 Starting \n Container kuntur-api-2-1 Started"
    ]
  },
  {
    "t": 1796298090.6841044,
    "minuto": 9,
    "accion": "kill worker 60 s",
    "salida": [
      "Container kuntur-worker-1 Killing \n Container kuntur-worker-1 Killed",
      "Container kuntur-db-1 Waiting \n Container kuntur-redis-1 Waiting \n Container kuntur-db-1 Healthy \n Container kuntur-migrar-1 Starting \n Container kuntur-redis-1 Healthy \n Container kuntur-migrar-1 Started \n Container kuntur-migrar-1 Waiting \n Container kuntur-migrar-1 Exited \n Container kuntur-worker-1 Starting \n Container kuntur-worker-1 Started"
    ]
  },
  {
    "t": 1796298270.6840932,
    "minuto": 12,
    "accion": "pause redis 20 s",
    "salida": [
      "Container kuntur-redis-1 Paused",
      "Container kuntur-redis-1 Unpaused"
    ]
  }
]
```

## ventanas_de_degradacion (<= 30 s)

```json
[
  {
    "accion": "kill api-2",
    "ventana_s": 145,
    "cumple_30_s": false
  },
  {
    "accion": "start api-2",
    "ventana_s": 0,
    "cumple_30_s": true
  },
  {
    "accion": "kill worker 60 s",
    "ventana_s": 196,
    "cumple_30_s": false
  },
  {
    "accion": "pause redis 20 s",
    "ventana_s": 16,
    "cumple_30_s": true
  }
]
```

## FIA-07/FIA-05 completadas perdidas (= 0)

```json
{
  "vistas_completadas": 3444,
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
  "muestras": 119,
  "disponibilidad_pct": 95.798,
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
    "n": 137723,
    "p50_ms": 1.0,
    "p95_ms": 11.2,
    "p99_ms": 800.9,
    "umbral_p95_ms": 200,
    "umbral_p99_ms": 500,
    "cumple": false
  },
  "Mapa de asientos": {
    "rutas": [
      "GET /funciones/{id}/mapa"
    ],
    "n": 27316,
    "p50_ms": 108.6,
    "p95_ms": 4572.4,
    "p99_ms": 8943.2,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 800,
    "cumple": false
  },
  "Apartar": {
    "rutas": [
      "POST /apartados"
    ],
    "n": 4099,
    "p50_ms": 131.5,
    "p95_ms": 3992.6,
    "p99_ms": 7775.9,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 1000,
    "cumple": false
  },
  "Confirmar compra (POST …/pagos completo, incluye la pasarela)": {
    "rutas": [
      "POST /compras/{id}/pagos"
    ],
    "n": 3674,
    "p50_ms": 768.0,
    "p95_ms": 9551.6,
    "p99_ms": 13439.0,
    "umbral_p95_ms": 1000,
    "umbral_p99_ms": 2000,
    "cumple": false
  }
}
```
