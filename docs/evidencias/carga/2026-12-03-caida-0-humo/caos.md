# Caos: caida

## escenario

```json
"caida"
```

## acciones

```json
[
  {
    "t": 1796297339.5121274,
    "minuto": 4,
    "accion": "kill api-2",
    "salida": [
      "Container kuntur-api-2-1 Killing \n Container kuntur-api-2-1 Killed"
    ]
  },
  {
    "t": 1796297369.5124552,
    "minuto": 7,
    "accion": "start api-2",
    "salida": [
      "Container kuntur-redis-1 Waiting \n Container kuntur-db-1 Waiting \n Container kuntur-db-1 Healthy \n Container kuntur-migrar-1 Starting \n Container kuntur-redis-1 Healthy \n Container kuntur-migrar-1 Started \n Container kuntur-migrar-1 Waiting \n Container kuntur-migrar-1 Exited \n Container kuntur-api-2-1 Starting \n Container kuntur-api-2-1 Started"
    ]
  }
]
```

## ventanas_de_degradacion (<= 30 s)

```json
[
  {
    "accion": "kill api-2",
    "ventana_s": 20,
    "cumple_30_s": true
  },
  {
    "accion": "start api-2",
    "ventana_s": 0,
    "cumple_30_s": true
  }
]
```

## FIA-07/FIA-05 completadas perdidas (= 0)

```json
{
  "vistas_completadas": 15,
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
  "muestras": 9,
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
    "n": 284,
    "p50_ms": 2.1,
    "p95_ms": 13.6,
    "p99_ms": 18.6,
    "umbral_p95_ms": 200,
    "umbral_p99_ms": 500,
    "cumple": true
  },
  "Mapa de asientos": {
    "rutas": [
      "GET /funciones/{id}/mapa"
    ],
    "n": 75,
    "p50_ms": 12.4,
    "p95_ms": 20.8,
    "p99_ms": 62.0,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 800,
    "cumple": true
  },
  "Apartar": {
    "rutas": [
      "POST /apartados"
    ],
    "n": 15,
    "p50_ms": 19.8,
    "p95_ms": 27.6,
    "p99_ms": 31.4,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 1000,
    "cumple": true
  },
  "Confirmar compra (POST …/pagos completo, incluye la pasarela)": {
    "rutas": [
      "POST /compras/{id}/pagos"
    ],
    "n": 12,
    "p50_ms": 52.0,
    "p95_ms": 83.9,
    "p99_ms": 88.2,
    "umbral_p95_ms": 1000,
    "umbral_p99_ms": 2000,
    "cumple": true
  }
}
```
