# Resumen de la corrida

- Peticiones/s en régimen: 2197.8
- Errores en régimen: 61726 de 2637347 (2.34 %); 4xx inesperados: 33

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 0 | sin datos | sin datos | sin datos | 200 / 500 | sin datos |
| Mapa de asientos | 13675 | 33.8 | 2939.4 | 6602.5 | 300 / 800 | False |
| Apartar | 1360 | 50.7 | 1765.1 | 3582.6 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1300 | 460.0 | 9091.0 | 12083.4 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /compras/{id} | 1300 | 129.6 | 2316.3 | 3405.2 | 5728.8 | 0 | 0.0 | {} |
| GET /eventos | 4282 | 6.8 | 3052.2 | 16819.6 | 36000.1 | 199 | 4.647 | {'502': 199} |
| GET /filas/{ambito}/estado | 2526250 | 0.6 | 31.2 | 310.3 | 15682.4 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 23666 | 1239.9 | 14579.5 | 20715.3 | 22483.7 | 16039 | 67.772 | {'502': 10168, '503 ERROR_INTERNO': 3958, '504 ERROR_INTERNO': 1913} |
| GET /funciones/{id}/mapa | 14024 | 33.8 | 2939.4 | 6602.5 | 15444.2 | 349 | 2.489 | {'502': 258, '503 ERROR_INTERNO': 78, '403 PASE_REQUERIDO': 33, '504 ERROR_INTERNO': 13} |
| GET /yo/entradas | 1300 | 77.2 | 1987.2 | 3552.8 | 6731.7 | 0 | 0.0 | {} |
| POST /apartados | 1363 | 50.7 | 1765.1 | 3582.6 | 9088.7 | 3 | 0.22 | {'409 ASIENTO_NO_DISPONIBLE': 60, '502': 3} |
| POST /compras | 1300 | 54.2 | 2475.7 | 4866.1 | 8552.4 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 1300 | 460.0 | 9091.0 | 12083.4 | 16917.4 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 57120 | 9978.3 | 16508.1 | 22273.0 | 24789.1 | 45123 | 78.997 | {'502': 31523, '503 ERROR_INTERNO': 10505, '504 ERROR_INTERNO': 3095} |
| POST /funciones/{id}/sugerencias | 4142 | 18.8 | 1328.7 | 3738.4 | 15499.6 | 13 | 0.314 | {'502': 8, '503 ERROR_INTERNO': 5} |
| POST simulador /pasarela/v1/tokens | 1300 | 48.3 | 3462.7 | 5105.8 | 6762.8 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20000,
  "por_resultado": {
    "error": 15924,
    "sin_asientos": 2776,
    "completada": 1300
  },
  "detalle_no_completadas": {
    "error:fila": 11688,
    "error:POST /filas/{ambito}/turnos": 3003,
    "sin_asientos:SIN_BLOQUE": 2775,
    "error:GET /filas/{ambito}/turnos/mio": 1217,
    "error:POST /funciones/{id}/sugerencias": 13,
    "error:POST /apartados": 3,
    "sin_asientos:409_x3": 1
  },
  "llegaron_a_pagar": 1300,
  "completadas": 1300,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 1300,
  "compras_por_estado_final": {
    "completada": 1300
  },
  "peticiones_por_recorrido_media": 137.7,
  "duracion_recorrido_completado_s": {
    "p50": 341.2,
    "p95": 451.8
  },
  "medios": {
    "yape": 632,
    "tarjeta": 668
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1299,
  "simultaneas_regimen_p50": 149.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1299,
  "usuarios_activos_regimen_p50": 13291.0,
  "usuarios_activos_max": 19289,
  "conexiones_abiertas_total": 4092,
  "cierres_por_motivo": {
    "cliente": 4069,
    "fin_pase_vencido": 23
  },
  "reconexiones_por_motivo": {
    "http_502": 199
  },
  "resincronizar_por_motivo": {
    "conexion": 4092
  },
  "fin_por_motivo": {
    "pase_vencido": 23
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 3202,
  "entregas_medidas": 130067,
  "desde_respuesta_ms": {
    "p50": 500.0,
    "p95": 607.0,
    "p99": 1052.0,
    "max": 5977.0
  },
  "desde_envio_ms": {
    "p50": 549.0,
    "p95": 2084.0,
    "p99": 3816.3,
    "max": 9995.0
  },
  "receptores_esperados": 128955,
  "recibidos_en_2s_pct": 99.902,
  "p99_contando_no_recibidos_ms": 1054.0,
  "cambios_por_mensaje": {
    "max": 10,
    "pct_mensajes_con_mas_de_3": 33.741
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 24.0,
      "p95": 67.8,
      "max": 87.9
    },
    "1": {
      "p50": 25.0,
      "p95": 65.9,
      "max": 86.9
    },
    "2": {
      "p50": 24.0,
      "p95": 66.8,
      "max": 89.8
    },
    "3": {
      "p50": 24.0,
      "p95": 65.1,
      "max": 88.8
    }
  },
  "segundos_con_algun_proceso_sobre_80": 20,
  "pc_entera_pct": {
    "p50": 24.3,
    "p95": 100.0,
    "max": 100.0
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 47.3 | 220.2 | 277.9 | 623.5 |
| kuntur-api-2-1 | 46.4 | 207.6 | 265.8 | 584.2 |
| kuntur-correo-1 | 1.3 | 7.7 | 19.4 | 45.8 |
| kuntur-db-1 | 29.3 | 123.7 | 184.6 | 498.5 |
| kuntur-proxy-1 | 36.9 | 74.3 | 228.2 | 779.6 |
| kuntur-redis-1 | 5.5 | 19.5 | 40.6 | 27.5 |
| kuntur-simulador-1 | 7.8 | 29.3 | 48.1 | 48.5 |
| kuntur-worker-1 | 14.5 | 89.8 | 97.9 | 181.4 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
