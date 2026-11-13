# E08 · Contratos de eventos

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> Cubre: eventos de dominio (bandeja de salida), notificaciones, eventos en vivo (SSE) y el contrato del `simulador` (pasarela y comprobantes).

## 1. Eventos de dominio

### 1.1 Sobre

Cada fila de `outbox_evento` se entrega a los suscriptores como:

```json
{
  "id": "0193a5b2-…",            // UUID v7; clave de idempotencia para los suscriptores
  "tipo": "compra.completada",
  "agregado_id": "…",            // id de la entidad principal
  "ocurrido_en": "2026-11-19T23:03:02Z",
  "traza_id": "0af76519…",
  "datos": { }
}
```

Reglas: entrega **al menos una vez** y sin orden garantizado entre eventos distintos; los suscriptores son idempotentes y vuelven a leer el estado actual de la base antes de actuar (el evento es un aviso, no la verdad). `datos` nunca lleva datos personales: solo identificadores y montos.

### 1.2 Catálogo

| Evento | Se publica cuando | `datos` | Suscriptores y efecto |
|---|---|---|---|
| `apartado.creado` | Se confirma un apartado | `{apartado_id, funcion_id, asiento_ids}` | — (solo métricas) |
| `apartado.liberado` | Un apartado pasa a `vencido`, `cancelado` o `fallido` | `{apartado_id, funcion_id, asiento_ids, motivo}` | — (solo métricas) |
| `compra.cobrada` | `iniciada → cobrada` | `{compra_id}` | — (solo métricas; la emisión se hace en línea y la retoma `conciliar_pagos`) |
| `compra.completada` | `cobrada → completada` | `{compra_id, cuenta_id, funcion_id, canal, origen, total_centimos, entrada_ids}` | `comprobantes`: crea la boleta o factura `pendiente` (la envía `emitir_comprobantes`) · `notificaciones`: bandeja + correo con las entradas (en `regularizacion`: sin correo) · `antifraude`: evalúa reglas R3 a R5 |
| `compra.fallida` | `iniciada → fallida` | `{compra_id, cuenta_id, motivo}` | `notificaciones`: bandeja + correo · `antifraude`: regla R2 |
| `compra.expirada` | `iniciada → expirada` | `{compra_id, cuenta_id, motivo}` | — (el cliente lo ve en pantalla; no se envía correo) |
| `compra.reembolsando` | `cobrada → reembolsando` | `{compra_id, cuenta_id, motivo}` | `notificaciones`: bandeja + correo ("te devolveremos tu dinero") |
| `compra.reembolsada` | `reembolsando → reembolsada` o `completada → reembolsada` | `{compra_id, cuenta_id, monto_centimos}` | `notificaciones`: bandeja + correo |
| `reembolso.solicitado` | Se crea un `reembolso` | `{reembolso_id, compra_id, motivo, monto_centimos, medio}` | `notificaciones`: si `medio = efectivo`, avisa al cliente que cobre en taquilla |
| `reembolso.completado` | `reembolso → completado` | `{reembolso_id, compra_id, motivo, monto_centimos}` (`compra_id` nulo en `pago_sin_compra`) | `compras`: avanza la compra según la tabla de E09 §5.8 (nunca en `pago_a_vendedor_reventa` ni `pago_sin_compra`) · `comprobantes`: crea la nota de crédito `pendiente` (salvo `pago_sin_compra`: no hubo comprobante) · `notificaciones`: en `pago_a_vendedor_reventa`, avisa al vendedor |
| `entrada.emitida` | Se crea una entrada | `{entrada_id, funcion_id, cuenta_id}` | — (solo métricas) |
| `entrada.anulada` | Una entrada pasa a `anulada` | `{entrada_id, funcion_id, motivo}` | — (solo métricas) |
| `funcion.cancelada` | `→ cancelada` | `{funcion_id, motivo, funcion_sugerida_id}` | `reventa`: retira las ofertas publicadas · `compras`: libera apartados, anula entradas y crea las `opcion_cancelacion` (E09 §8) · `entradas`: anula cortesías · `notificaciones`: bandeja + correo a cada comprador |
| `oferta.publicada` | Oferta creada | `{oferta_id, entrada_id, vendedor_cuenta_id}` | `notificaciones`: bandeja + correo al vendedor |
| `oferta.vendida` | `publicada → vendida` | `{oferta_id, vendedor_cuenta_id, neto_centimos}` | `notificaciones`: bandeja + correo al vendedor |
| `oferta.retirada` | `publicada → retirada` | `{oferta_id, vendedor_cuenta_id, motivo}` | `notificaciones`: solo si `motivo = funcion_cancelada` |
| `oferta.expirada` | `publicada → expirada` | `{oferta_id, vendedor_cuenta_id}` | `notificaciones`: bandeja + correo al vendedor |
| `comprobante.emitido` | `pendiente → emitido` | `{comprobante_id, compra_id, tipo}` | `notificaciones`: correo con el PDF adjunto |
| `aforo.umbral_alcanzado` | `dentro / capacidad ≥ aforo_alerta_pct` por primera vez | `{funcion_id, sede_id, dentro, capacidad}` | `notificaciones`: bandeja a los `supervisor_sede` de la sede + evento en vivo `aforo.alerta` |
| `aprobacion.solicitada` | Se crea una solicitud | `{solicitud_id, tipo, solicitante_id}` | `notificaciones`: bandeja + correo a todos los `gerencia_comercial` activos menos el solicitante |
| `aprobacion.resuelta` | Solicitud aprobada o rechazada | `{solicitud_id, tipo, estado, solicitante_id}` | `notificaciones`: bandeja al solicitante |
| `conciliacion.diferencia_detectada` | Nueva `diferencia_conciliacion` | `{diferencia_id, tipo}` | `notificaciones`: bandeja a `finanzas` |
| `caja.diferencia_registrada` | Cierre de caja con diferencia ≠ 0 | `{turno_caja_id, sede_id, diferencia_centimos}` | `notificaciones`: bandeja a `finanzas` |
| `preventa.agotada` | `abierta → agotada` | `{preventa_id}` | — (los clientes se enteran por el estado de la fila) |
| `reclamo.registrado` | Nuevo reclamo | `{reclamo_id, sede_id}` | `notificaciones`: correo de constancia al reclamante + bandeja a `supervisor_sede` de la sede |
| `cuenta.eliminada` | Cuenta anonimizada | `{cuenta_id}` | `notificaciones`: borra su bandeja y sus correos pendientes |
| `antifraude.alerta_creada` | Nueva `alerta_antifraude` | `{alerta_id, regla}` | `notificaciones`: bandeja a `admin_ti` |

