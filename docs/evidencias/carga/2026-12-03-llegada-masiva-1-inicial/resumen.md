# Resumen de la corrida

- Peticiones/s en régimen: 2423.5
- Errores en régimen: 42286 de 2908154 (1.454 %); 4xx inesperados: 21

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 0 | sin datos | sin datos | sin datos | 200 / 500 | sin datos |
| Mapa de asientos | 14272 | 25.4 | 2693.1 | 6475.5 | 300 / 800 | False |
| Apartar | 1332 | 39.5 | 266.8 | 1254.5 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1310 | 214.4 | 3605.4 | 5307.3 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /compras/{id} | 1310 | 64.3 | 1125.4 | 1707.4 | 3174.9 | 0 | 0.0 | {} |
| GET /eventos | 4993 | 5.6 | 337.8 | 8816.7 | 20834.8 | 446 | 8.933 | {'502': 446} |
| GET /filas/{ambito}/estado | 2812969 | 0.5 | 5.0 | 29.3 | 15000.9 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 21085 | 1505.3 | 16998.3 | 19814.3 | 30716.9 | 12545 | 59.497 | {'502': 8777, '504 ERROR_INTERNO': 3755, '0': 13} |
| GET /funciones/{id}/mapa | 14604 | 25.4 | 2693.1 | 6475.5 | 16661.8 | 332 | 2.273 | {'502': 319, '403 PASE_REQUERIDO': 21, '504 ERROR_INTERNO': 13} |
| GET /yo/entradas | 1310 | 84.7 | 5731.9 | 6378.7 | 8992.2 | 0 | 0.0 | {} |
| POST /apartados | 1344 | 39.5 | 266.8 | 1254.5 | 9738.8 | 12 | 0.893 | {'409 ASIENTO_NO_DISPONIBLE': 22, '502': 12} |
| POST /compras | 1310 | 40.8 | 769.1 | 1661.1 | 3952.8 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 1310 | 214.4 | 3605.4 | 5307.3 | 8248.5 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 42036 | 7067.3 | 14176.3 | 16238.6 | 28952.4 | 28909 | 68.772 | {'502': 22705, '504 ERROR_INTERNO': 6204} |
| POST /funciones/{id}/sugerencias | 4573 | 16.5 | 399.1 | 1296.5 | 14447.3 | 42 | 0.918 | {'502': 37, '504 ERROR_INTERNO': 5} |
| POST simulador /pasarela/v1/tokens | 1310 | 9.9 | 358.3 | 2024.4 | 4084.6 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20000,
  "por_resultado": {
    "error": 15497,
    "sin_asientos": 3193,
    "completada": 1310
  },
  "detalle_no_completadas": {
    "error:fila": 12811,
    "sin_asientos:SIN_BLOQUE": 3193,
    "error:POST /filas/{ambito}/turnos": 1873,
    "error:GET /filas/{ambito}/turnos/mio": 759,
    "error:POST /funciones/{id}/sugerencias": 42,
    "error:POST /apartados": 12
  },
  "llegaron_a_pagar": 1310,
  "completadas": 1310,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 1310,
  "compras_por_estado_final": {
    "completada": 1310
  },
  "peticiones_por_recorrido_media": 150.2,
  "duracion_recorrido_completado_s": {
    "p50": 336.8,
    "p95": 438.7
  },
  "medios": {
    "yape": 701,
    "tarjeta": 609
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1405,
  "simultaneas_regimen_p50": 166.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1405,
  "usuarios_activos_regimen_p50": 14556.0,
  "usuarios_activos_max": 21621,
  "conexiones_abiertas_total": 4553,
  "cierres_por_motivo": {
    "cliente": 4543,
    "fin_pase_vencido": 10
  },
  "reconexiones_por_motivo": {
    "http_502": 446
  },
  "resincronizar_por_motivo": {
    "conexion": 4553
  },
  "fin_por_motivo": {
    "pase_vencido": 10
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 3205,
  "entregas_medidas": 139624,
  "desde_respuesta_ms": {
    "p50": 500.0,
    "p95": 512.0,
    "p99": 656.0,
    "max": 3477.0
  },
  "desde_envio_ms": {
    "p50": 539.0,
    "p95": 756.0,
    "p99": 1527.0,
    "max": 10233.0
  },
  "receptores_esperados": 138741,
  "recibidos_en_2s_pct": 99.996,
  "p99_contando_no_recibidos_ms": 656.0,
  "cambios_por_mensaje": {
    "max": 11,
    "pct_mensajes_con_mas_de_3": 31.8
  }
}
```

## CPU del generador

```json
{}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 37.9 | 173.1 | 190.8 | 419.0 |
| kuntur-api-2-1 | 38.0 | 166.0 | 187.9 | 404.9 |
| kuntur-correo-1 | 1.0 | 7.0 | 16.4 | 52.7 |
| kuntur-db-1 | 24.6 | 108.4 | 191.7 | 461.1 |
| kuntur-proxy-1 | 35.1 | 68.0 | 321.1 | 755.8 |
| kuntur-redis-1 | 3.6 | 13.0 | 21.7 | 25.3 |
| kuntur-simulador-1 | 6.8 | 20.7 | 55.5 | 30.0 |
| kuntur-worker-1 | 11.9 | 80.6 | 96.3 | 167.4 |
