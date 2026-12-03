# Resumen de la corrida

- Peticiones/s en régimen: 356.8
- Errores en régimen: 2480 de 321080 (0.772 %); 4xx inesperados: 532

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 137814 | 1.9 | 288.5 | 2576.3 | 200 / 500 | False |
| Mapa de asientos | 49588 | 1004.8 | 4485.9 | 7333.4 | 300 / 800 | False |
| Apartar | 7403 | 839.2 | 4488.2 | 7031.9 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 4960 | 10361.1 | 14277.8 | 14866.4 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 69399 | 1.7 | 6.5 | 15.4 | 10447.2 | 0 | 0.0 | {} |
| GET /compras/{id} | 4892 | 1327.3 | 4736.3 | 7550.4 | 13262.7 | 40 | 0.818 | {'502': 40} |
| GET /eventos | 7572 | 308.8 | 3805.0 | 6401.1 | 16389.7 | 94 | 1.241 | {'502': 94} |
| GET /filas/{ambito}/estado | 66879 | 1.5 | 6.2 | 13.7 | 9356.7 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 6128 | 1120.8 | 4570.7 | 7385.7 | 12863.2 | 157 | 2.562 | {'502': 156, '504 ERROR_INTERNO': 1} |
| GET /funciones/{id} | 29809 | 2.3 | 2254.1 | 4824.1 | 13895.7 | 0 | 0.0 | {} |
| GET /funciones/{id}/mapa | 50255 | 1004.8 | 4485.9 | 7333.4 | 14161.2 | 667 | 1.327 | {'502': 660, '403 PASE_REQUERIDO': 532, '504 ERROR_INTERNO': 7} |
| GET /peliculas/{id} | 29856 | 1.7 | 9.7 | 1781.8 | 12811.8 | 0 | 0.0 | {} |
| GET /sedes | 8750 | 11.8 | 29.5 | 52.8 | 3438.5 | 0 | 0.0 | {} |
| GET /yo/entradas | 4796 | 1222.7 | 4596.4 | 7466.1 | 12435.3 | 52 | 1.084 | {'502': 52} |
| POST /apartados | 7443 | 839.2 | 4488.2 | 7031.9 | 14664.3 | 40 | 0.537 | {'409 ASIENTO_NO_DISPONIBLE': 342, '502': 40} |
| POST /compras | 6797 | 1025.3 | 4490.2 | 7303.0 | 13788.8 | 77 | 1.133 | {'502': 77} |
| POST /compras/{id}/pagos | 5991 | 10361.1 | 14277.8 | 14866.4 | 15016.2 | 1031 | 17.209 | {'504 ERROR_INTERNO': 945, '502': 86} |
| POST /filas/{ambito}/turnos | 8773 | 674.0 | 4240.3 | 6906.4 | 14827.6 | 228 | 2.599 | {'502': 228} |
| POST /funciones/{id}/sugerencias | 7717 | 732.8 | 4426.8 | 7217.2 | 13396.8 | 94 | 1.218 | {'502': 94} |
| POST simulador /pasarela/v1/tokens | 6023 | 5011.0 | 5048.2 | 5156.3 | 5430.1 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "completada": 7191,
    "error": 1606,
    "sin_asientos": 446,
    "sin_funcion": 7
  },
  "detalle_no_completadas": {
    "error:POST /compras/{id}/pagos": 1034,
    "sin_asientos:SIN_BLOQUE": 443,
    "error:fila": 267,
    "error:POST /funciones/{id}/sugerencias": 94,
    "error:POST /compras": 77,
    "error:GET /yo/entradas": 52,
    "error:POST /apartados": 42,
    "error:GET /compras/{id}": 40,
    "sin_funcion": 7,
    "sin_asientos:409_x3": 3
  },
  "llegaron_a_pagar": 8317,
  "completadas": 7283,
  "completadas_pct_de_los_que_pagaron": 87.57,
  "completadas_terminadas_en_los_15_min": 4824,
  "compras_por_estado_final": {
    "completada": 7283,
    "": 1034
  },
  "peticiones_por_recorrido_media": 40.9,
  "duracion_recorrido_completado_s": {
    "p50": 291.6,
    "p95": 353.3
  },
  "medios": {
    "yape": 4127,
    "tarjeta": 4190
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1685,
  "simultaneas_regimen_p50": 1604.0,
  "simultaneas_regimen_min": 371,
  "simultaneas_regimen_max": 1685,
  "usuarios_activos_regimen_p50": 2374.0,
  "usuarios_activos_max": 3021,
  "conexiones_abiertas_total": 8976,
  "cierres_por_motivo": {
    "cliente": 8741,
    "fin_pase_vencido": 235
  },
  "reconexiones_por_motivo": {
    "http_502": 94
  },
  "resincronizar_por_motivo": {
    "conexion": 8976
  },
  "fin_por_motivo": {
    "pase_vencido": 235
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 20917,
  "entregas_medidas": 208977,
  "desde_respuesta_ms": {
    "p50": 479.0,
    "p95": 520.0,
    "p99": 1547.0,
    "max": 18035.0
  },
  "desde_envio_ms": {
    "p50": 1157.0,
    "p95": 4760.0,
    "p99": 7503.0,
    "max": 22284.0
  },
  "receptores_esperados": 205673,
  "recibidos_en_2s_pct": 99.224,
  "p99_contando_no_recibidos_ms": 1589.0,
  "cambios_por_mensaje": {
    "max": 9,
    "pct_mensajes_con_mas_de_3": 10.392
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 24.0,
      "p95": 31.0,
      "max": 42.9
    },
    "1": {
      "p50": 24.0,
      "p95": 30.8,
      "max": 40.0
    },
    "2": {
      "p50": 24.0,
      "p95": 31.0,
      "max": 40.0
    },
    "3": {
      "p50": 24.9,
      "p95": 31.0,
      "max": 42.9
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 84.6,
    "p95": 91.5,
    "max": 97.6
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 165.6 | 210.5 | 211.9 | 382.2 |
| kuntur-api-2-1 | 165.0 | 210.1 | 215.1 | 310.4 |
| kuntur-correo-1 | 5.8 | 15.8 | 23.9 | 54.3 |
| kuntur-db-1 | 118.0 | 167.8 | 199.8 | 676.4 |
| kuntur-proxy-1 | 40.3 | 51.5 | 57.9 | 324.6 |
| kuntur-redis-1 | 14.1 | 21.5 | 22.9 | 25.9 |
| kuntur-simulador-1 | 22.1 | 54.6 | 80.3 | 71.8 |
| kuntur-worker-1 | 72.0 | 95.6 | 97.2 | 117.5 |