## 2. Notificaciones (sección 9 de los requerimientos)

| Situación | Destinatario | Bandeja | Correo (plantilla) |
|---|---|---|---|
| Compra completada | Cliente | Sí | `compra_completada` (entradas con su QR como imagen) y, aparte, `comprobante_emitido` (PDF) |
| Compra reembolsada / en reembolso / fallida | Cliente | Sí | `compra_reembolsada`, `compra_reembolsando`, `compra_fallida` |
| Reembolso en efectivo listo para cobrar | Cliente | Sí | `reembolso_en_taquilla` |
| Función cancelada o reprogramada | Compradores | Sí | `funcion_cancelada` (con enlace para elegir reembolso o cambio y la fecha límite) |
| Reventa publicada, vendida, expirada | Vendedor | Sí | `reventa_publicada`, `reventa_vendida`, `reventa_expirada` |
| Aforo al 90 % | Supervisores de la sede | Sí + en vivo | No |
| Solicitud pendiente de aprobación | Gerentes aprobadores | Sí | `aprobacion_pendiente` |
| Diferencias de conciliación o de caja | Finanzas | Sí | No |
| Alerta antifraude | Admin TI | Sí | No |
| Tasa de errores alta | Admin TI | No | Alerta de Grafana (E11 §6) |
| Reclamo registrado / respondido | Reclamante | Sí (si tiene cuenta) | `reclamo_constancia`, `reclamo_respuesta` |
| Cortesía emitida con `destinatario_correo` | Destinatario | No | `cortesia_emitida` (entradas con su QR; E09 §16) |
| Código de acceso | Quien lo pide | No | `codigo_acceso` |

Reglas:

