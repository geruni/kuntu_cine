# Caos: db

## escenario

```json
"db"
```

## acciones

```json
[
  {
    "t": 1796299216.7731633,
    "minuto": 5,
    "accion": "restart db",
    "salida": [
      "Container kuntur-db-1 Restarting \n Container kuntur-db-1 Started"
    ]
  }
]
```

## ventanas_de_degradacion (<= 30 s)

```json
[
  {
    "accion": "restart db",
    "ventana_s": 297,
    "cumple_30_s": false
  }
]
```

## FIA-07/FIA-05 completadas perdidas (= 0)

```json
{
  "vistas_completadas": 6149,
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
  "muestras": 123,
  "disponibilidad_pct": 95.935,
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
    "n": 137746,
    "p50_ms": 2.0,
    "p95_ms": 80.4,
    "p99_ms": 2171.8,
    "umbral_p95_ms": 200,
    "umbral_p99_ms": 500,
    "cumple": false
  },
  "Mapa de asientos": {
    "rutas": [
      "GET /funciones/{id}/mapa"
    ],
    "n": 44230,
    "p50_ms": 397.8,
    "p95_ms": 5881.3,
    "p99_ms": 10881.6,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 800,
    "cumple": false
  },
  "Apartar": {
    "rutas": [
      "POST /apartados"
    ],
    "n": 7061,
    "p50_ms": 556.4,
    "p95_ms": 5383.7,
    "p99_ms": 10728.1,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 1000,
    "cumple": false
  },
  "Confirmar compra (POST …/pagos completo, incluye la pasarela)": {
    "rutas": [
      "POST /compras/{id}/pagos"
    ],
    "n": 5252,
    "p50_ms": 2321.2,
    "p95_ms": 12262.9,
    "p99_ms": 14466.0,
    "umbral_p95_ms": 1000,
    "umbral_p99_ms": 2000,
    "cumple": false
  }
}
```
