# Resumen de la corrida

- Peticiones/s en régimen: 2026.1
- Errores en régimen: 68321 de 2431296 (2.81 %); 4xx inesperados: 9

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 0 | sin datos | sin datos | sin datos | 200 / 500 | sin datos |
| Mapa de asientos | 13056 | 23.5 | 243.1 | 4876.4 | 300 / 800 | False |
| Apartar | 1379 | 39.3 | 332.0 | 971.5 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1362 | 126.1 | 920.0 | 2320.7 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /compras/{id} | 1362 | 38.2 | 305.6 | 684.9 | 1087.4 | 0 | 0.0 | {} |
| GET /eventos | 3933 | 5.8 | 304.5 | 10153.7 | 33563.9 | 256 | 6.509 | {'502': 256} |
| GET /filas/{ambito}/estado | 2316507 | 0.5 | 2.5 | 12.8 | 15014.0 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 23867 | 138.3 | 14499.3 | 22422.0 | 30198.4 | 17057 | 71.467 | {'502': 13085, '504 ERROR_INTERNO': 3528, '0': 373, '503 ERROR_INTERNO': 71} |
| GET /funciones/{id}/mapa | 13287 | 23.5 | 243.1 | 4876.4 | 28936.8 | 231 | 1.739 | {'502': 174, '504 ERROR_INTERNO': 38, '503 ERROR_INTERNO': 16, '403 PASE_REQUERIDO': 9, '0': 3} |
| GET /yo/entradas | 1362 | 23.3 | 239.9 | 519.0 | 811.5 | 0 | 0.0 | {} |
| POST /apartados | 1380 | 39.3 | 332.0 | 971.5 | 7389.8 | 1 | 0.072 | {'409 ASIENTO_NO_DISPONIBLE': 17, '502': 1} |
| POST /compras | 1362 | 36.8 | 256.2 | 748.2 | 1255.2 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 1362 | 126.1 | 920.0 | 2320.7 | 3230.3 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 61819 | 6418.2 | 18681.1 | 24600.2 | 30468.5 | 50763 | 82.116 | {'502': 41238, '504 ERROR_INTERNO': 7926, '0': 1057, '503 ERROR_INTERNO': 542} |
| POST /funciones/{id}/sugerencias | 3693 | 16.2 | 93.1 | 481.2 | 22085.3 | 13 | 0.352 | {'502': 11, '503 ERROR_INTERNO': 2} |
| POST simulador /pasarela/v1/tokens | 1362 | 6.1 | 43.5 | 117.0 | 762.0 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20000,
  "por_resultado": {
    "error": 16319,
    "completada": 1362,
    "sin_asientos": 2319
  },
  "detalle_no_completadas": {
    "error:fila": 10676,
    "error:POST /filas/{ambito}/turnos": 3944,
    "sin_asientos:SIN_BLOQUE": 2319,
    "error:GET /filas/{ambito}/turnos/mio": 1685,
    "error:POST /funciones/{id}/sugerencias": 13,
    "error:POST /apartados": 1
  },
  "llegaron_a_pagar": 1362,
  "completadas": 1362,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 1362,
  "compras_por_estado_final": {
    "completada": 1362
  },
  "peticiones_por_recorrido_media": 126.9,
  "duracion_recorrido_completado_s": {
    "p50": 354.9,
    "p95": 491.8
  },
  "medios": {
    "yape": 697,
    "tarjeta": 665
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1172,
  "simultaneas_regimen_p50": 136.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1172,
  "usuarios_activos_regimen_p50": 12132.0,
  "usuarios_activos_max": 17295,
  "conexiones_abiertas_total": 3695,
  "cierres_por_motivo": {
    "cliente": 3693,
    "fin_pase_vencido": 2
  },
  "reconexiones_por_motivo": {
    "http_502": 256
  },
  "resincronizar_por_motivo": {
    "conexion": 3695
  },
  "fin_por_motivo": {
    "pase_vencido": 2
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 3355,
  "entregas_medidas": 121078,
  "desde_respuesta_ms": {
    "p50": 500.0,
    "p95": 507.0,
    "p99": 545.0,
    "max": 983.0
  },
  "desde_envio_ms": {
    "p50": 538.0,
    "p95": 771.0,
    "p99": 1353.0,
    "max": 7879.0
  },
  "receptores_esperados": 120062,
  "recibidos_en_2s_pct": 100.0,
  "p99_contando_no_recibidos_ms": 545.0,
  "cambios_por_mensaje": {
    "max": 11,
    "pct_mensajes_con_mas_de_3": 30.871
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 21.0,
      "p95": 51.1,
      "max": 85.9
    },
    "1": {
      "p50": 22.0,
      "p95": 53.9,
      "max": 93.8
    },
    "2": {
      "p50": 22.0,
      "p95": 53.9,
      "max": 93.9
    },
    "3": {
      "p50": 22.0,
      "p95": 54.9,
      "max": 92.8
    }
  },
  "segundos_con_algun_proceso_sobre_80": 16,
  "pc_entera_pct": {
    "p50": 23.2,
    "p95": 91.7,
    "max": 100.0
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 37.4 | 163.7 | 192.9 | 360.9 |
| kuntur-api-2-1 | 36.2 | 165.4 | 200.7 | 295.2 |
| kuntur-correo-1 | 1.0 | 7.2 | 21.2 | 47.2 |
| kuntur-db-1 | 23.5 | 82.5 | 158.8 | 438.7 |
| kuntur-proxy-1 | 32.7 | 65.4 | 291.2 | 723.0 |
| kuntur-redis-1 | 5.4 | 24.8 | 35.9 | 34.9 |
| kuntur-simulador-1 | 6.9 | 23.1 | 47.3 | 33.1 |
| kuntur-worker-1 | 11.8 | 70.8 | 92.7 | 189.8 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
