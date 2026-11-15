# Resumen de la corrida

- Peticiones/s en régimen: 244.3
- Errores en régimen: 12894 de 219845 (5.865 %); 4xx inesperados: 1008

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 124617 | 80.1 | 771.0 | 19014.6 | 200 / 500 | False |
| Mapa de asientos | 40836 | 541.3 | 23861.8 | 28964.6 | 300 / 800 | False |
| Apartar | 5814 | 539.7 | 23582.9 | 28829.4 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1849 | 20352.5 | 38135.1 | 39977.9 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 63578 | 77.6 | 241.4 | 793.3 | 30324.5 | 108 | 0.17 | {'500 ERROR_INTERNO': 90, '0': 18} |
| GET /compras/{id} | 1806 | 763.0 | 23112.5 | 28691.7 | 30476.5 | 176 | 9.745 | {'500 ERROR_INTERNO': 152, '0': 24} |
| GET /eventos | 10517 | 10115.8 | 31722.8 | 40644.1 | 44976.5 | 1897 | 18.037 | {'500 ERROR_INTERNO': 1636, '0': 261, '403 PASE_REQUERIDO': 124} |
| GET /funciones/{id} | 26744 | 94.2 | 16333.5 | 26805.9 | 30819.5 | 1142 | 4.27 | {'500 ERROR_INTERNO': 946, '0': 196} |
| GET /funciones/{id}/mapa | 45699 | 541.3 | 23861.8 | 28964.6 | 30776.5 | 4863 | 10.641 | {'500 ERROR_INTERNO': 3940, '0': 923, '403 PASE_REQUERIDO': 881} |
| GET /peliculas/{id} | 27007 | 78.2 | 523.2 | 16131.9 | 30314.0 | 211 | 0.781 | {'500 ERROR_INTERNO': 175, '0': 36} |
| GET /sedes | 8750 | 82.6 | 311.9 | 745.8 | 26924.9 | 1 | 0.011 | {'500 ERROR_INTERNO': 1} |
| GET /yo/entradas | 1599 | 976.1 | 24353.9 | 28865.0 | 30593.1 | 166 | 10.381 | {'500 ERROR_INTERNO': 138, '0': 28} |
| POST /apartados | 6455 | 539.7 | 23582.9 | 28829.4 | 30426.6 | 641 | 9.93 | {'409 ASIENTO_NO_DISPONIBLE': 657, '500 ERROR_INTERNO': 529, '0': 112, '422 ASIENTO_AISLADO': 3} |
| POST /api/prueba/pases (en lugar del turno) | 6967 | 81.7 | 172.3 | 539.8 | 29537.3 | 9 | 0.129 | {'500 ERROR_INTERNO': 9} |
| POST /compras | 5063 | 658.8 | 24421.8 | 29090.6 | 30864.4 | 526 | 10.389 | {'500 ERROR_INTERNO': 420, '0': 105, '502': 1} |
| POST /compras/{id}/pagos | 4127 | 20352.5 | 38135.1 | 39977.9 | 40893.7 | 2278 | 55.197 | {'0': 1390, '500 ERROR_INTERNO': 887, '502': 1} |
| POST /funciones/{id}/sugerencias | 7406 | 459.5 | 23897.3 | 29166.3 | 30666.9 | 876 | 11.828 | {'500 ERROR_INTERNO': 701, '0': 174, '502': 1} |
| POST simulador /pasarela/v1/tokens | 4127 | 4.0 | 7.8 | 62.3 | 334.6 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "completada": 2882,
    "sin_funcion": 18,
    "error": 6304,
    "sin_asientos": 46
  },
  "detalle_no_completadas": {
    "error:POST /compras/{id}/pagos": 2354,
    "error:GET /funciones/{id}": 1167,
    "error:POST /funciones/{id}/sugerencias": 895,
    "error:POST /apartados": 662,
    "error:POST /compras": 540,
    "error:GET /peliculas/{id}": 217,
    "error:GET /compras/{id}": 182,
    "error:GET /yo/entradas": 167,
    "error:GET /cartelera": 108,
    "sin_asientos:SIN_BLOQUE": 39,
    "sin_funcion": 18,
    "error:POST /api/prueba/pases": 11,
    "sin_asientos:409_x3": 7,
    "error:GET /sedes": 1
  },
  "llegaron_a_pagar": 5585,
  "completadas": 3227,
  "completadas_pct_de_los_que_pagaron": 57.78,
  "completadas_terminadas_en_los_15_min": 1726,
  "compras_por_estado_final": {
    "completada": 3227,
    "": 2354,
    "cobrada": 4
  },
  "peticiones_por_recorrido_media": 27.2,
  "duracion_recorrido_completado_s": {
    "p50": 267.5,
    "p95": 338.2
  },
  "medios": {
    "yape": 2839,
    "tarjeta": 2746
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1675,
  "simultaneas_regimen_p50": 1263.5,
  "simultaneas_regimen_min": 371,
  "simultaneas_regimen_max": 1675,
  "usuarios_activos_regimen_p50": 1884.0,
  "usuarios_activos_max": 2252,
  "conexiones_abiertas_total": 9438,
  "cierres_por_motivo": {
    "cliente": 6926,
    "fin_pase_vencido": 406,
    "servidor_cerro": 2106
  },
  "reconexiones_por_motivo": {
    "tiempo_agotado": 832,
    "http_500": 1695,
    "conexion_ClientPayloadError": 1538,
    "http_403": 140
  },
  "resincronizar_por_motivo": {
    "conexion": 9438
  },
  "fin_por_motivo": {
    "pase_vencido": 406
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 15282,
  "entregas_medidas": 116168,
  "desde_respuesta_ms": {
    "p50": 489.0,
    "p95": 4743.0,
    "p99": 16373.9,
    "max": 29640.0
  },
  "desde_envio_ms": {
    "p50": 976.0,
    "p95": 21656.0,
    "p99": 27943.0,
    "max": 29984.0
  },
  "receptores_esperados": 118516,
  "recibidos_en_2s_pct": 87.219,
  "p99_contando_no_recibidos_ms": "infinito",
  "cambios_por_mensaje": {
    "max": 9,
    "pct_mensajes_con_mas_de_3": 8.592
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 12.0,
      "p95": 16.1,
      "max": 28.0
    },
    "1": {
      "p50": 12.0,
      "p95": 16.0,
      "max": 27.0
    },
    "2": {
      "p50": 12.0,
      "p95": 17.0,
      "max": 33.0
    },
    "3": {
      "p50": 12.0,
      "p95": 16.0,
      "max": 24.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 39.8,
    "p95": 54.1,
    "max": 85.5
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 193.0 | 229.6 | 231.8 | 527.0 |
| kuntur-correo-1 | 3.9 | 14.4 | 36.2 | 50.6 |
| kuntur-db-1 | 53.2 | 97.4 | 133.4 | 322.5 |
| kuntur-proxy-1 | 22.2 | 29.3 | 33.5 | 262.6 |
| kuntur-redis-1 | 8.5 | 13.4 | 15.5 | 17.1 |
| kuntur-simulador-1 | 13.5 | 32.5 | 37.2 | 73.0 |
| kuntur-worker-1 | 27.5 | 92.1 | 108.0 | 95.1 |