1. Las compras de taquilla sin `correo_entrega` no generan correo.
2. Cada notificación de bandeja publica además el evento en vivo `notificacion.nueva` en el canal `cuenta:<id>`.
3. Los correos transaccionales no dependen del consentimiento de marketing. No existe correo de marketing en esta versión.
4. Las plantillas viven en `servidor/kuntur/notificaciones/plantillas/` (HTML + texto plano), en español, sin datos sensibles (nunca DNI ni tokens de sesión).
5. Enviar un correo = insertar en `correo_saliente` (estado `pendiente`) dentro de la transacción del suscriptor. Lo envía el trabajo `enviar_correos` (E09 §17.1). Ningún suscriptor llama al servicio de correo directamente (E03 §7.2).

## 3. Eventos en vivo (SSE)

### 3.1 Conexión

`GET /api/v1/eventos?canal=<canal>&canal=<canal>` con la cookie de sesión.

Respuesta: `200`, `Content-Type: text/event-stream`, `Cache-Control: no-store`, `X-Accel-Buffering: no`.

| Canal | Quién puede suscribirse | Si no puede |
|---|---|---|
| `funcion:<funcion_id>` | Cliente con pase vigente para el ámbito de la función · `taquilla.vender` de la sede | `403 PASE_REQUERIDO` o `SIN_PERMISO` |
| `compra:<compra_id>` | Dueño de la compra | `404 NO_ENCONTRADO` |
| `cuenta:<cuenta_id>` | Solo la propia cuenta | `403 SIN_PERMISO` |
| `aforo:<sede_id>` | `aforo.ver` de la sede | `403 SIN_PERMISO` |

Límites: 4 canales por conexión; 3 conexiones simultáneas por sesión (la cuarta recibe `429`).

### 3.2 Formato

```
id: 17
event: asientos.cambiados
data: {"canal":"funcion:0193…","cambios":[{"asiento_id":"…","estado":"apartado","version":5}]}

: latido
```

- `id` es un consecutivo por conexión (no se usa para reanudar).
- Cada 15 s sin mensajes el servidor envía el comentario `: latido`.
- `data` es siempre un objeto JSON de una línea con el campo `canal`.

| `event` | Canal | `data` (además de `canal`) | Cuándo |
|---|---|---|---|
| `resincronizar` | cualquiera | `{motivo: "conexion" \| "mensajes_perdidos"}` | Al conectar (uno por canal) y cuando el servidor descartó mensajes de esa conexión |
| `asientos.cambiados` | `funcion` | `{cambios: [{asiento_id, estado, version}]}` | Cualquier cambio de estado de asientos. Los cambios de una función se **agrupan cada 500 ms** en un solo mensaje |
| `funcion.agotada` | `funcion` | `{}` | La función se quedó sin asientos `libre` ni `apartado` |
| `funcion.cancelada` | `funcion` | `{motivo}` | La función fue cancelada |
| `compra.actualizada` | `compra` | `{compra_id, estado, pago_estado, motivo_fin}` | Cada cambio de estado de la compra o de su intento de pago |
| `notificacion.nueva` | `cuenta` | `{id, tipo, titulo}` | Nueva notificación de bandeja |
| `aforo.actualizado` | `aforo` | `{funcion_id, dentro, capacidad, porcentaje}` | Cada ingreso, salida o reingreso |
| `aforo.alerta` | `aforo` | `{funcion_id, sala_numero, dentro, capacidad, porcentaje}` | Se alcanzó el umbral (RN-38) |
| `fin` | cualquiera | `{motivo: "pase_vencido" \| "sesion_cerrada" \| "duracion_maxima"}` | El servidor va a cerrar la conexión. Duración máxima: 20 min |

### 3.3 Protocolo del cliente (obligatorio)

El canal es de **mejor esfuerzo**: puede perder mensajes. La corrección la da la instantánea.

1. Abrir la conexión. Al recibir `resincronizar` de un canal, pedir la instantánea por HTTP (`GET /funciones/{id}/mapa`, `GET /compras/{id}`, `GET /sedes/{id}/aforo`, `GET /yo/notificaciones`).
2. Los mensajes que lleguen mientras se espera la instantánea se guardan y se aplican después.
3. `asientos.cambiados` es **idempotente**: se aplica un cambio solo si su `version` es mayor que la `version` local de ese asiento.
4. Si la conexión se corta, reconectar con espera exponencial (1, 2, 4… s, máximo 15 s, con aleatoriedad). Al reconectar llega `resincronizar` otra vez.
5. Como red de seguridad, pedir la instantánea del mapa cada 30 s mientras la pantalla está visible.
6. Con `fin` de motivo `duracion_maxima`, reconectar de inmediato; con `pase_vencido`, volver a la fila **salvo** que la compra en curso ya esté en estado final (al completarse la compra se consume el pase, S-40): en ese caso, cerrar el canal `funcion` y quedarse en la pantalla de confirmación.

