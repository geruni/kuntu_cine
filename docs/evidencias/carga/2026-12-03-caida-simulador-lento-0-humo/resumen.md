# Resumen de la corrida

- Peticiones/s en régimen: 9.6
- Errores en régimen: 0 de 577 (0.0 %); 4xx inesperados: 0

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 297 | 1.8 | 15.2 | 21.8 | 200 / 500 | True |
| Mapa de asientos | 149 | 12.6 | 16.6 | 22.2 | 300 / 800 | True |
| Apartar | 17 | 20.6 | 23.2 | 24.6 | 300 / 1000 | True |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 12 | 5060.8 | 5073.2 | 5074.3 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 152 | 1.0 | 15.4 | 21.8 | 23.3 | 0 | 0.0 | {} |
| GET /compras/{id} | 9 | 15.9 | 18.0 | 18.0 | 18.0 | 0 | 0.0 | {} |
| GET /eventos | 19 | 3.9 | 6.8 | 7.7 | 7.9 | 0 | 0.0 | {} |
| GET /funciones/{id} | 63 | 9.0 | 15.4 | 23.3 | 25.7 | 0 | 0.0 | {} |
| GET /funciones/{id}/mapa | 149 | 12.6 | 16.6 | 22.2 | 29.8 | 0 | 0.0 | {} |
| GET /peliculas/{id} | 63 | 9.8 | 13.3 | 16.4 | 19.9 | 0 | 0.0 | {} |
| GET /sedes | 19 | 4.7 | 9.2 | 15.2 | 16.7 | 0 | 0.0 | {} |
| GET /yo/entradas | 8 | 12.7 | 16.8 | 17.8 | 18.1 | 0 | 0.0 | {} |
| POST /apartados | 17 | 20.6 | 23.2 | 24.6 | 25.0 | 0 | 0.0 | {} |
| POST /compras | 17 | 27.5 | 29.7 | 29.9 | 29.9 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 12 | 5060.8 | 5073.2 | 5074.3 | 5074.6 | 0 | 0.0 | {} |
| POST /filas/{ambito}/turnos | 19 | 7.2 | 9.5 | 10.5 | 10.7 | 0 | 0.0 | {} |
| POST /funciones/{id}/sugerencias | 17 | 13.4 | 17.3 | 17.9 | 18.1 | 0 | 0.0 | {} |
| POST simulador /pasarela/v1/tokens | 13 | 5004.1 | 5006.0 | 5006.4 | 5006.5 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 20,
  "por_resultado": {
    "completada": 20
  },
  "detalle_no_completadas": {},
  "llegaron_a_pagar": 20,
  "completadas": 20,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 8,
  "compras_por_estado_final": {
    "completada": 20
  },
  "peticiones_por_recorrido_media": 34.7,
  "duracion_recorrido_completado_s": {
    "p50": 31.4,
    "p95": 34.3
  },
  "medios": {
    "yape": 10,
    "tarjeta": 10
  }
}
```

## SSE

```json
{
  "simultaneas_max": 11,
  "simultaneas_regimen_p50": 9.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 11,
  "usuarios_activos_regimen_p50": 10.0,
  "usuarios_activos_max": 12,
  "conexiones_abiertas_total": 20,
  "cierres_por_motivo": {
    "cliente": 20
  },
  "reconexiones_por_motivo": {},
  "resincronizar_por_motivo": {
    "conexion": 20
  },
  "fin_por_motivo": {}
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 53,
  "entregas_medidas": 3,
  "desde_respuesta_ms": {
    "p50": 501.0,
    "p95": 501.0,
    "p99": 501.0,
    "max": 501.0
  },
  "desde_envio_ms": {
    "p50": 521.0,
    "p95": 521.0,
    "p99": 521.0,
    "max": 521.0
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
      "p50": 1.0,
      "p95": 1.0,
      "max": 2.0
    },
    "1": {
      "p50": 0.0,
      "p95": 2.0,
      "max": 2.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 7.1,
    "p95": 9.9,
    "max": 11.9
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 2.5 | 4.5 | 4.9 | 328.1 |
| kuntur-api-2-1 | 5.7 | 11.9 | 12.8 | 264.7 |
| kuntur-correo-1 | 0.6 | 3.4 | 3.4 | 47.8 |
| kuntur-db-1 | 4.6 | 7.8 | 7.8 | 428.2 |
| kuntur-proxy-1 | 0.5 | 0.8 | 0.9 | 98.7 |
| kuntur-redis-1 | 1.8 | 4.0 | 4.1 | 16.2 |
| kuntur-simulador-1 | 3.7 | 10.2 | 10.3 | 70.6 |
| kuntur-worker-1 | 1.6 | 2.7 | 2.8 | 89.9 |
