# Resumen de la corrida

- Peticiones/s en régimen: 345.5
- Errores en régimen: 4966 de 310968 (1.597 %); 4xx inesperados: 299

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 137343 | 1.4 | 21.9 | 5383.6 | 200 / 500 | False |
| Mapa de asientos | 29168 | 628.0 | 10220.9 | 13708.4 | 300 / 800 | False |
| Apartar | 4544 | 838.1 | 9996.5 | 13465.4 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 2824 | 1489.5 | 14053.1 | 14823.5 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 69564 | 1.3 | 4.6 | 12.5 | 15004.7 | 0 | 0.0 | {} |
| GET /compras/{id} | 2831 | 340.1 | 9391.7 | 13007.2 | 14960.1 | 102 | 3.603 | {'502': 71, '504 ERROR_INTERNO': 31} |
| GET /eventos | 4609 | 354.4 | 9852.6 | 15763.6 | 23467.2 | 157 | 3.406 | {'502': 157} |
| GET /filas/{ambito}/estado | 97948 | 1.0 | 3.4 | 8.3 | 15004.7 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 3362 | 2670.2 | 11614.3 | 14416.2 | 14948.7 | 504 | 14.991 | {'502': 414, '504 ERROR_INTERNO': 90} |
| GET /funciones/{id} | 29493 | 1.6 | 3853.4 | 10974.6 | 15054.2 | 0 | 0.0 | {} |
| GET /funciones/{id}/mapa | 30761 | 628.0 | 10220.9 | 13708.4 | 15031.3 | 1593 | 5.179 | {'502': 1049, '504 ERROR_INTERNO': 544, '403 PASE_REQUERIDO': 299} |
| GET /peliculas/{id} | 29536 | 1.4 | 8.1 | 1235.4 | 15012.5 | 0 | 0.0 | {} |
| GET /sedes | 8750 | 8.6 | 23.6 | 43.7 | 3194.7 | 0 | 0.0 | {} |
| GET /yo/entradas | 2722 | 201.9 | 9312.2 | 12807.5 | 14927.8 | 104 | 3.821 | {'502': 72, '504 ERROR_INTERNO': 32} |
| POST /apartados | 4699 | 838.1 | 9996.5 | 13465.4 | 14975.5 | 155 | 3.299 | {'409 ASIENTO_NO_DISPONIBLE': 320, '502': 90, '504 ERROR_INTERNO': 65} |
| POST /compras | 4349 | 814.6 | 10480.5 | 13767.3 | 14988.3 | 235 | 5.404 | {'502': 150, '504 ERROR_INTERNO': 85} |
| POST /compras/{id}/pagos | 4121 | 1489.5 | 14053.1 | 14823.5 | 15019.5 | 1297 | 31.473 | {'504 ERROR_INTERNO': 1143, '502': 154} |
| POST /filas/{ambito}/turnos | 9117 | 260.4 | 9741.1 | 13499.0 | 14986.6 | 539 | 5.912 | {'502': 427, '504 ERROR_INTERNO': 112} |
| POST /funciones/{id}/sugerencias | 4985 | 628.0 | 10461.1 | 13792.6 | 14968.2 | 280 | 5.617 | {'502': 176, '504 ERROR_INTERNO': 104} |
| POST simulador /pasarela/v1/tokens | 4121 | 6.9 | 29.1 | 127.8 | 359.8 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "completada": 2618,
    "error": 6607,
    "sin_funcion": 13,
    "sin_asientos": 12
  },
  "detalle_no_completadas": {
    "error:fila": 4434,
    "error:POST /compras/{id}/pagos": 1297,
    "error:POST /funciones/{id}/sugerencias": 280,
    "error:POST /compras": 235,
    "error:POST /apartados": 155,
    "error:GET /yo/entradas": 104,
    "error:GET /compras/{id}": 102,
    "sin_funcion": 13,
    "sin_asientos:409_x3": 6,
    "sin_asientos:SIN_BLOQUE": 6
  },
  "llegaron_a_pagar": 4121,
  "completadas": 2823,
  "completadas_pct_de_los_que_pagaron": 68.5,
  "completadas_terminadas_en_los_15_min": 2823,
  "compras_por_estado_final": {
    "completada": 2823,
    "": 1297,
    "cobrada": 1
  },
  "peticiones_por_recorrido_media": 37.0,
  "duracion_recorrido_completado_s": {
    "p50": 289.6,
    "p95": 362.2
  },
  "medios": {
    "yape": 2063,
    "tarjeta": 2058
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1623,
  "simultaneas_regimen_p50": 1121.5,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1623,
  "usuarios_activos_regimen_p50": 1869.5,
  "usuarios_activos_max": 2736,
  "conexiones_abiertas_total": 4809,
  "cierres_por_motivo": {
    "cliente": 4648,
    "fin_pase_vencido": 155,
    "servidor_cerro": 6
  },
  "reconexiones_por_motivo": {
    "http_502": 157,
    "tiempo_agotado": 6
  },
  "resincronizar_por_motivo": {
    "conexion": 4809
  },
  "fin_por_motivo": {
    "pase_vencido": 155
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 10913,
  "entregas_medidas": 87578,
  "desde_respuesta_ms": {
    "p50": 487.0,
    "p95": 633.0,
    "p99": 6058.7,
    "max": 21907.0
  },
  "desde_envio_ms": {
    "p50": 1302.0,
    "p95": 10012.2,
    "p99": 14403.0,
    "max": 28124.0
  },
  "receptores_esperados": 85740,
  "recibidos_en_2s_pct": 97.623,
  "p99_contando_no_recibidos_ms": 6431.0,
  "cambios_por_mensaje": {
    "max": 8,
    "pct_mensajes_con_mas_de_3": 8.534
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 18.0,
      "p95": 25.0,
      "max": 39.0
    },
    "1": {
      "p50": 18.0,
      "p95": 25.0,
      "max": 40.0
    },
    "2": {
      "p50": 18.0,
      "p95": 25.0,
      "max": 35.8
    },
    "3": {
      "p50": 18.0,
      "p95": 25.0,
      "max": 40.9
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 69.7,
    "p95": 89.6,
    "max": 98.7
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 124.4 | 201.0 | 213.1 | 338.8 |
| kuntur-api-2-1 | 128.6 | 210.2 | 214.4 | 355.6 |
| kuntur-correo-1 | 3.5 | 12.8 | 26.8 | 51.8 |
| kuntur-db-1 | 80.7 | 151.2 | 239.5 | 521.9 |
| kuntur-observabilidad-1 | 15.2 | 35.7 | 136.8 | 1513.5 |
| kuntur-proxy-1 | 27.5 | 43.4 | 46.1 | 216.3 |
| kuntur-redis-1 | 10.2 | 19.2 | 21.5 | 20.4 |
| kuntur-simulador-1 | 14.7 | 39.0 | 76.5 | 63.2 |
| kuntur-worker-1 | 55.7 | 98.4 | 102.2 | 106.1 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
