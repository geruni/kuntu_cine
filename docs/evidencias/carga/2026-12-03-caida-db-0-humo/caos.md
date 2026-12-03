# Caos: db

## escenario

```json
"db"
```

## acciones

```json
[
  {
    "t": 1796298734.868086,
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
    "ventana_s": 2,
    "cumple_30_s": true
  }
]
```

## FIA-07/FIA-05 completadas perdidas (= 0)

```json
{
  "vistas_completadas": 19,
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
    "n": 302,
    "p50_ms": 1.5,
    "p95_ms": 15.9,
    "p99_ms": 29.3,
    "umbral_p95_ms": 200,
    "umbral_p99_ms": 500,
    "cumple": true
  },
  "Mapa de asientos": {
    "rutas": [
      "GET /funciones/{id}/mapa"
    ],
    "n": 99,
    "p50_ms": 13.1,
    "p95_ms": 31.5,
    "p99_ms": 32.4,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 800,
    "cumple": true
  },
  "Apartar": {
    "rutas": [
      "POST /apartados"
    ],
    "n": 17,
    "p50_ms": 21.5,
    "p95_ms": 40.1,
    "p99_ms": 40.4,
    "umbral_p95_ms": 300,
    "umbral_p99_ms": 1000,
    "cumple": true
  },
  "Confirmar compra (POST …/pagos completo, incluye la pasarela)": {
    "rutas": [
      "POST /compras/{id}/pagos"
    ],
    "n": 12,
    "p50_ms": 51.8,
    "p95_ms": 114.4,
    "p99_ms": 119.0,
    "umbral_p95_ms": 1000,
    "umbral_p99_ms": 2000,
    "cumple": true
  }
}
```
