# Resumen de la corrida

- Peticiones/s en régimen: 352.7
- Errores en régimen: 2757 de 317406 (0.869 %); 4xx inesperados: 324

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 137746 | 2.0 | 80.4 | 2171.8 | 200 / 500 | False |
| Mapa de asientos | 44230 | 397.8 | 5881.3 | 10881.6 | 300 / 800 | False |
| Apartar | 7061 | 556.4 | 5383.7 | 10728.1 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 5252 | 2321.2 | 12262.9 | 14466.0 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 69482 | 1.7 | 7.8 | 18.7 | 15017.4 | 1 | 0.001 | {'500 ERROR_INTERNO': 1} |
| GET /compras/{id} | 5245 | 584.6 | 5097.2 | 10207.1 | 14416.4 | 58 | 1.106 | {'502': 46, '504 ERROR_INTERNO': 10, '500 ERROR_INTERNO': 2} |
| GET /eventos | 7182 | 234.1 | 5296.7 | 11500.0 | 23483.1 | 154 | 2.144 | {'502': 151, '500 ERROR_INTERNO': 3} |
| GET /filas/{ambito}/estado | 69451 | 1.6 | 7.5 | 16.8 | 13523.0 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 5720 | 304.7 | 7003.9 | 11929.6 | 14976.1 | 234 | 4.091 | {'502': 212, '504 ERROR_INTERNO': 13, '500 ERROR_INTERNO': 9} |
| GET /funciones/{id} | 29745 | 2.5 | 1493.5 | 6982.7 | 15029.4 | 11 | 0.037 | {'500 ERROR_INTERNO': 11} |
| GET /funciones/{id}/mapa | 45103 | 397.8 | 5881.3 | 10881.6 | 15019.7 | 873 | 1.936 | {'502': 690, '403 PASE_REQUERIDO': 324, '504 ERROR_INTERNO': 127, '500 ERROR_INTERNO': 56} |
| GET /peliculas/{id} | 29784 | 1.8 | 11.2 | 899.4 | 15005.7 | 3 | 0.01 | {'500 ERROR_INTERNO': 3} |
| GET /sedes | 8750 | 11.8 | 35.8 | 63.9 | 2532.3 | 0 | 0.0 | {} |
| GET /yo/entradas | 5087 | 401.5 | 4928.5 | 9700.5 | 14823.0 | 62 | 1.219 | {'502': 40, '504 ERROR_INTERNO': 15, '500 ERROR_INTERNO': 7} |
| POST /apartados | 7117 | 556.4 | 5383.7 | 10728.1 | 14810.8 | 56 | 0.787 | {'409 ASIENTO_NO_DISPONIBLE': 264, '502': 36, '504 ERROR_INTERNO': 20} |
| POST /compras | 6575 | 549.5 | 5590.8 | 10403.0 | 14811.9 | 103 | 1.567 | {'502': 77, '504 ERROR_INTERNO': 14, '500 ERROR_INTERNO': 12} |
| POST /compras/{id}/pagos | 5871 | 2321.2 | 12262.9 | 14466.0 | 15025.4 | 619 | 10.543 | {'504 ERROR_INTERNO': 486, '502': 120, '500 ERROR_INTERNO': 13} |
| POST /filas/{ambito}/turnos | 8991 | 285.5 | 5702.5 | 10732.8 | 14917.7 | 443 | 4.927 | {'502': 415, '504 ERROR_INTERNO': 19, '500 ERROR_INTERNO': 9} |
| POST /funciones/{id}/sugerencias | 7432 | 378.9 | 5958.9 | 10799.7 | 14914.1 | 140 | 1.884 | {'502': 100, '504 ERROR_INTERNO': 29, '500 ERROR_INTERNO': 11} |
| POST simulador /pasarela/v1/tokens | 5871 | 9.9 | 45.8 | 123.5 | 679.8 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "sin_funcion": 12,
    "completada": 6149,
    "error": 2908,
    "sin_asientos": 181
  },
  "detalle_no_completadas": {
    "error:fila": 1855,
    "error:POST /compras/{id}/pagos": 619,
    "sin_asientos:SIN_BLOQUE": 178,
    "error:POST /funciones/{id}/sugerencias": 140,
    "error:POST /compras": 103,
    "error:GET /yo/entradas": 62,
    "error:GET /compras/{id}": 58,
    "error:POST /apartados": 56,
    "sin_funcion": 12,
    "error:GET /funciones/{id}": 11,
    "error:GET /peliculas/{id}": 3,
    "sin_asientos:409_x3": 3,
    "error:GET /cartelera": 1
  },
  "llegaron_a_pagar": 6888,
  "completadas": 6268,
  "completadas_pct_de_los_que_pagaron": 91.0,
  "completadas_terminadas_en_los_15_min": 5142,
  "compras_por_estado_final": {
    "completada": 6268,
    "": 619,
    "cobrada": 1
  },
  "peticiones_por_recorrido_media": 38.4,
  "duracion_recorrido_completado_s": {
    "p50": 260.5,
    "p95": 335.9
  },
  "medios": {
    "yape": 3432,
    "tarjeta": 3456
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1607,
  "simultaneas_regimen_p50": 1439.0,
  "simultaneas_regimen_min": 360,
  "simultaneas_regimen_max": 1607,
  "usuarios_activos_regimen_p50": 2239.0,
  "usuarios_activos_max": 2795,
  "conexiones_abiertas_total": 7385,
  "cierres_por_motivo": {
    "cliente": 7129,
    "fin_pase_vencido": 238,
    "servidor_cerro": 18
  },
  "reconexiones_por_motivo": {
    "http_500": 3,
    "conexion_ClientPayloadError": 18,
    "http_502": 151
  },
  "resincronizar_por_motivo": {
    "conexion": 7385
  },
  "fin_por_motivo": {
    "pase_vencido": 238
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 17456,
  "entregas_medidas": 158588,
  "desde_respuesta_ms": {
    "p50": 485.0,
    "p95": 529.0,
    "p99": 1232.0,
    "max": 19187.0
  },
  "desde_envio_ms": {
    "p50": 1015.0,
    "p95": 5415.0,
    "p99": 11073.0,
    "max": 23338.0
  },
  "receptores_esperados": 156074,
  "recibidos_en_2s_pct": 99.172,
  "p99_contando_no_recibidos_ms": 1355.0,
  "cambios_por_mensaje": {
    "max": 9,
    "pct_mensajes_con_mas_de_3": 9.575
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 23.0,
      "p95": 29.9,
      "max": 38.0
    },
    "1": {
      "p50": 23.0,
      "p95": 30.0,
      "max": 38.0
    },
    "2": {
      "p50": 23.0,
      "p95": 30.0,
      "max": 40.0
    },
    "3": {
      "p50": 23.0,
      "p95": 30.0,
      "max": 38.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 85.5,
    "p95": 94.1,
    "max": 98.3
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 152.7 | 202.3 | 211.3 | 381.1 |
| kuntur-api-2-1 | 151.5 | 203.4 | 212.5 | 320.3 |
| kuntur-correo-1 | 6.1 | 14.6 | 24.1 | 50.2 |
| kuntur-db-1 | 120.0 | 194.2 | 255.1 | 595.8 |
| kuntur-proxy-1 | 36.9 | 49.4 | 53.7 | 287.2 |
| kuntur-redis-1 | 13.4 | 20.9 | 23.0 | 24.1 |
| kuntur-simulador-1 | 21.1 | 54.5 | 78.8 | 67.7 |
| kuntur-worker-1 | 68.4 | 96.1 | 100.2 | 128.6 |