### 3.4 Reglas del servidor

1. `vivo.publicar` se llama después de confirmar la transacción (E03 §7.6). Meta: cambio visible en otros clientes en ≤ 2 s (RNF-REN-03); presupuesto: publicación inmediata + agrupación ≤ 500 ms + red.
2. Cada conexión tiene una cola acotada de 256 mensajes. Si se llena, se vacía y se envía `resincronizar` con `mensajes_perdidos` (contrapresión).
3. Al conectar se verifican los permisos de cada canal; el pase se vuelve a verificar cada 60 s.
4. Una réplica de `api` que se apaga cierra sus conexiones; los clientes reconectan a otra réplica (RNF-FIA-07).

## 4. Fila: sin eventos en vivo

La espera en la fila usa sondeo de un recurso compartido (`GET /filas/{ambito}/estado`, E07 §5), no SSE (S-15). Motivo y cálculo en [A03](../aprendizaje/A03-temas-dificiles.md) §3.

## 5. Contrato del `simulador`

El `simulador` imita a una pasarela y a un proveedor de comprobantes reales. Las pruebas lo controlan por `/control/*`. Base en local: `http://localhost:9000` (y `https://localhost:8443/simulador/` a través de `proxy`, para la tokenización desde el navegador).

### 5.1 Tokenización (la llama el navegador, no el servidor)

`POST /pasarela/v1/tokens` con `Authorization: Bearer <clave pública>`

```json
// tarjeta
{ "medio": "tarjeta", "numero": "4111111111111111", "vencimiento": "12/30", "cvv": "123", "titular": "NOMBRE APELLIDO" }
// Yape
{ "medio": "yape", "celular": "987654321", "codigo": "123456" }
// 201
{ "token": "tok_tarjeta_8f3a…", "medio": "tarjeta", "vence_en": "…", "ultimos4": "1111" }
```

Un token sirve para un solo cargo y vence a los 10 min.

**Valores de prueba** (determinan el comportamiento del cargo):

| Medio | Valor | Comportamiento |
|---|---|---|
| Tarjeta | `4111111111111111` | Aprobado |
| Tarjeta | `4000000000000002` | Rechazado, `fondos_insuficientes`, reintentable |
| Tarjeta | `4000000000000069` | Rechazado, `sospecha_fraude`, **no** reintentable |
| Tarjeta | `4000000000000119` | Aprobado, pero la respuesta tarda 30 s (el servidor agota su tiempo límite); el aviso llega normal |
| Tarjeta | `4000000000000127` | Aprobado, pero la respuesta HTTP es `500`; el aviso llega normal |
| Tarjeta | `4000000000000135` | Aprobado, la conexión se corta sin respuesta y **no se envía aviso** (solo lo encuentra la conciliación) |
| Tarjeta | `4000000000000143` | Responde `pendiente`; se aprueba a los 20 s y entonces envía el aviso |
| Yape | código `123456` | Aprobado |
| Yape | código `000000` | Rechazado, `codigo_invalido`, reintentable |
| Yape | código `999999` | Rechazado, `cuenta_bloqueada`, no reintentable |

### 5.2 Cargos y reembolsos (los llama el servidor)

Todas con `Authorization: Bearer <clave secreta>`.

| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `POST /pasarela/v1/cargos` + `Idempotency-Key` | `{monto_centimos, moneda: "PEN", medio, token, referencia}` | `201 cargo`. Misma clave → `200` con el mismo cargo, sin cobrar de nuevo |
| `GET /pasarela/v1/cargos/{id}` | — | `200 cargo` |
| `GET /pasarela/v1/cargos?clave_idempotencia=` | — | `200 {items: [cargo]}` (vacío si no existe) |
| `GET /pasarela/v1/cargos?desde=&hasta=` | Fechas ISO | `200 {items: [cargo]}` |
| `POST /pasarela/v1/reembolsos` + `Idempotency-Key` | `{cargo_id, monto_centimos}` | `201 reembolso`. `422` si supera el saldo del cargo |
| `GET /pasarela/v1/reembolsos?clave_idempotencia=` · `?desde=&hasta=` | — | `200 {items: [reembolso]}` |

