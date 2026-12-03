# Resumen de la corrida

- Peticiones/s en régimen: 8.2
- Errores en régimen: 7 de 489 (1.431 %); 4xx inesperados: 0

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 284 | 2.1 | 13.6 | 18.6 | 200 / 500 | True |
| Mapa de asientos | 75 | 12.4 | 20.8 | 62.0 | 300 / 800 | True |
| Apartar | 15 | 19.8 | 27.6 | 31.4 | 300 / 1000 | True |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 12 | 52.0 | 83.9 | 88.2 | 1000 / 2000 | True |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 142 | 1.0 | 14.0 | 17.9 | 71.7 | 1 | 0.704 | {'0': 1} |
| GET /compras/{id} | 12 | 13.9 | 21.0 | 22.8 | 23.3 | 0 | 0.0 | {} |
| GET /eventos | 17 | 4.4 | 43.3 | 43.5 | 43.5 | 0 | 0.0 | {} |
| GET /funciones/{id} | 63 | 8.7 | 11.7 | 18.6 | 25.8 | 2 | 3.175 | {'0': 2} |
| GET /funciones/{id}/mapa | 77 | 12.4 | 20.8 | 62.0 | 99.3 | 2 | 2.597 | {'0': 1, '502': 1} |
| GET /peliculas/{id} | 63 | 9.3 | 13.9 | 15.9 | 16.4 | 0 | 0.0 | {} |
| GET /sedes | 19 | 4.8 | 9.6 | 18.0 | 20.1 | 0 | 0.0 | {} |
| GET /yo/entradas | 12 | 11.8 | 16.2 | 18.7 | 19.3 | 0 | 0.0 | {} |
| POST /apartados | 15 | 19.8 | 27.6 | 31.4 | 32.4 | 0 | 0.0 | {} |
| POST /compras | 14 | 21.5 | 38.2 | 41.9 | 42.8 | 2 | 14.286 | {'0': 1, '502': 1} |
| POST /compras/{id}/pagos | 12 | 52.0 | 83.9 | 88.2 | 89.3 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 16 | 7.4 | 10.0 | 11.4 | 11.8 | 0 | 0.0 | {} |
| POST /funciones/{id}/sugerencias | 15 | 11.8 | 42.6 | 90.7 | 102.7 | 0 | 0.0 | {} |
| POST simulador /pasarela/v1/tokens | 12 | 3.5 | 5.4 | 6.8 | 7.1 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20,
  "por_resultado": {
    "completada": 15,
    "error": 5
  },
  "detalle_no_completadas": {
    "error:GET /funciones/{id}": 2,
    "error:POST /compras": 2,
    "error:GET /cartelera": 1
  },
  "llegaron_a_pagar": 15,
  "completadas": 15,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 12,
  "compras_por_estado_final": {
    "completada": 15
  },
  "peticiones_por_recorrido_media": 26.9,
  "duracion_recorrido_completado_s": {
    "p50": 21.1,
    "p95": 24.8
  },
  "medios": {
    "yape": 4,
    "tarjeta": 11
  }
}
```

## SSE

```json
{
  "simultaneas_max": 7,
  "simultaneas_regimen_p50": 4.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 7,
  "usuarios_activos_regimen_p50": 7.0,
  "usuarios_activos_max": 9,
  "conexiones_abiertas_total": 18,
  "cierres_por_motivo": {
    "cliente": 15,
    "servidor_cerro": 3
  },
  "reconexiones_por_motivo": {
    "conexion_ClientPayloadError": 3
  },
  "resincronizar_por_motivo": {
    "conexion": 18
  },
  "fin_por_motivo": {}
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 44,
  "entregas_medidas": 0,
  "desde_respuesta_ms": {
    "p50": null,
    "p95": null,
    "p99": null,
    "max": null
  },
  "desde_envio_ms": {
    "p50": null,
    "p95": null,
    "p99": null,
    "max": null
  },
  "receptores_esperados": 0,
  "recibidos_en_2s_pct": null,
  "p99_contando_no_recibidos_ms": null,
  "cambios_por_mensaje": {
    "max": 3,
    "pct_mensajes_con_mas_de_3": 0.0
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 0.0,
      "p95": 1.0,
      "max": 2.0
    },
    "1": {
      "p50": 0.0,
      "p95": 1.0,
      "max": 2.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 5.8,
    "p95": 12.0,
    "max": 18.2
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 3.3 | 8.7 | 9.8 | 153.3 |
| kuntur-api-2-1 | 4.1 | 7.6 | 8.6 | 88.2 |
| kuntur-correo-1 | 0.2 | 0.5 | 0.7 | 30.7 |
| kuntur-db-1 | 8.2 | 26.0 | 46.9 | 137.8 |
| kuntur-proxy-1 | 0.5 | 0.8 | 1.0 | 98.5 |
| kuntur-redis-1 | 1.7 | 3.8 | 3.9 | 14.9 |
| kuntur-simulador-1 | 2.8 | 9.8 | 9.9 | 29.9 |
| kuntur-worker-1 | 1.7 | 3.2 | 3.5 | 43.0 |
