# Resumen de la corrida

- Peticiones/s en régimen: 2631.8
- Errores en régimen: 36492 de 3158114 (1.155 %); 4xx inesperados: 80

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 0 | sin datos | sin datos | sin datos | 200 / 500 | sin datos |
| Mapa de asientos | 15858 | 47.5 | 7112.8 | 11035.9 | 300 / 800 | False |
| Apartar | 1418 | 57.8 | 1698.8 | 5032.7 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 1252 | 3972.4 | 13703.8 | 16167.7 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /compras/{id} | 1252 | 848.5 | 4363.3 | 7525.9 | 10117.9 | 7 | 0.559 | {'502': 6, '504 ERROR_INTERNO': 1} |
| GET /eventos | 5234 | 8.0 | 4680.5 | 14043.1 | 37730.3 | 185 | 3.535 | {'502': 185} |
| GET /filas/{ambito}/estado | 3063792 | 0.6 | 201.0 | 624.3 | 11557.4 | 2 | 0.0 | {'503 ERROR_INTERNO': 2} |
| GET /filas/{ambito}/turnos/mio | 19215 | 2398.1 | 16315.1 | 17967.4 | 22455.6 | 9689 | 50.424 | {'503 ERROR_INTERNO': 4670, '502': 4318, '504 ERROR_INTERNO': 701} |
| GET /funciones/{id}/mapa | 16093 | 47.5 | 7112.8 | 11035.9 | 17091.8 | 235 | 1.46 | {'502': 175, '403 PASE_REQUERIDO': 80, '503 ERROR_INTERNO': 51, '504 ERROR_INTERNO': 9} |
| GET /yo/entradas | 1245 | 484.2 | 5575.7 | 8642.7 | 11456.1 | 11 | 0.884 | {'502': 11} |
| POST /apartados | 1419 | 57.8 | 1698.8 | 5032.7 | 6644.7 | 1 | 0.07 | {'409 ASIENTO_NO_DISPONIBLE': 94, '502': 1} |
| POST /compras | 1324 | 67.5 | 4950.7 | 8774.0 | 13616.7 | 4 | 0.302 | {'502': 4} |
| POST /compras/{id}/pagos | 1320 | 3972.4 | 13703.8 | 16167.7 | 21347.6 | 68 | 5.152 | {'504 ERROR_INTERNO': 51, '502': 17} |
| POST /filas/{ambito}/turnos | 40760 | 9005.8 | 17661.0 | 19618.3 | 21911.6 | 26272 | 64.455 | {'502': 14861, '503 ERROR_INTERNO': 10285, '504 ERROR_INTERNO': 1126} |
| POST /funciones/{id}/sugerencias | 5140 | 20.8 | 3528.9 | 7408.2 | 17047.8 | 18 | 0.35 | {'502': 15, '503 ERROR_INTERNO': 3} |
| POST simulador /pasarela/v1/tokens | 1320 | 1423.0 | 7411.1 | 9182.3 | 10871.4 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20000,
  "por_resultado": {
    "error": 15058,
    "sin_asientos": 3708,
    "completada": 1234
  },
  "detalle_no_completadas": {
    "error:fila": 14183,
    "sin_asientos:SIN_BLOQUE": 3705,
    "error:POST /filas/{ambito}/turnos": 512,
    "error:GET /filas/{ambito}/turnos/mio": 254,
    "error:POST /compras/{id}/pagos": 68,
    "error:POST /funciones/{id}/sugerencias": 18,
    "error:GET /yo/entradas": 11,
    "error:GET /compras/{id}": 7,
    "error:POST /compras": 4,
    "sin_asientos:409_x3": 3,
    "error:POST /apartados": 1
  },
  "llegaron_a_pagar": 1320,
  "completadas": 1252,
  "completadas_pct_de_los_que_pagaron": 94.85,
  "completadas_terminadas_en_los_15_min": 1252,
  "compras_por_estado_final": {
    "completada": 1252,
    "": 68
  },
  "peticiones_por_recorrido_media": 164.5,
  "duracion_recorrido_completado_s": {
    "p50": 339.1,
    "p95": 426.2
  },
  "medios": {
    "yape": 663,
    "tarjeta": 657
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1502,
  "simultaneas_regimen_p50": 190.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1502,
  "usuarios_activos_regimen_p50": 16118.0,
  "usuarios_activos_max": 19837,
  "conexiones_abiertas_total": 5051,
  "cierres_por_motivo": {
    "cliente": 5007,
    "fin_pase_vencido": 44
  },
  "reconexiones_por_motivo": {
    "http_502": 185
  },
  "resincronizar_por_motivo": {
    "conexion": 5051
  },
  "fin_por_motivo": {
    "pase_vencido": 44
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 3259,
  "entregas_medidas": 148161,
  "desde_respuesta_ms": {
    "p50": 500.0,
    "p95": 613.0,
    "p99": 1036.0,
    "max": 11240.0
  },
  "desde_envio_ms": {
    "p50": 554.0,
    "p95": 1194.0,
    "p99": 2816.0,
    "max": 15424.0
  },
  "receptores_esperados": 147019,
  "recibidos_en_2s_pct": 99.981,
  "p99_contando_no_recibidos_ms": 1036.0,
  "cambios_por_mensaje": {
    "max": 12,
    "pct_mensajes_con_mas_de_3": 34.601
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 29.0,
      "p95": 73.8,
      "max": 92.8
    },
    "1": {
      "p50": 29.0,
      "p95": 73.9,
      "max": 91.7
    },
    "2": {
      "p50": 28.0,
      "p95": 73.8,
      "max": 97.9
    },
    "3": {
      "p50": 29.0,
      "p95": 74.9,
      "max": 94.9
    }
  },
  "segundos_con_algun_proceso_sobre_80": 60,
  "pc_entera_pct": {
    "p50": 27.6,
    "p95": 99.9,
    "max": 100.0
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 51.6 | 200.6 | 248.3 | 452.5 |
| kuntur-api-2-1 | 51.1 | 198.1 | 248.2 | 430.8 |
| kuntur-correo-1 | 1.2 | 6.7 | 18.9 | 50.8 |
| kuntur-db-1 | 29.2 | 111.0 | 168.0 | 488.1 |
| kuntur-proxy-1 | 41.6 | 80.9 | 254.3 | 728.8 |
| kuntur-redis-1 | 6.0 | 24.5 | 41.3 | 26.0 |
| kuntur-simulador-1 | 7.9 | 27.6 | 46.2 | 58.9 |
| kuntur-worker-1 | 14.1 | 85.8 | 100.1 | 183.5 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
