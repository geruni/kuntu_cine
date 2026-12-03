# Resumen de la corrida

- Peticiones/s en régimen: 2116.8
- Errores en régimen: 57892 de 2540202 (2.279 %); 4xx inesperados: 72

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 0 | sin datos | sin datos | sin datos | 200 / 500 | sin datos |
| Mapa de asientos | 15563 | 29.9 | 3806.5 | 7506.8 | 300 / 800 | False |
| Apartar | 1760 | 49.5 | 3423.2 | 7598.1 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1494 | 211.9 | 11762.9 | 14142.1 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /compras/{id} | 1496 | 64.0 | 4104.3 | 7270.8 | 14035.5 | 13 | 0.869 | {'502': 11, '504 ERROR_INTERNO': 2} |
| GET /eventos | 4434 | 6.3 | 2148.0 | 10438.2 | 31530.2 | 141 | 3.18 | {'502': 141} |
| GET /filas/{ambito}/estado | 2429342 | 0.6 | 7.6 | 34.7 | 15003.0 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 21890 | 748.4 | 14878.7 | 27332.6 | 30079.6 | 14064 | 64.249 | {'502': 10115, '504 ERROR_INTERNO': 3726, '0': 223} |
| GET /funciones/{id}/mapa | 16003 | 29.9 | 3806.5 | 7506.8 | 26077.6 | 440 | 2.749 | {'502': 377, '403 PASE_REQUERIDO': 72, '504 ERROR_INTERNO': 63} |
| GET /yo/entradas | 1481 | 35.5 | 3266.0 | 6542.8 | 13459.6 | 23 | 1.553 | {'502': 23} |
| POST /apartados | 1774 | 49.5 | 3423.2 | 7598.1 | 12755.8 | 14 | 0.789 | {'409 ASIENTO_NO_DISPONIBLE': 99, '502': 13, '504 ERROR_INTERNO': 1} |
| POST /compras | 1661 | 54.1 | 3905.8 | 7829.3 | 14178.3 | 27 | 1.626 | {'502': 21, '504 ERROR_INTERNO': 6} |
| POST /compras/{id}/pagos | 1634 | 211.9 | 11762.9 | 14142.1 | 15243.8 | 140 | 8.568 | {'504 ERROR_INTERNO': 109, '502': 31} |
| POST /filas/{ambito}/turnos | 54469 | 5671.6 | 15792.0 | 28063.9 | 28956.9 | 42969 | 78.887 | {'502': 33275, '504 ERROR_INTERNO': 9279, '0': 415} |
| POST /funciones/{id}/sugerencias | 4384 | 17.3 | 1566.9 | 5962.7 | 14249.7 | 61 | 1.391 | {'502': 51, '504 ERROR_INTERNO': 10} |
| POST simulador /pasarela/v1/tokens | 1634 | 12.9 | 271.1 | 857.4 | 1673.6 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20000,
  "por_resultado": {
    "error": 15965,
    "completada": 1458,
    "sin_asientos": 2577
  },
  "detalle_no_completadas": {
    "error:fila": 10878,
    "error:POST /filas/{ambito}/turnos": 3500,
    "sin_asientos:SIN_BLOQUE": 2574,
    "error:GET /filas/{ambito}/turnos/mio": 1309,
    "error:POST /compras/{id}/pagos": 140,
    "error:POST /funciones/{id}/sugerencias": 61,
    "error:POST /compras": 27,
    "error:GET /yo/entradas": 23,
    "error:POST /apartados": 14,
    "error:GET /compras/{id}": 13,
    "sin_asientos:409_x3": 3
  },
  "llegaron_a_pagar": 1634,
  "completadas": 1494,
  "completadas_pct_de_los_que_pagaron": 91.43,
  "completadas_terminadas_en_los_15_min": 1494,
  "compras_por_estado_final": {
    "completada": 1494,
    "": 140
  },
  "peticiones_por_recorrido_media": 131.9,
  "duracion_recorrido_completado_s": {
    "p50": 384.0,
    "p95": 574.2
  },
  "medios": {
    "yape": 797,
    "tarjeta": 837
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1269,
  "simultaneas_regimen_p50": 166.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1269,
  "usuarios_activos_regimen_p50": 12578.0,
  "usuarios_activos_max": 19096,
  "conexiones_abiertas_total": 4313,
  "cierres_por_motivo": {
    "cliente": 4260,
    "fin_pase_vencido": 53
  },
  "reconexiones_por_motivo": {
    "http_502": 141
  },
  "resincronizar_por_motivo": {
    "conexion": 4313
  },
  "fin_por_motivo": {
    "pase_vencido": 53
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 4073,
  "entregas_medidas": 131591,
  "desde_respuesta_ms": {
    "p50": 499.0,
    "p95": 535.0,
    "p99": 866.0,
    "max": 14098.0
  },
  "desde_envio_ms": {
    "p50": 555.0,
    "p95": 3327.0,
    "p99": 7649.0,
    "max": 18895.0
  },
  "receptores_esperados": 130154,
  "recibidos_en_2s_pct": 99.439,
  "p99_contando_no_recibidos_ms": 882.0,
  "cambios_por_mensaje": {
    "max": 11,
    "pct_mensajes_con_mas_de_3": 25.23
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
| kuntur-api-1-1 | 44.0 | 171.0 | 189.8 | 392.5 |
| kuntur-api-2-1 | 45.1 | 168.8 | 190.8 | 324.5 |
| kuntur-correo-1 | 1.4 | 8.0 | 19.6 | 46.0 |
| kuntur-db-1 | 29.6 | 115.4 | 154.7 | 496.5 |
| kuntur-proxy-1 | 34.7 | 67.2 | 313.4 | 757.3 |
| kuntur-redis-1 | 5.8 | 22.9 | 38.6 | 29.4 |
| kuntur-simulador-1 | 8.3 | 27.6 | 78.0 | 58.6 |
| kuntur-worker-1 | 16.9 | 79.7 | 92.5 | 172.8 |
