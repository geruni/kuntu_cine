# Resumen de la corrida

- Peticiones/s en régimen: 970.7
- Errores en régimen: 0 de 1747218 (0.0 %); 4xx inesperados: 114

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 769341 | 0.8 | 7.1 | 20.5 | 200 / 500 | True |
| Mapa de asientos | 31794 | 95.6 | 1321.1 | 2408.8 | 300 / 800 | False |
| Apartar | 4830 | 134.8 | 1481.8 | 2830.5 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 4906 | 473.8 | 5010.6 | 7791.2 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 388255 | 0.8 | 2.5 | 6.9 | 3314.6 | 0 | 0.0 | {} |
| GET /compras/{id} | 4906 | 138.9 | 1479.1 | 2632.0 | 6157.5 | 0 | 0.0 | {} |
| GET /eventos | 4588 | 29.1 | 859.0 | 1765.2 | 5701.0 | 0 | 0.0 | {} |
| GET /filas/{ambito}/estado | 856576 | 0.6 | 1.8 | 5.4 | 5208.7 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 2733 | 191.2 | 1276.2 | 2734.1 | 6857.6 | 0 | 0.0 | {} |
| GET /funciones/{id} | 166085 | 0.8 | 11.7 | 344.6 | 7646.1 | 0 | 0.0 | {} |
| GET /funciones/{id}/mapa | 31794 | 95.6 | 1321.1 | 2408.8 | 8057.9 | 0 | 0.0 | {'403 PASE_REQUERIDO': 114} |
| GET /peliculas/{id} | 166254 | 0.7 | 3.0 | 11.5 | 3649.3 | 0 | 0.0 | {} |
| GET /sedes | 48747 | 5.0 | 14.2 | 31.6 | 1084.0 | 0 | 0.0 | {} |
| GET /yo/entradas | 4906 | 99.2 | 1325.3 | 2639.2 | 9397.6 | 0 | 0.0 | {} |
| POST /apartados | 4830 | 134.8 | 1481.8 | 2830.5 | 6315.4 | 0 | 0.0 | {'409 ASIENTO_NO_DISPONIBLE': 58} |
| POST /compras | 4899 | 145.3 | 1541.8 | 2754.5 | 7036.4 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 4906 | 473.8 | 5010.6 | 7791.2 | 13537.2 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 47968 | 7.7 | 326.2 | 1217.6 | 6174.9 | 0 | 0.0 | {} |
| POST /funciones/{id}/sugerencias | 4865 | 87.8 | 1314.7 | 2299.5 | 6767.3 | 0 | 0.0 | {} |
| POST simulador /pasarela/v1/tokens | 4906 | 7.1 | 31.8 | 68.2 | 213.1 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 49250,
  "por_resultado": {
    "completada": 4906,
    "sin_funcion": 62,
    "sin_asientos": 37,
    "error": 44245
  },
  "detalle_no_completadas": {
    "error:fila": 44245,
    "sin_funcion": 62,
    "sin_asientos:SIN_BLOQUE": 35,
    "sin_asientos:409_x3": 2
  },
  "llegaron_a_pagar": 4906,
  "completadas": 4906,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 4906,
  "compras_por_estado_final": {
    "completada": 4906
  },
  "peticiones_por_recorrido_media": 37.4,
  "duracion_recorrido_completado_s": {
    "p50": 234.5,
    "p95": 326.5
  },
  "medios": {
    "tarjeta": 2448,
    "yape": 2458
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1572,
  "simultaneas_regimen_p50": 0.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1572,
  "usuarios_activos_regimen_p50": 3838.0,
  "usuarios_activos_max": 6496,
  "conexiones_abiertas_total": 4943,
  "cierres_por_motivo": {
    "cliente": 4859,
    "fin_pase_vencido": 84
  },
  "reconexiones_por_motivo": {},
  "resincronizar_por_motivo": {
    "conexion": 4943
  },
  "fin_por_motivo": {
    "pase_vencido": 84
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 12292,
  "entregas_medidas": 114577,
  "desde_respuesta_ms": {
    "p50": 496.0,
    "p95": 517.0,
    "p99": 678.0,
    "max": 4500.0
  },
  "desde_envio_ms": {
    "p50": 654.0,
    "p95": 1949.2,
    "p99": 3136.2,
    "max": 6795.0
  },
  "receptores_esperados": 113242,
  "recibidos_en_2s_pct": 99.957,
  "p99_contando_no_recibidos_ms": 679.0,
  "cambios_por_mensaje": {
    "max": 8,
    "pct_mensajes_con_mas_de_3": 11.193
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 21.0,
      "p95": 33.0,
      "max": 47.0
    },
    "1": {
      "p50": 21.0,
      "p95": 33.0,
      "max": 48.9
    },
    "2": {
      "p50": 21.0,
      "p95": 32.0,
      "max": 51.0
    },
    "3": {
      "p50": 21.0,
      "p95": 33.0,
      "max": 46.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 25.9,
    "p95": 88.0,
    "max": 97.9
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 61.9 | 188.7 | 213.0 | 326.9 |
| kuntur-api-2-1 | 63.4 | 188.4 | 214.1 | 377.8 |
| kuntur-correo-1 | 2.4 | 11.8 | 22.8 | 49.6 |
| kuntur-db-1 | 46.5 | 158.7 | 233.8 | 616.1 |
| kuntur-proxy-1 | 29.4 | 51.5 | 57.3 | 283.2 |
| kuntur-redis-1 | 7.6 | 19.5 | 22.8 | 27.5 |
| kuntur-simulador-1 | 10.9 | 39.5 | 63.0 | 58.8 |
| kuntur-worker-1 | 29.6 | 94.4 | 99.7 | 273.1 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
