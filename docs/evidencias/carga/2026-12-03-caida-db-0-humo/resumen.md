# Resumen de la corrida

- Peticiones/s en régimen: 8.9
- Errores en régimen: 3 de 537 (0.559 %); 4xx inesperados: 0

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 302 | 1.5 | 15.9 | 29.3 | 200 / 500 | True |
| Mapa de asientos | 99 | 13.1 | 31.5 | 32.4 | 300 / 800 | True |
| Apartar | 17 | 21.5 | 40.1 | 40.4 | 300 / 1000 | True |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 12 | 51.8 | 114.4 | 119.0 | 1000 / 2000 | True |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 152 | 1.0 | 16.4 | 24.9 | 34.2 | 0 | 0.0 | {} |
| GET /compras/{id} | 12 | 15.8 | 37.0 | 37.3 | 37.4 | 0 | 0.0 | {} |
| GET /eventos | 18 | 4.3 | 7.6 | 10.7 | 11.5 | 0 | 0.0 | {} |
| GET /funciones/{id} | 66 | 9.1 | 23.4 | 28.6 | 29.3 | 1 | 1.515 | {'500 ERROR_INTERNO': 1} |
| GET /funciones/{id}/mapa | 101 | 13.1 | 31.5 | 32.4 | 34.2 | 2 | 1.98 | {'500 ERROR_INTERNO': 2} |
| GET /peliculas/{id} | 66 | 9.9 | 14.3 | 29.5 | 29.9 | 0 | 0.0 | {} |
| GET /sedes | 19 | 5.0 | 8.8 | 14.4 | 15.8 | 0 | 0.0 | {} |
| GET /yo/entradas | 12 | 12.9 | 22.1 | 28.4 | 30.0 | 0 | 0.0 | {} |
| POST /apartados | 17 | 21.5 | 40.1 | 40.4 | 40.5 | 0 | 0.0 | {} |
| POST /compras | 15 | 25.7 | 47.8 | 50.4 | 51.0 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 12 | 51.8 | 114.4 | 119.0 | 120.1 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 18 | 6.8 | 10.3 | 14.3 | 15.3 | 0 | 0.0 | {} |
| POST /funciones/{id}/sugerencias | 17 | 13.7 | 41.9 | 80.8 | 90.5 | 0 | 0.0 | {} |
| POST simulador /pasarela/v1/tokens | 12 | 3.1 | 3.9 | 4.0 | 4.0 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20,
  "por_resultado": {
    "completada": 19,
    "error": 1
  },
  "detalle_no_completadas": {
    "error:GET /funciones/{id}": 1
  },
  "llegaron_a_pagar": 19,
  "completadas": 19,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 12,
  "compras_por_estado_final": {
    "completada": 19
  },
  "peticiones_por_recorrido_media": 30.4,
  "duracion_recorrido_completado_s": {
    "p50": 20.4,
    "p95": 23.0
  },
  "medios": {
    "yape": 8,
    "tarjeta": 11
  }
}
```

## SSE

```json
{
  "simultaneas_max": 7,
  "simultaneas_regimen_p50": 5.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 7,
  "usuarios_activos_regimen_p50": 6.0,
  "usuarios_activos_max": 9,
  "conexiones_abiertas_total": 19,
  "cierres_por_motivo": {
    "cliente": 19
  },
  "reconexiones_por_motivo": {},
  "resincronizar_por_motivo": {
    "conexion": 19
  },
  "fin_por_motivo": {}
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 50,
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
    "p50": 4.6,
    "p95": 10.9,
    "max": 15.9
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 2.6 | 5.0 | 5.4 | 377.0 |
| kuntur-api-2-1 | 3.5 | 6.9 | 8.9 | 209.2 |
| kuntur-correo-1 | 0.7 | 3.4 | 3.5 | 36.6 |
| kuntur-db-1 | 7.3 | 18.1 | 26.8 | 490.4 |
| kuntur-proxy-1 | 0.5 | 0.9 | 1.0 | 98.7 |
| kuntur-redis-1 | 1.7 | 3.8 | 3.8 | 15.6 |
| kuntur-simulador-1 | 4.4 | 10.3 | 10.4 | 58.8 |
| kuntur-worker-1 | 2.2 | 4.1 | 4.6 | 114.4 |