```json
// cargo
{ "id": "car_01J…", "estado": "aprobado", "motivo": null, "reintentable": false,
  "monto_centimos": 3750, "moneda": "PEN", "medio": "yape", "referencia": "KC-7H2K9QXM",
  "clave_idempotencia": "0193a5b2-…", "reembolsado_centimos": 0, "creado_en": "…" }
// reembolso
{ "id": "ree_01J…", "cargo_id": "car_01J…", "estado": "completado", "monto_centimos": 3750,
  "clave_idempotencia": "…", "creado_en": "…" }
```

`estado` del cargo: `aprobado`, `rechazado` o `pendiente`.

### 5.3 Avisos (webhooks) que el simulador envía al servidor

`POST <KC_URL_PUBLICA>/api/v1/webhooks/pasarela/simulada`

```
X-Sim-Firma: t=1795300382,v1=5257a869e7ecebeda32affa62cdca3fa51cad7e77a0e56ff536d0ce8e108d8bd
Content-Type: application/json

{"id":"evt_01J…","tipo":"cargo.aprobado","creado_en":"…","datos":{ /* cargo o reembolso */ }}
```

- `v1 = HMAC-SHA-256(secreto, "<t>.<cuerpo exacto>")` en hexadecimal. El servidor rechaza con `401 FIRMA_INVALIDA` si la firma no coincide (comparación en tiempo constante) o si `|ahora − t| > 300 s` (RF-SIS-02).
- `tipo`: `cargo.aprobado`, `cargo.rechazado`, `reembolso.completado`.
- El aviso se envía ≈ 1 s después de resolverse el cargo. Si no recibe `2xx`, reintenta a los 5 s, 30 s, 2 min y 10 min.
- El servidor es idempotente por `id` del aviso (`webhook_pasarela`).

### 5.4 Control (solo pruebas)

| Método y ruta | Entrada | Efecto |
|---|---|---|
| `POST /control/reinicio` | — | Borra cargos, reembolsos, documentos y fallas |
| `POST /control/fallas` | `{alcance: "pasarela" \| "comprobantes", modo, duracion_seg?, demora_ms?}` | Activa un modo de falla global. Sin `duracion_seg`, dura hasta el siguiente `POST` |
| `GET /control/cargos` · `GET /control/reembolsos` · `GET /control/documentos` | — | Todo lo registrado |
| `POST /control/cargos` | `{monto_centimos, referencia}` | Crea un cargo aprobado que el servidor no conoce (para probar `pago_sin_compra`) |
| `POST /control/avisos/reenvio` | `{cargo_id}` | Vuelve a enviar el aviso de ese cargo (para probar duplicados) |

`modo`: `ninguna` · `caida` (rechaza la conexión) · `lenta` (añade `demora_ms`) · `error_500` · `sin_avisos` · `avisos_duplicados` (envía cada aviso 3 veces) · `avisos_firma_invalida`.

### 5.5 Proveedor de comprobantes simulado

Con `Authorization: Bearer <token>`.

| Método y ruta | Entrada | Respuesta |
|---|---|---|
| `POST /comprobantes/v1/documentos` | §abajo | `201 {referencia, estado: "aceptado" \| "rechazado", hash, motivo}`. Repetir la misma `serie` y `numero` devuelve `200` con el mismo resultado |
| `GET /comprobantes/v1/documentos/{serie}/{numero}` | — | `200` documento o `404` |

```json
{
  "tipo": "boleta", "serie": "B001", "numero": 123, "fecha_emision": "2026-11-19",
  "moneda": "PEN",
  "receptor": { "doc_tipo": null, "doc_numero": null, "nombre": null },
  "total_centimos": 3750, "base_imponible_centimos": 3178, "igv_centimos": 572,
  "es_gratuita": false,
  "lineas": [ { "descripcion": "Entrada adulto - Los Andes en llamas - 19/11 19:30 - F-12", "cantidad": 1, "precio_centimos": 2200 } ],
  "documento_afectado": null
}
```

El simulador **rechaza** (`estado: "rechazado"`) si: `total ≠ base + igv`; la factura no tiene RUC de 11 dígitos; la boleta supera S/ 700 sin documento; la nota de crédito no trae `documento_afectado` o este no existe.
