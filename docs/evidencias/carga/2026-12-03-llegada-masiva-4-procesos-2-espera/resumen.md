# Resumen de la corrida

- Peticiones/s en régimen: 2573.3
- Errores en régimen: 46166 de 3087922 (1.495 %); 4xx inesperados: 79

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 0 | sin datos | sin datos | sin datos | 200 / 500 | sin datos |
| Mapa de asientos | 15611 | 45.3 | 5515.6 | 10056.5 | 300 / 800 | False |
| Apartar | 1550 | 56.4 | 1570.2 | 5807.3 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1072 | 1963.3 | 13824.3 | 15003.2 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /compras/{id} | 1074 | 296.1 | 6618.3 | 11015.3 | 14441.6 | 46 | 4.283 | {'502': 43, '504 ERROR_INTERNO': 3} |
| GET /eventos | 5257 | 8.3 | 4563.4 | 11087.5 | 22055.2 | 374 | 7.114 | {'502': 374} |
| GET /filas/{ambito}/estado | 2985730 | 0.6 | 45.0 | 315.2 | 11848.6 | 1 | 0.0 | {'503 ERROR_INTERNO': 1} |
| GET /filas/{ambito}/turnos/mio | 20914 | 1728.7 | 10851.0 | 11636.5 | 16131.9 | 11687 | 55.881 | {'502': 6438, '503 ERROR_INTERNO': 3614, '504 ERROR_INTERNO': 1619, '0': 16} |
| GET /funciones/{id}/mapa | 16379 | 45.3 | 5515.6 | 10056.5 | 17562.2 | 768 | 4.689 | {'502': 660, '403 PASE_REQUERIDO': 79, '503 ERROR_INTERNO': 57, '504 ERROR_INTERNO': 51} |
| GET /yo/entradas | 1026 | 124.8 | 7762.9 | 11164.0 | 14755.2 | 36 | 3.509 | {'502': 32, '504 ERROR_INTERNO': 4} |
| POST /apartados | 1563 | 56.4 | 1570.2 | 5807.3 | 13093.3 | 13 | 0.832 | {'409 ASIENTO_NO_DISPONIBLE': 91, '502': 13} |
| POST /compras | 1459 | 71.5 | 5119.4 | 10903.6 | 17799.4 | 51 | 3.496 | {'502': 46, '504 ERROR_INTERNO': 5} |
| POST /compras/{id}/pagos | 1408 | 1963.3 | 13824.3 | 15003.2 | 17961.6 | 336 | 23.864 | {'504 ERROR_INTERNO': 235, '502': 101} |
| POST /filas/{ambito}/turnos | 46734 | 5242.8 | 11648.1 | 12540.5 | 17434.4 | 32771 | 70.122 | {'502': 20492, '503 ERROR_INTERNO': 8545, '504 ERROR_INTERNO': 3657, '0': 77} |
| POST /funciones/{id}/sugerencias | 4970 | 22.0 | 3576.7 | 8434.3 | 17142.7 | 83 | 1.67 | {'502': 77, '504 ERROR_INTERNO': 4, '503 ERROR_INTERNO': 2} |
| POST simulador /pasarela/v1/tokens | 1408 | 71.9 | 3814.4 | 5414.8 | 6523.1 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20000,
  "por_resultado": {
    "error": 15682,
    "sin_asientos": 3328,
    "completada": 990
  },
  "detalle_no_completadas": {
    "error:fila": 13656,
    "sin_asientos:SIN_BLOQUE": 3324,
    "error:POST /filas/{ambito}/turnos": 1037,
    "error:GET /filas/{ambito}/turnos/mio": 424,
    "error:POST /compras/{id}/pagos": 336,
    "error:POST /funciones/{id}/sugerencias": 83,
    "error:POST /compras": 51,
    "error:GET /compras/{id}": 46,
    "error:GET /yo/entradas": 36,
    "error:POST /apartados": 13,
    "sin_asientos:409_x3": 4
  },
  "llegaron_a_pagar": 1408,
  "completadas": 1070,
  "completadas_pct_de_los_que_pagaron": 75.99,
  "completadas_terminadas_en_los_15_min": 1070,
  "compras_por_estado_final": {
    "completada": 1070,
    "": 336,
    "cobrada": 2
  },
  "peticiones_por_recorrido_media": 160.4,
  "duracion_recorrido_completado_s": {
    "p50": 365.1,
    "p95": 948.9
  },
  "medios": {
    "yape": 721,
    "tarjeta": 687
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1459,
  "simultaneas_regimen_p50": 193.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1459,
  "usuarios_activos_regimen_p50": 15651.0,
  "usuarios_activos_max": 19882,
  "conexiones_abiertas_total": 4883,
  "cierres_por_motivo": {
    "cliente": 4841,
    "fin_pase_vencido": 42
  },
  "reconexiones_por_motivo": {
    "http_502": 374
  },
  "resincronizar_por_motivo": {
    "conexion": 4883
  },
  "fin_por_motivo": {
    "pase_vencido": 42
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 3569,
  "entregas_medidas": 145656,
  "desde_respuesta_ms": {
    "p50": 500.0,
    "p95": 574.0,
    "p99": 890.0,
    "max": 22449.0
  },
  "desde_envio_ms": {
    "p50": 559.0,
    "p95": 1613.0,
    "p99": 4712.0,
    "max": 23450.0
  },
  "receptores_esperados": 144343,
  "recibidos_en_2s_pct": 99.859,
  "p99_contando_no_recibidos_ms": 902.0,
  "cambios_por_mensaje": {
    "max": 12,
    "pct_mensajes_con_mas_de_3": 31.162
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 29.0,
      "p95": 75.8,
      "max": 94.9
    },
    "1": {
      "p50": 29.0,
      "p95": 71.8,
      "max": 94.9
    },
    "2": {
      "p50": 28.0,
      "p95": 71.0,
      "max": 90.9
    },
    "3": {
      "p50": 29.0,
      "p95": 72.8,
      "max": 91.9
    }
  },
  "segundos_con_algun_proceso_sobre_80": 74,
  "pc_entera_pct": {
    "p50": 30.2,
    "p95": 99.3,
    "max": 100.0
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 44.1 | 164.3 | 206.4 | 364.7 |
| kuntur-api-2-1 | 44.1 | 163.5 | 186.5 | 315.3 |
| kuntur-correo-1 | 1.5 | 8.2 | 17.4 | 49.8 |
| kuntur-db-1 | 29.6 | 115.2 | 138.9 | 468.7 |
| kuntur-proxy-1 | 41.4 | 78.8 | 304.3 | 739.5 |
| kuntur-redis-1 | 5.8 | 18.0 | 29.9 | 31.5 |
| kuntur-simulador-1 | 8.8 | 25.2 | 71.9 | 36.2 |
| kuntur-worker-1 | 14.2 | 78.4 | 96.5 | 184.7 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
