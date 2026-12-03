# Resumen de la corrida

- Peticiones/s en régimen: 354.5
- Errores en régimen: 752 de 319053 (0.236 %); 4xx inesperados: 393

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 137783 | 1.8 | 48.4 | 2459.8 | 200 / 500 | False |
| Mapa de asientos | 47177 | 363.1 | 5009.2 | 8787.1 | 300 / 800 | False |
| Apartar | 7284 | 463.6 | 4817.1 | 8067.1 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 5725 | 2020.1 | 12897.4 | 14487.0 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 69416 | 1.6 | 6.3 | 14.6 | 12389.5 | 0 | 0.0 | {} |
| GET /compras/{id} | 5675 | 519.7 | 4761.0 | 8207.2 | 14732.2 | 14 | 0.247 | {'502': 9, '504 ERROR_INTERNO': 5} |
| GET /eventos | 7501 | 199.4 | 4164.0 | 7582.8 | 16822.1 | 17 | 0.227 | {'502': 17} |
| GET /filas/{ambito}/estado | 66593 | 1.5 | 6.5 | 14.2 | 9076.3 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 5990 | 255.6 | 5244.7 | 8677.7 | 14860.5 | 15 | 0.25 | {'502': 12, '504 ERROR_INTERNO': 3} |
| GET /funciones/{id} | 29792 | 2.2 | 2153.8 | 5140.2 | 15004.1 | 0 | 0.0 | {} |
| GET /funciones/{id}/mapa | 47339 | 363.1 | 5009.2 | 8787.1 | 14944.6 | 162 | 0.342 | {'403 PASE_REQUERIDO': 393, '502': 132, '504 ERROR_INTERNO': 30} |
| GET /peliculas/{id} | 29826 | 1.6 | 9.7 | 663.9 | 12727.9 | 0 | 0.0 | {} |
| GET /sedes | 8749 | 10.9 | 29.3 | 49.9 | 231.4 | 0 | 0.0 | {} |
| GET /yo/entradas | 5598 | 359.2 | 4783.1 | 8752.7 | 14780.1 | 10 | 0.179 | {'502': 9, '504 ERROR_INTERNO': 1} |
| POST /apartados | 7303 | 463.6 | 4817.1 | 8067.1 | 14655.1 | 19 | 0.26 | {'409 ASIENTO_NO_DISPONIBLE': 223, '502': 13, '504 ERROR_INTERNO': 6} |
| POST /compras | 6835 | 495.4 | 4930.4 | 8627.5 | 14788.0 | 25 | 0.366 | {'502': 19, '504 ERROR_INTERNO': 6} |
| POST /compras/{id}/pagos | 6159 | 2020.1 | 12897.4 | 14487.0 | 15003.5 | 434 | 7.047 | {'504 ERROR_INTERNO': 419, '502': 15} |
| POST /filas/{ambito}/turnos | 8556 | 251.7 | 4774.1 | 8797.3 | 14918.2 | 31 | 0.362 | {'502': 22, '504 ERROR_INTERNO': 9} |
| POST /funciones/{id}/sugerencias | 7562 | 329.8 | 4765.7 | 9085.8 | 14956.0 | 25 | 0.331 | {'502': 20, '504 ERROR_INTERNO': 5} |
| POST simulador /pasarela/v1/tokens | 6159 | 8.7 | 34.7 | 99.0 | 390.6 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "completada": 7933,
    "sin_funcion": 12,
    "sin_asientos": 524,
    "error": 781
  },
  "detalle_no_completadas": {
    "sin_asientos:SIN_BLOQUE": 523,
    "error:POST /compras/{id}/pagos": 468,
    "error:fila": 218,
    "error:POST /funciones/{id}/sugerencias": 26,
    "error:POST /compras": 26,
    "error:POST /apartados": 19,
    "error:GET /compras/{id}": 14,
    "sin_funcion": 12,
    "error:GET /yo/entradas": 10,
    "sin_asientos:409_x3": 1
  },
  "llegaron_a_pagar": 8425,
  "completadas": 7957,
  "completadas_pct_de_los_que_pagaron": 94.45,
  "completadas_terminadas_en_los_15_min": 5594,
  "compras_por_estado_final": {
    "completada": 7957,
    "": 468
  },
  "peticiones_por_recorrido_media": 40.6,
  "duracion_recorrido_completado_s": {
    "p50": 267.3,
    "p95": 345.5
  },
  "medios": {
    "yape": 4281,
    "tarjeta": 4144
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1880,
  "simultaneas_regimen_p50": 1519.0,
  "simultaneas_regimen_min": 365,
  "simultaneas_regimen_max": 1570,
  "usuarios_activos_regimen_p50": 2210.0,
  "usuarios_activos_max": 2962,
  "conexiones_abiertas_total": 9021,
  "cierres_por_motivo": {
    "cliente": 8753,
    "fin_pase_vencido": 267,
    "servidor_cerro": 1
  },
  "reconexiones_por_motivo": {
    "http_502": 17,
    "tiempo_agotado": 1
  },
  "resincronizar_por_motivo": {
    "conexion": 9021
  },
  "fin_por_motivo": {
    "pase_vencido": 267
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 20973,
  "entregas_medidas": 200917,
  "desde_respuesta_ms": {
    "p50": 488.0,
    "p95": 520.0,
    "p99": 1334.0,
    "max": 16230.0
  },
  "desde_envio_ms": {
    "p50": 902.0,
    "p95": 5055.0,
    "p99": 8446.0,
    "max": 24860.0
  },
  "receptores_esperados": 197873,
  "recibidos_en_2s_pct": 99.191,
  "p99_contando_no_recibidos_ms": 1439.0,
  "cambios_por_mensaje": {
    "max": 9,
    "pct_mensajes_con_mas_de_3": 10.413
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 23.0,
      "p95": 31.0,
      "max": 38.9
    },
    "1": {
      "p50": 23.0,
      "p95": 30.1,
      "max": 38.9
    },
    "2": {
      "p50": 23.0,
      "p95": 30.0,
      "max": 38.9
    },
    "3": {
      "p50": 23.0,
      "p95": 30.0,
      "max": 40.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 83.5,
    "p95": 92.2,
    "max": 96.9
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 155.4 | 206.8 | 212.1 | 347.9 |
| kuntur-api-2-1 | 155.9 | 206.4 | 213.0 | 302.4 |
| kuntur-correo-1 | 6.2 | 16.2 | 20.1 | 48.6 |
| kuntur-db-1 | 121.2 | 187.0 | 246.9 | 633.5 |
| kuntur-proxy-1 | 37.4 | 49.0 | 54.0 | 295.1 |
| kuntur-redis-1 | 13.5 | 21.5 | 21.8 | 28.3 |
| kuntur-simulador-1 | 19.6 | 43.5 | 71.7 | 63.6 |
| kuntur-worker-1 | 70.2 | 96.1 | 101.1 | 196.4 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
