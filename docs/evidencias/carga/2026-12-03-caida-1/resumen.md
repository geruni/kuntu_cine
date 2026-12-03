# Resumen de la corrida

- Peticiones/s en régimen: 341.4
- Errores en régimen: 3367 de 307289 (1.096 %); 4xx inesperados: 136

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 137723 | 1.0 | 11.2 | 800.9 | 200 / 500 | False |
| Mapa de asientos | 27316 | 108.6 | 4572.4 | 8943.2 | 300 / 800 | False |
| Apartar | 4099 | 131.5 | 3992.6 | 7775.9 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 3674 | 768.0 | 9551.6 | 13439.0 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 69551 | 0.9 | 2.3 | 7.0 | 21892.1 | 1 | 0.001 | {'0': 1} |
| GET /compras/{id} | 3674 | 123.6 | 2344.4 | 5327.1 | 14250.7 | 173 | 4.709 | {'502': 168, '503 ERROR_INTERNO': 3, '0': 2} |
| GET /eventos | 5092 | 162.4 | 4084.5 | 8603.3 | 22641.0 | 158 | 3.103 | {'502': 119, '0': 39, '403 PASE_REQUERIDO': 1} |
| GET /filas/{ambito}/estado | 95811 | 0.7 | 1.6 | 3.7 | 14103.3 | 3 | 0.003 | {'503 ERROR_INTERNO': 2, '0': 1} |
| GET /filas/{ambito}/turnos/mio | 3299 | 269.7 | 4899.3 | 8855.8 | 14433.8 | 631 | 19.127 | {'502': 621, '504 ERROR_INTERNO': 5, '0': 5} |
| GET /funciones/{id} | 29699 | 1.1 | 439.7 | 4792.9 | 22121.4 | 4 | 0.013 | {'0': 3, '503 ERROR_INTERNO': 1} |
| GET /funciones/{id}/mapa | 28075 | 108.6 | 4572.4 | 8943.2 | 14946.2 | 759 | 2.703 | {'502': 680, '403 PASE_REQUERIDO': 135, '504 ERROR_INTERNO': 44, '0': 32, '503 ERROR_INTERNO': 3} |
| GET /peliculas/{id} | 29730 | 1.0 | 3.8 | 204.3 | 15002.1 | 2 | 0.007 | {'0': 2} |
| GET /sedes | 8750 | 5.6 | 11.7 | 23.8 | 293.6 | 0 | 0.0 | {} |
| GET /yo/entradas | 3501 | 114.4 | 4062.6 | 10229.7 | 14898.2 | 57 | 1.628 | {'502': 39, '504 ERROR_INTERNO': 13, '0': 5} |
| POST /apartados | 4224 | 131.5 | 3992.6 | 7775.9 | 13865.6 | 125 | 2.959 | {'502': 122, '409 ASIENTO_NO_DISPONIBLE': 83, '503 ERROR_INTERNO': 2, '504 ERROR_INTERNO': 1} |
| POST /compras | 4138 | 116.5 | 3346.8 | 7767.4 | 13641.6 | 122 | 2.948 | {'502': 112, '0': 7, '504 ERROR_INTERNO': 3} |
| POST /compras/{id}/pagos | 3950 | 768.0 | 9551.6 | 13439.0 | 14941.7 | 276 | 6.987 | {'502': 178, '504 ERROR_INTERNO': 94, '0': 2, '503 ERROR_INTERNO': 2} |
| POST /filas/{ambito}/turnos | 9269 | 16.4 | 3264.3 | 9843.2 | 14923.2 | 706 | 7.617 | {'502': 620, '504 ERROR_INTERNO': 44, '503 ERROR_INTERNO': 29, '0': 13} |
| POST /funciones/{id}/sugerencias | 4504 | 80.5 | 4488.6 | 8214.5 | 14192.8 | 278 | 6.172 | {'502': 268, '504 ERROR_INTERNO': 7, '0': 2, '503 ERROR_INTERNO': 1} |
| POST simulador /pasarela/v1/tokens | 4022 | 4.7 | 16.7 | 49.5 | 4129.9 | 72 | 1.79 | {'500': 72} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "completada": 3444,
    "sin_funcion": 17,
    "error": 5786,
    "sin_asientos": 3
  },
  "detalle_no_completadas": {
    "error:fila": 4676,
    "error:POST /funciones/{id}/sugerencias": 278,
    "error:POST /compras/{id}/pagos": 276,
    "error:GET /compras/{id}": 173,
    "error:POST /apartados": 125,
    "error:POST /compras": 122,
    "error:POST simulador /pasarela/v1/tokens": 72,
    "error:GET /yo/entradas": 57,
    "sin_funcion": 17,
    "error:GET /funciones/{id}": 4,
    "error:GET /peliculas/{id}": 2,
    "sin_asientos:SIN_BLOQUE": 2,
    "sin_asientos:409_x3": 1,
    "error:GET /cartelera": 1
  },
  "llegaron_a_pagar": 4022,
  "completadas": 3673,
  "completadas_pct_de_los_que_pagaron": 91.32,
  "completadas_terminadas_en_los_15_min": 3673,
  "compras_por_estado_final": {
    "completada": 3673,
    "": 348,
    "cobrada": 1
  },
  "peticiones_por_recorrido_media": 36.5,
  "duracion_recorrido_completado_s": {
    "p50": 239.2,
    "p95": 313.1
  },
  "medios": {
    "yape": 1985,
    "tarjeta": 2037
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1566,
  "simultaneas_regimen_p50": 1035.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1566,
  "usuarios_activos_regimen_p50": 1816.0,
  "usuarios_activos_max": 2599,
  "conexiones_abiertas_total": 5290,
  "cierres_por_motivo": {
    "cliente": 4424,
    "fin_pase_vencido": 88,
    "servidor_cerro": 778
  },
  "reconexiones_por_motivo": {
    "conexion_ClientPayloadError": 777,
    "http_502": 119,
    "tiempo_agotado": 39,
    "http_403": 1
  },
  "resincronizar_por_motivo": {
    "conexion": 5290
  },
  "fin_por_motivo": {
    "pase_vencido": 88
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 10427,
  "entregas_medidas": 83267,
  "desde_respuesta_ms": {
    "p50": 496.0,
    "p95": 510.0,
    "p99": 727.0,
    "max": 15198.0
  },
  "desde_envio_ms": {
    "p50": 649.0,
    "p95": 4330.0,
    "p99": 7724.0,
    "max": 21651.0
  },
  "receptores_esperados": 81682,
  "recibidos_en_2s_pct": 99.641,
  "p99_contando_no_recibidos_ms": 742.2,
  "cambios_por_mensaje": {
    "max": 8,
    "pct_mensajes_con_mas_de_3": 9.472
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 12.0,
      "p95": 23.0,
      "max": 51.9
    },
    "1": {
      "p50": 12.0,
      "p95": 22.9,
      "max": 51.9
    },
    "2": {
      "p50": 12.0,
      "p95": 23.0,
      "max": 56.9
    },
    "3": {
      "p50": 12.0,
      "p95": 23.0,
      "max": 50.9
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 36.9,
    "p95": 82.4,
    "max": 95.3
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 84.8 | 206.7 | 214.3 | 387.4 |
| kuntur-api-2-1 | 66.0 | 193.8 | 213.4 | 303.4 |
| kuntur-correo-1 | 2.5 | 9.1 | 16.0 | 49.6 |
| kuntur-db-1 | 57.3 | 138.2 | 221.2 | 566.5 |
| kuntur-proxy-1 | 20.5 | 39.0 | 67.9 | 299.5 |
| kuntur-redis-1 | 7.4 | 14.6 | 21.0 | 20.7 |
| kuntur-simulador-1 | 11.5 | 30.5 | 70.6 | 62.6 |
| kuntur-worker-1 | 38.5 | 99.3 | 102.2 | 113.1 |
