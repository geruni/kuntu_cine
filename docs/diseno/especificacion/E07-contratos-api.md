# E07 · Contratos de la API REST

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> La IA verificadora escribe sus pruebas **solo** con este documento, E08 y V03. `docs/api/openapi.json` (generado por el servidor) debe coincidir con lo que aquí se describe; si difieren, manda este documento.

## 1. Convenciones

| Tema | Regla |
|---|---|
| Base | `https://<origen>/api/v1`. En local: `https://localhost:8443/api/v1` |
| Formato | JSON UTF-8, campos en `snake_case`. Campos desconocidos en la entrada → `VALIDACION` |
| Dinero | Texto con exactamente 2 decimales y punto: `"18.50"`. Expresión: `^\d{1,7}\.\d{2}$`. Siempre soles (PEN) |
| Fechas | ISO 8601 con zona. El servidor responde en `-05:00` (hora de Lima) |
| Identificadores | UUID en texto |
| Sesión | Cookie `kc_sesion` (`HttpOnly; Secure; SameSite=Lax; Path=/`). Ver E10 §2 |
| CSRF | Toda petición `POST`, `PUT`, `PATCH`, `DELETE` con sesión lleva la cabecera `X-KC-CSRF` con el valor de la cookie `kc_csrf`. Si falta o no coincide → `403 SIN_PERMISO` |
| Idempotencia | Los `POST` marcados **[idem]** exigen `Idempotency-Key: <uuid>` (E03 §7.5) |
| Paginación | `?limite=` (por defecto 50, máximo 200) y `?cursor=`. Respuesta: `{"items": [...], "cursor_siguiente": "…" \| null}` |
| Límite de peticiones | Respuesta `429 LIMITE_DE_PETICIONES` con cabecera `Retry-After` (segundos) |
| Trazas | Toda respuesta lleva `X-Traza-Id` |
| Caché | Solo las rutas marcadas **[caché n s]** envían `Cache-Control: public, max-age=n`. Las demás: `Cache-Control: no-store` |

**Columna "Quién":** `público` (sin sesión) · `cliente` · un rol de personal · un permiso de E02 §5. "(sede)" = el recurso debe ser de la sede del usuario (si no, `SIN_PERMISO`). Todo acceso de personal exige sesión con segundo factor verificado (si no, `MFA_REQUERIDO`).

## 2. Formato de error

`Content-Type: application/problem+json` (RFC 9457):

```json
{
  "type": "https://kuntur.example/errores/ASIENTO_NO_DISPONIBLE",
  "title": "Uno o más asientos ya no están disponibles",
  "status": 409,
  "codigo": "ASIENTO_NO_DISPONIBLE",
  "detalle": "Los asientos F-12 y F-13 fueron tomados por otra persona.",
  "traza_id": "0af7651916cd43dd8448eb211c80319c",
  "datos": { "asiento_ids": ["…", "…"] }
}
```

- `codigo` es estable y es lo único que deben comparar las pruebas y la aplicación web. `title` y `detalle` son texto para personas, en español.
- `VALIDACION` trae `datos.errores: [{"campo": "items[0].tipo_entrada", "mensaje": "…"}]`.
- Nunca se incluyen trazas de pila, SQL ni datos personales.

## 3. Autenticación y cuenta (`cuentas`)

| Método y ruta | Quién | Entrada | Respuesta | Errores propios | Req. |
|---|---|---|---|---|---|
| `POST /autenticacion/codigos` | público | `{correo}` | `202 {}` siempre (no revela si la cuenta existe) | `LIMITE_DE_PETICIONES` | RF-CLI-17 |
| `POST /autenticacion/sesiones` | público | `{correo, codigo}` | `200 {cuenta}` + cookies, o `200 {registro_pendiente: true, token_registro}` si el correo no tiene cuenta | `CODIGO_INVALIDO`, `CUENTA_BLOQUEADA` | RF-CLI-17, RF-ADM-04 |
| `POST /cuentas` | público | `{token_registro, nombre, declara_mayor_edad: true, consentimientos: {terminos, privacidad, marketing}}` (`terminos` y `privacidad` = versión aceptada; `marketing` = booleano) | `201 {cuenta}` + cookies | `VALIDACION` (si no declara mayoría de edad o no acepta) | RF-CLI-17, 21, RN-43 |
| `POST /autenticacion/passkeys/registro/opciones` | cliente | — | `200` opciones WebAuthn | — | RF-CLI-17 |
| `POST /autenticacion/passkeys/registro` | cliente | Respuesta del autenticador + `nombre` | `201 {id, nombre}` | `VALIDACION` | RF-CLI-17 |
| `POST /autenticacion/passkeys/acceso/opciones` | público | `{}` | `200` opciones WebAuthn (credencial descubrible) | — | RF-CLI-17 |
| `POST /autenticacion/passkeys/acceso` | público | Respuesta del autenticador | `200 {cuenta}` + cookies | `CODIGO_INVALIDO` | RF-CLI-17 |
| `POST /autenticacion/personal/sesiones` | público | `{correo, contrasena}` | `200 {mfa: "verificar" \| "enrolar"}` + cookie de sesión **sin** segundo factor | `CODIGO_INVALIDO`, `CUENTA_BLOQUEADA` | RF-ADM-02 |
| `POST /autenticacion/personal/totp/enrolamiento` | personal sin TOTP | — | `200 {uri_otpauth, secreto}` | `ESTADO_INVALIDO` | RF-ADM-02 |
| `POST /autenticacion/personal/totp/verificacion` | personal | `{codigo}` | `200 {cuenta}` (la sesión queda con segundo factor) | `CODIGO_INVALIDO`, `CUENTA_BLOQUEADA` | RF-ADM-02 |
| `PUT /yo/contrasena` | personal | `{actual, nueva}` | `204`; cierra las demás sesiones | `CODIGO_INVALIDO`, `VALIDACION` (menos de 12 caracteres o contraseña común) | RF-ADM-02 |
| `DELETE /autenticacion/sesiones/actual` | con sesión | — | `204` | — | RF-CLI-19 |
| `GET /yo` | con sesión | — | `200 {cuenta}` | `NO_AUTENTICADO` | — |
| `PATCH /yo` | cliente | `{nombre?, telefono?}` | `200 {cuenta}` | — | — |
| `GET /yo/sesiones` | con sesión | — | `200 {items: [{id, dispositivo, creado_en, ultimo_uso_en, actual}]}` | — | RF-CLI-19 |
| `DELETE /yo/sesiones/{id}` | con sesión | — | `204` | `NO_ENCONTRADO` | RF-CLI-19 |
| `GET /yo/passkeys` · `DELETE /yo/passkeys/{id}` | cliente | — | lista · `204` | — | RF-CLI-17 |
| `GET /yo/consentimientos` | cliente | — | `200 {terminos: {version, registrado_en}, privacidad: {…}, marketing: {otorgado, registrado_en}}` | — | RF-CLI-20 |
| `PUT /yo/consentimientos/marketing` | cliente | `{otorgado}` | `200` (igual que el anterior) | — | RF-CLI-20 |
| `GET /yo/datos` | cliente | — | `200` JSON con todos sus datos (cuenta, consentimientos, compras, entradas, reclamos, sesiones) y `Content-Disposition: attachment` | — | RF-CLI-20 |
| `DELETE /yo` | cliente | `{codigo}` (código de acceso reciente enviado a su correo) | `204`; cierra todas las sesiones | `CODIGO_INVALIDO`, `CUENTA_CON_ENTRADAS_VIGENTES` | RF-CLI-20, RN-45 |
| `GET /documentos-legales/{tipo}` **[caché 300 s]** | público | `tipo` ∈ `terminos`, `privacidad`, `politica_cancelacion` | `200 {tipo, version, contenido_md, vigente_desde}` | — | RF-CLI-21, RNF-LEG-04 |
| `GET /admin/personal` · `POST /admin/personal` | `personal.administrar` | `{correo, nombre, rol, sede_id?, contrasena_inicial}` | lista · `201` | `VALIDACION` (rol con sede obligatoria sin sede) | RF-ADM-01 |
| `PATCH /admin/personal/{id}` | `personal.administrar` | `{rol?, sede_id?, activo?}` | `200`; revoca las sesiones del afectado | — | RF-ADM-01 |
| `POST /admin/personal/{id}/restablecimiento-mfa` | `personal.administrar` | — | `204` (deberá enrolar de nuevo) | — | RF-ADM-02 |

`cuenta`: `{id, tipo, correo, nombre, rol, sede_id, tiene_passkey, creado_en}` (`rol` = `"cliente"` para clientes).

## 4. Cartelera y búsqueda (`cartelera`)

| Método y ruta | Quién | Entrada | Respuesta | Req. |
|---|---|---|---|---|
| `GET /sedes` **[caché 300 s]** | público | — | `{items: [{id, codigo, nombre, ciudad, direccion}]}` | RF-CLI-01 |
| `GET /cartelera` **[caché 30 s]** | público | `?sede_id&fecha=AAAA-MM-DD` | `{fecha, sede_id, peliculas: [{pelicula, funciones: [funcion_resumen]}]}` | RF-CLI-01, 02 |
| `GET /peliculas` **[caché 30 s]** | público | `?q=` (texto con posibles errores) | `{items: [pelicula]}` ordenadas por similitud | RF-CLI-01 |
| `GET /peliculas/{id}` **[caché 30 s]** | público | `?sede_id&fecha` | `{pelicula, funciones: [funcion_resumen], preventa: {id, inicia_en, estado} \| null}` | RF-CLI-02 |
| `GET /funciones` **[caché 30 s]** | público | `?q&pelicula_id&sede_id&fecha&hora_desde&hora_hasta&formato&idioma` | `{items: [funcion_resumen]}` | RF-CLI-01 |
| `GET /funciones/{id}` **[caché 10 s]** | público | — | `funcion_detalle` | RF-GER-07 |
| `GET /funciones/{id}/mapa` | cliente con pase · `taquilla.vender` (sede) | — | `mapa` (§4.2) | RF-CLI-03, RNF-ESP-05 |
| `POST /funciones/{id}/sugerencias` | igual que el mapa | `{cantidad, preferencia: "centro" \| "pasillo", presupuesto?}` | `{asiento_ids: [...], total_adulto, motivo: null}` o `{asiento_ids: [], motivo: "SIN_BLOQUE" \| "PRESUPUESTO_INSUFICIENTE"}` | RF-CLI-04 |

Búsqueda (`q`): se normaliza (minúsculas, sin tildes) y se compara por trigramas con `titulo_busqueda`; umbral de similitud 0,3. `"avtar"` debe encontrar "Avatar".

### 4.1 `funcion_resumen` y `funcion_detalle`

```json
{
  "id": "…",
  "pelicula": { "id": "…", "titulo": "Los Andes en llamas", "clasificacion": "M14", "duracion_min": 124, "poster_url": "/posters/andes.webp" },
  "sede": { "id": "…", "codigo": "LOL", "nombre": "Los Olivos" },
  "sala": { "id": "…", "numero": 3, "tipo": "3d" },
  "formato": "3D",
  "idioma": "doblada",
  "inicia_en": "2026-11-19T19:30:00-05:00",
  "termina_en": "2026-11-19T21:49:00-05:00",
  "estado": "en_venta",
  "venta_web_abierta": true,
  "precio_desde": "15.50",
  "disponibilidad": { "libres": 121, "capacidad": 180 }
}
```

`funcion_detalle` añade:

```json
{
  "ambito_fila": "general",
  "precios": { "regular": { "adulto": "22.00", "nino": "15.50", "adulto_mayor": "15.50", "discapacidad": "15.50" } },
  "limites": { "max_asientos_por_compra": 10, "max_asientos_por_cuenta": null },
  "aviso_menores": "Los menores de 2 años no pagan si no ocupan butaca."
}
```

- `precio_desde` y `precios` se calculan **al consultar** (RF-GER-07) con la ocupación del momento; pueden diferir de los que fijará el apartado segundos después. `aviso_menores` solo aparece en películas `APT` (RN-18).
- `venta_web_abierta` = estado `en_venta` o `en_preventa` y `ahora < inicia_en`.

### 4.2 `mapa`

```json
{
  "funcion_id": "…",
  "generado_en": "2026-11-19T18:02:11-05:00",
  "sala": { "filas": ["A", "B", "C"], "columnas": 18 },
  "precios": { "regular": { "adulto": "22.00", "nino": "15.50", "adulto_mayor": "15.50", "discapacidad": "15.50" } },
  "asientos": [
    { "id": "…", "etiqueta": "A-1", "fila": "A", "numero": 1, "columna": 1,
      "tipo": "regular", "clase_precio": "regular", "pareja_asiento_id": null,
      "estado": "libre", "version": 4 }
  ],
  "mi_apartado": { "id": "…", "vence_en": "2026-11-19T18:09:40-05:00", "asiento_ids": ["…"] }
}
```

`estado` es uno de los cuatro de E02 §6. `mi_apartado` es `null` si el usuario no tiene apartado activo en la función. La fila A es la más cercana a la pantalla.

## 5. Fila y preventas (`fila`)

| Método y ruta | Quién | Entrada | Respuesta | Errores propios | Req. |
|---|---|---|---|---|---|
| `POST /filas/{ambito}/turnos` | cliente | — | `200 turno` (repetirla devuelve el mismo turno) | `FILA_AGOTADA`, `NO_ENCONTRADO` | RF-CLI-06, RN-41 |
| `GET /filas/{ambito}/turnos/mio` | cliente | — | `200 turno` | `NO_ENCONTRADO` (no tiene turno) | RF-CLI-06 |
| `DELETE /filas/{ambito}/turnos/mio` | cliente | — | `204` | — | — |
| `GET /filas/{ambito}/estado` **[caché 1 s]** | público | — | `200 estado_fila` | `NO_ENCONTRADO` | RNF-ESP-03, 04 |
| `GET /admin/preventas` · `POST /admin/preventas` | `preventa.administrar` | `{pelicula_id, nombre, inicia_en, ritmo_admision_por_min, max_asientos_por_compra, max_asientos_por_cuenta, funcion_ids: [...]}` | lista · `201 preventa` | `ESTADO_INVALIDO` (función no `programada`, o película con otra preventa viva) | RF-GER-10 |
| `PATCH /admin/preventas/{id}` | `preventa.administrar` | Mismos campos, solo si `programada` | `200 preventa` | `ESTADO_INVALIDO` | RF-GER-10 |
| `PUT /admin/preventas/{id}/ritmo` | `preventa.administrar` | `{ritmo_admision_por_min}` | `200 preventa`; aplica en ≤ 2 s sin detener nada | — | RNF-ESP-02 |
| `POST /admin/preventas/{id}/cierre` | `preventa.administrar` | — | `200 preventa` (`cerrada`) | — | RF-GER-10 |

```json
// turno
{
  "ambito": "preventa-0193…",
  "estado_turno": "en_espera",          // "antes_de_apertura" | "en_espera" | "admitido"
  "ordinal": 15233,                     // null en "antes_de_apertura"
  "pase_vence_en": null,                // fecha si "admitido"
  "fila": { /* estado_fila */ }
}

// estado_fila
{
  "ambito": "preventa-0193…",
  "estado": "abierta",                  // "programada" | "abierta" | "agotada" | "cerrada"
  "en_pausa": false,                    // true: no quedan asientos libres pero hay apartados sin pagar; no se admite a nadie
  "abre_en": "2026-11-17T10:00:00-05:00",
  "admitidos_hasta": 12000,
  "ritmo_por_min": 500,
  "sondeo_seg": 6,
  "generado_en": "2026-11-17T10:24:03-05:00"
}
```

Reglas del cliente (obligatorias para la aplicación web y para las pruebas):

1. `posicion = max(0, ordinal − admitidos_hasta)`; `espera_estimada_seg = posicion / ritmo_por_min × 60`.
2. Mientras `estado_turno ≠ "admitido"`, consulta `GET …/estado` cada `sondeo_seg` ± 1 s (con aleatoriedad).
3. Cuando `admitidos_hasta ≥ ordinal`, llama `GET …/turnos/mio`; si responde `admitido`, pasa al mapa.
4. Si llegó antes de la apertura (`antes_de_apertura`), al llegar `abre_en` espera un tiempo aleatorio de 0 a 10 s y llama `GET …/turnos/mio` para conocer su `ordinal` (esa misma llamada abre la fila si nadie la abrió antes: E09 §6.3). Si aún responde `antes_de_apertura` (el reloj del celular va adelantado), reintenta a los 2 s.
5. Si `estado = "agotada"`, muestra el aviso de agotado y deja de consultar (RNF-ESP-04).
6. El ámbito `general` siempre responde `estado: "abierta"`; normalmente `POST …/turnos` responde `admitido` de inmediato.

## 6. Apartados y compras (`compras`)

| Método y ruta | Quién | Entrada | Respuesta | Errores propios | Req. |
|---|---|---|---|---|---|
| `POST /apartados` | cliente con pase · `taquilla.vender` con turno de caja | `{funcion_id, asiento_ids: [1..10]}` | `201 apartado` | `PASE_REQUERIDO`, `VENTA_CERRADA`, `ASIENTO_NO_DISPONIBLE`, `ASIENTO_AISLADO`, `LIMITE_ASIENTOS`, `ASIENTO_RESTRINGIDO`, `APARTADO_ACTIVO_EXISTENTE`, `TURNO_CAJA_REQUERIDO` | RF-CLI-05, RF-TAQ-01 |
| `GET /apartados/{id}` | dueño | — | `200 apartado` | `NO_ENCONTRADO` | — |
| `DELETE /apartados/{id}` | dueño | — | `204`; libera los asientos; si había compra `iniciada` sin intento en proceso, pasa a `expirada` | `ESTADO_INVALIDO` (hay un pago en proceso) | RF-CLI-05 |
| `POST /compras` | dueño del apartado | §6.2 | `201 compra` | `APARTADO_VENCIDO`, `VALIDACION`, `ASIENTO_RESTRINGIDO`, `DOCUMENTO_REQUERIDO`, `ESTADO_INVALIDO` (el apartado ya tiene compra) | RF-CLI-26, RN-25 |
| `GET /compras/{id}` | dueño · `taquilla.vender` (sede) · `reembolso.manual` | — | `200 compra` | `NO_ENCONTRADO` | RF-CLI-08 |
| `POST /compras/{id}/pagos` **[idem]** | dueño | `{medio, token?, monto_recibido?}` | §6.3 | §6.3 | RF-CLI-07, RF-SIS-01, RF-TAQ-02 |
| `POST /compras/{id}/cancelacion` | dueño (web) · `taquilla.vender` (compras de taquilla de su sede) | — | `200 compra` (entradas anuladas, reembolso creado) | `FUERA_DE_PLAZO`, `ESTADO_INVALIDO` | RF-CLI-16, RN-27 |
| `GET /yo/compras` | cliente | paginación | `{items: [compra_resumen]}` | — | RF-CLI-11 |
| `GET /yo/opciones-cancelacion` | cliente | — | `{items: [opcion]}` | — | RN-29 |
| `POST /opciones-cancelacion/{id}/eleccion` | dueño | `{eleccion: "reembolso"}` o `{eleccion: "cambio", funcion_destino_id, asiento_ids}` | `200 opcion` | `FUERA_DE_PLAZO`, `ESTADO_INVALIDO`, `ASIENTO_NO_DISPONIBLE`, `VALIDACION` (otra película o distinta cantidad) | RN-29 |
| `GET /taquilla/compras?codigo=KC-…` | `taquilla.vender` (sede) | — | `200 compra` | `NO_ENCONTRADO` | RF-TAQ-03 |
| `POST /taquilla/reembolsos/{id}/pago-en-efectivo` | `taquilla.vender` con turno | — | `200 reembolso` (`completado`); registra la salida de caja | `ESTADO_INVALIDO` | RN-27 |
| `POST /taquilla/entradas/{id}/regularizacion` | `taquilla.vender` (sede) con turno | — | `201 compra` con `origen: "regularizacion"` y `total` = diferencia hasta la tarifa adulto; se paga con `POST /compras/{id}/pagos` como cualquier venta de taquilla. Al completarse, la entrada pasa a tipo `adulto` con `requiere_documento: false`. Si la diferencia es 0: `200 entrada` ya regularizada, sin compra (E09 §17.3) | `ESTADO_INVALIDO` (no `vigente`, cortesía o ya `adulto`), `VENTA_CERRADA` (pasó el cierre del ingreso), `TURNO_CAJA_REQUERIDO` | RN-17 |

### 6.1 `apartado`

```json
{
  "id": "…", "funcion_id": "…", "estado": "activo",
  "creado_en": "2026-11-19T18:01:40-05:00",
  "vence_en": "2026-11-19T18:09:40-05:00",
  "asientos": [
    { "asiento_id": "…", "etiqueta": "F-12", "tipo": "regular",
      "precios_por_tipo": { "adulto": "22.00", "nino": "15.50", "adulto_mayor": "15.50", "discapacidad": "15.50" },
      "tipos_permitidos": ["adulto", "nino", "adulto_mayor", "discapacidad"] }
  ]
}
```

`vence_en − creado_en` es exactamente `apartado_duracion_seg`. Un asiento `silla_ruedas` tiene `tipos_permitidos: ["discapacidad"]`. En `ASIENTO_NO_DISPONIBLE`, `datos.asiento_ids` lista los que fallaron y **no se aparta ninguno** (todo o nada). En `ASIENTO_AISLADO`, `datos.asientos_aislados` lista las etiquetas que quedarían solas.

### 6.2 Crear compra

```json
// POST /compras
{
  "apartado_id": "…",
  "items": [ { "asiento_id": "…", "tipo_entrada": "adulto" }, { "asiento_id": "…", "tipo_entrada": "nino" } ],
  "comprobante": { "tipo": "boleta", "dni": null },
  "correo_entrega": null
}
```

- `items` debe cubrir **exactamente** los asientos del apartado.
- `comprobante`: `{"tipo": "boleta", "dni": "12345678" | null}` o `{"tipo": "factura", "ruc": "20123456789", "razon_social": "…"}`. Si el total supera `boleta_monto_dni_centimos` y es boleta sin DNI → `DOCUMENTO_REQUERIDO`. RUC: 11 dígitos con dígito verificador válido.
- `correo_entrega`: solo taquilla (opcional). En web se usa el correo de la cuenta.
- El precio de cada ítem sale de `precios_por_tipo` del apartado (RN-16); el cliente no envía precios.

```json
// compra
{
  "id": "…", "codigo": "KC-7H2K9QXM", "canal": "web", "origen": "venta",
  "estado": "iniciada",
  "funcion": { /* funcion_resumen */ },
  "total": "37.50",
  "vence_en": "2026-11-19T18:09:40-05:00",
  "items": [ { "asiento_id": "…", "etiqueta": "F-12", "tipo_entrada": "adulto", "precio": "22.00" } ],
  "comprobante_solicitado": { "tipo": "boleta" },
  "pago": null,
  "intentos_restantes": 3,
  "entradas": [],
  "reembolsos": [],
  "comprobantes": [],
  "motivo_fin": null
}
```

- `pago`: último intento → `{intento_pago_id, medio, estado, motivo_rechazo, reintentable}`.
- `entradas`: lista de `entrada` (§7) cuando la compra está `completada` o después.
- `reembolsos`: `[{id, motivo, monto, medio, estado, creado_en, completado_en}]`.
- `comprobantes`: `[{id, tipo, serie, numero, estado, total}]`.

### 6.3 Pagar

```json
// POST /compras/{id}/pagos      Idempotency-Key: 6f1c…
{ "medio": "yape", "token": "tok_yape_8f3a…" }
// taquilla, efectivo:
{ "medio": "efectivo", "monto_recibido": "50.00" }
```

El `token` lo obtiene la aplicación web directamente de la pasarela (E08 §5.1); el servidor nunca ve números de tarjeta ni el código de Yape.

| Resultado | Respuesta | Significado |
|---|---|---|
| Aprobado y entradas emitidas | `200 compra` con `estado: "completada"` | Camino feliz. En efectivo incluye `"vuelto": "12.50"` |
| Aprobado pero no se pudieron emitir las entradas | `200 compra` con `estado: "reembolsando"` | Se devolverá el dinero automáticamente (RF-CLI-08) |
| Rechazado | `402 PAGO_RECHAZADO` con `datos: {motivo, reintentable, intentos_restantes, compra_estado}` | `compra_estado` es `iniciada` (puede reintentar con **otra** `Idempotency-Key`) o `fallida` |
| Sin respuesta de la pasarela en 10 s | `202 compra` con `estado: "iniciada"` y `pago.estado: "en_proceso"` | El resultado llegará por el canal `compra:<id>` o consultando `GET /compras/{id}`. **No reintentar con otra clave** |
| Cortacircuitos abierto | `503 PASARELA_NO_DISPONIBLE` con `Retry-After` | No se envió nada; el apartado sigue vigente (RF-SIS-03) |
| Misma clave, la primera petición sigue en curso | `202 compra` con `pago.estado: "en_proceso"` | Esperar el resultado por el canal `compra:<id>` |
| Misma clave, dos peticiones que se cruzan antes de que la primera registre su intento (raro) | `409 IDEMPOTENCIA_EN_CURSO` | Reintentar en 1 s con la misma clave |
| Misma clave, ya resuelta | La misma respuesta que la primera vez | No se cobra de nuevo (RN-24) |
| Misma clave, otro cuerpo | `422 IDEMPOTENCIA_CONFLICTO` | — |
| Otros | `410 APARTADO_VENCIDO` · `423 PAGOS_BLOQUEADOS` · `422 MONTO_EXCEDE_LIMITE` (Yape sobre el máximo) · `409 ESTADO_INVALIDO` (la compra no está `iniciada`, u otro intento sigue en proceso) · `422 VALIDACION` (efectivo fuera de taquilla; `monto_recibido` menor al total) | — |

## 7. Entradas (`entradas`)

| Método y ruta | Quién | Respuesta | Req. |
|---|---|---|---|
| `GET /yo/entradas?estado=` | cliente | `{items: [entrada]}` (por defecto, las de funciones no terminadas primero) | RF-CLI-11, 12 |
| `GET /entradas/{id}` | dueño · `taquilla.vender` (sede) | `entrada` | RF-TAQ-03 |
| `GET /entradas/llaves-publicas` **[caché 300 s]** | público | `{llaves: [{kid, algoritmo: "Ed25519", clave_publica}]}` (`clave_publica` en base64url) | RF-CLI-09 |

```json
// entrada
{
  "id": "…", "estado": "vigente",
  "compra_id": "…", "codigo_compra": "KC-7H2K9QXM",
  "funcion": { /* funcion_resumen */ },
  "asiento_etiqueta": "F-12",
  "tipo_entrada": "adulto", "es_cortesia": false, "precio": "22.00",
  "requiere_documento": false, "documento_texto": null,
  "token_qr": "KC1.k1.eyJlIjoi…​.Xk9…",
  "revendible": true,
  "oferta_reventa_id": null,
  "emitida_en": "2026-11-19T18:03:02-05:00"
}
```

`token_qr` solo viene cuando `estado = "vigente"`; en los demás estados es `null` (una entrada `en_reventa` no muestra QR: RN-33).

## 8. Ingreso y aforo (`ingreso`)

| Método y ruta | Quién | Entrada | Respuesta | Req. |
|---|---|---|---|---|
| `POST /ingreso/dispositivos` | `ingreso.validar` (sede) | `{id, nombre}` (`id` generado por el lector) | `201 {id, sede_id, nombre}` (repetirla no duplica) | RF-ING-01 |
| `GET /ingreso/funciones` | `ingreso.validar` (sede) | `?sede_id` | `{items: [{id, sala_numero, pelicula_titulo, clasificacion, inicia_en, ingreso_abre_en, ingreso_cierra_en}]}`: funciones cuya ventana de ingreso toca las próximas 6 h | RF-ING-01 |
| `GET /ingreso/manifiesto` | `ingreso.validar` (sede) | `?funcion_id=…&funcion_id=…` (máx. 10) | `manifiesto` | RF-ING-01 |
| `POST /ingreso/validaciones` | `ingreso.validar` (sede) | §8.2 | `200 resultado_validacion` | RF-ING-01, 04, 05, RNF-REN-04 |
| `POST /ingreso/sincronizaciones` | `ingreso.validar` (sede) | §8.3 | `200 {resultados: [...]}` | RF-ING-02 |
| `POST /ingreso/latidos` | `ingreso.validar` (sede) | `{dispositivo_id, pendientes, funciones_activas}` | `204` | RF-SUP-02 |
| `GET /sedes/{id}/aforo` | `aforo.ver` (sede) | — | `{items: [{funcion_id, sala_numero, pelicula_titulo, inicia_en, dentro, capacidad, porcentaje, en_alerta}], conteo_completo}` | RF-SUP-01 |
| `GET /sedes/{id}/lectores` | `lectores.ver` (sede) | — | `{items: [{dispositivo_id, nombre, en_linea, ultimo_latido_en, ultima_sincronizacion_en, pendientes_reportados}], conteo_completo}` | RF-SUP-02 |

`en_linea` = último latido hace menos de 60 s. `conteo_completo` = todos los lectores con funciones activas están en línea y con `pendientes_reportados = 0`.

### 8.1 `manifiesto`

```json
{
  "generado_en": "2026-11-19T19:02:00-05:00",
  "parametros": { "ingreso_abre_min_antes": 30, "ingreso_cierra_min_despues": 30 },
  "llaves": [ { "kid": "k1", "clave_publica": "3q2-7w…" } ],
  "funciones": [
    { "id": "…", "sede_codigo": "LOL", "sala_numero": 3, "pelicula_titulo": "Los Andes en llamas",
      "clasificacion": "M18", "inicia_en": "…", "termina_en": "…",
      "entradas": [
        { "id": "…", "asiento_etiqueta": "F-12", "estado": "vigente", "tipo_entrada": "adulto",
          "requiere_documento": false, "fuera": false }
      ] }
  ]
}
```

Incluye **todas** las entradas de cada función en cualquier estado. No contiene datos personales.

### 8.2 Validación en línea

```json
// POST /ingreso/validaciones
{
  "id": "0193…",                       // UUID generado por el lector
  "dispositivo_id": "…",
  "tipo": "ingreso",                   // "ingreso" | "salida" | "reingreso"
  "token_qr": "KC1.k1.eyJ…​.Xk9…",
  "funciones_activas": ["…"],          // funciones que controla esta puerta
  "ocurrida_en": "2026-11-19T19:12:44-05:00",
  "hlc": "1795300364000-000000-0193…"
}

// 200 resultado_validacion
{
  "id": "0193…",
  "resultado": "aceptada",             // "aceptada" | "rechazada"
  "motivo_rechazo": null,              // código de E02 §11 si rechazada
  "entrada": { "id": "…", "asiento_etiqueta": "F-12", "sala_numero": 3, "tipo_entrada": "adulto_mayor" },
  "verificar": { "documento": true, "documento_texto": "DNI que acredite 60 años o más", "edad_18": true },
  "aforo": { "dentro": 57, "capacidad": 180 }
}
```

- La respuesta es **siempre `200`** si la petición es válida; el rechazo de la entrada va en `resultado`. Repetir el mismo `id` devuelve el mismo resultado sin efecto adicional.
- `verificar.documento` = entrada con tarifa reducida; `verificar.edad_18` = película `M18` (RF-ING-05).

### 8.3 Sincronización de validaciones hechas sin conexión

```json
// POST /ingreso/sincronizaciones       (máx. 500 validaciones por petición)
{
  "dispositivo_id": "…",
  "validaciones": [
    { "id": "0193…", "tipo": "ingreso", "entrada_id": "…", "funcion_id": "…",
      "resultado": "aceptada", "motivo_rechazo": null,
      "ocurrida_en": "2026-11-19T19:12:44-05:00", "hlc": "1795300364000-000003-0193…" }
  ]
}

// 200
{ "resultados": [ { "id": "0193…", "estado": "registrada", "conflicto": "ninguno" } ] }
```

`estado`: `registrada` o `ya_registrada` (el `id` ya existía). `conflicto`: `ninguno`, `duplicada` (otra validación ya había usado la entrada) o `entrada_no_vigente` (la entrada estaba anulada o en reventa). El servidor **nunca rechaza** una validación aceptada sin conexión: la registra y marca el conflicto (RN-39).

## 9. Reventa (`reventa`)

| Método y ruta | Quién | Entrada | Respuesta | Errores propios | Req. |
|---|---|---|---|---|---|
| `POST /reventas` | dueño de la entrada | `{entrada_id, precio}` | `201 oferta` | `NO_REVENDIBLE` (`datos.motivo`: `tipo_entrada`, `cortesia`, `estado`, `funcion_iniciada`, `precio_mayor_al_pagado`, `maximo_ofertas`) | RF-CLI-15, RN-31, 32, 34 |
| `DELETE /reventas/{id}` | vendedor | — | `200 oferta` (`retirada`) | `ESTADO_INVALIDO`, `OFERTA_NO_DISPONIBLE` (reservada por un comprador) | RN-33 |
| `GET /yo/reventas` | cliente | — | `{items: [oferta]}` | — | RF-CLI-15 |
| `GET /funciones/{id}/reventas` | cliente | — | `{items: [oferta]}` publicadas y sin reserva vigente | — | RF-CLI-15 |
| `POST /reventas/{id}/compras` | cliente (no el vendedor) | `{comprobante}` (como §6.2) | `201 compra` con `origen: "reventa"` y `vence_en` = ahora + `apartado_duracion_seg`. Se paga con `POST /compras/{id}/pagos` | `PASE_REQUERIDO`, `OFERTA_NO_DISPONIBLE`, `VENTA_CERRADA`, `VALIDACION` | RN-34 |

```json
// oferta
{ "id": "…", "entrada_id": "…", "funcion": { /* funcion_resumen */ }, "asiento_etiqueta": "F-12",
  "precio": "18.00", "comision": "1.80", "neto": "16.20",
  "estado": "publicada", "publicada_en": "…", "cerrada_en": null }
```

`comision = redondear_al_centimo(precio × reventa_comision_pct / 100)`; `neto = precio − comision`.

## 10. Comprobantes, notificaciones, reclamos

| Método y ruta | Quién | Entrada | Respuesta | Req. |
|---|---|---|---|---|
| `GET /compras/{id}/comprobantes` | dueño · `reporte.exportar` | — | `{items: [comprobante]}` | RF-CLI-10 |
| `GET /comprobantes/{id}` | dueño · `reporte.exportar` | — | `comprobante` | RF-CLI-10 |
| `GET /comprobantes/{id}/pdf` | dueño · `reporte.exportar` | — | `application/pdf` | RF-CLI-10 |
| `GET /yo/notificaciones` | con sesión | paginación | `{items: [{id, tipo, titulo, cuerpo, datos, leida_en, creado_en}], no_leidas}` | RF-CLI-14 |
| `POST /yo/notificaciones/{id}/lectura` | con sesión | — | `204` | RF-CLI-14 |
| `POST /reclamos` | público o cliente | §10.1 | `201 {numero, codigo_seguimiento, vence_en}` y copia por correo | RF-CLI-22 |
| `GET /reclamos/{numero}?codigo_seguimiento=` | público | — | `{numero, tipo, estado, registrado_en, vence_en, respuesta, respondido_en}` | RF-CLI-22 |
| `GET /yo/reclamos` | cliente | — | `{items: [...]}` | RF-CLI-22 |
| `GET /admin/reclamos?estado=` | `reclamo.gestionar` (sede) | — | `{items: [reclamo_completo]}` | RNF-LEG-03 |
| `POST /admin/reclamos/{id}/atencion` | `reclamo.gestionar` (sede) | — | `200` (`en_atencion`) | RNF-LEG-03 |
| `POST /admin/reclamos/{id}/respuesta` | `reclamo.gestionar` (sede) | `{respuesta}` (≥ 20 caracteres) | `200` (`respondido`); envía correo | RNF-LEG-03 |

```json
// comprobante
{ "id": "…", "tipo": "boleta", "serie": "B001", "numero": 123, "estado": "emitido",
  "total": "37.50", "base_imponible": "31.78", "igv": "5.72", "es_gratuita": false,
  "receptor": { "doc_tipo": null, "doc_numero_enmascarado": null, "nombre": null },
  "comprobante_afectado": null, "emitido_en": "…" }
```

### 10.1 Reclamo

```json
{
  "tipo": "reclamo",                   // "reclamo" (sobre el servicio) | "queja" (sobre la atención)
  "sede_id": "…",
  "nombre": "…", "doc_tipo": "dni", "doc_numero": "12345678",
  "domicilio": "…", "telefono": "…", "correo": "…",
  "es_menor": false, "apoderado_nombre": null,
  "bien_tipo": "servicio", "monto_reclamado": "37.50",
  "descripcion": "…", "pedido": "…",
  "codigo_compra": "KC-7H2K9QXM"
}
```

## 11. Taquilla y caja (`caja`)

| Método y ruta | Quién | Entrada | Respuesta | Errores propios | Req. |
|---|---|---|---|---|---|
| `POST /taquilla/turnos` | `caja.operar` | `{fondo_inicial}` | `201 turno` | `ESTADO_INVALIDO` (ya tiene uno abierto) | RF-TAQ-04 |
| `GET /taquilla/turnos/actual` | `caja.operar` | — | `200 turno` con el arqueo parcial | `TURNO_CAJA_REQUERIDO` | RF-TAQ-04 |
| `POST /taquilla/turnos/actual/cierre` | `caja.operar` | `{efectivo_contado, motivo_diferencia?}` | `200 turno` (`cerrado`) | `VALIDACION` (hay diferencia y falta motivo), `ESTADO_INVALIDO` (hay apartados activos del turno) | RF-TAQ-04, RN-46 |

```json
// turno
{ "id": "…", "estado": "abierto", "sede_id": "…", "abierto_en": "…", "cerrado_en": null,
  "fondo_inicial": "200.00",
  "ventas": { "efectivo": "540.00", "yape": "310.50", "tarjeta": "126.00" },
  "reembolsos_efectivo": "36.00",
  "efectivo_esperado": "704.00",       // fondo + ventas en efectivo − reembolsos en efectivo
  "efectivo_contado": null, "diferencia": null, "motivo_diferencia": null }
```

La venta en taquilla usa los mismos `POST /apartados`, `POST /compras` y `POST /compras/{id}/pagos` (el servidor deduce el canal por el rol). Venta anónima: no se envía cuenta (RF-TAQ-06).

## 12. Administración del catálogo (`catalogo`)

| Método y ruta | Quién | Entrada | Errores propios | Req. |
|---|---|---|---|---|
| `GET/POST /admin/sedes` · `PATCH /admin/sedes/{id}` | `sede.administrar` (S-43) | `{codigo, nombre, ciudad, zona_precio, direccion, activa?}` (`codigo`: 3 letras mayúsculas, único). Una sede nueva no vende hasta que se publique una versión de precios con sus precios base (E09 §2.5 regla 2). No se desactiva una sede con funciones futuras no canceladas | `VALIDACION`, `ESTADO_INVALIDO` | RF-OPE-01 |
| `GET/POST /admin/peliculas` · `PATCH /admin/peliculas/{id}` | `pelicula.administrar` | `{titulo, sinopsis, duracion_min, clasificacion, generos, poster_url, estreno_en, popularidad_estimada}` | — | RF-OPE-01 |
| `GET/POST /admin/salas` · `PATCH /admin/salas/{id}` | `catalogo.administrar` (sede) | `{sede_id, numero, tipo}` | — | RF-OPE-01 |
| `PUT /admin/salas/{id}/asientos` | `catalogo.administrar` (sede) | `{asientos: [{fila, numero, columna, tipo, pareja: "<fila>-<numero>"?}]}`; reemplaza la distribución si la sala no tiene funciones futuras | `ESTADO_INVALIDO` | RF-OPE-01 |
| `GET /admin/funciones?sede_id&fecha` · `POST /admin/funciones` | `catalogo.administrar` (sede) | `{pelicula_id, sala_id, inicia_en, formato, idioma, venta_desde?}` | `FUNCION_SE_CRUZA` (`datos.funcion_id`), `SALA_SIN_3D`, `VALIDACION` (inicio en el pasado, fuera de 11:00–23:30, o la versión de precios vigente no tiene precio base para esa sede, formato y clase) | RF-OPE-01, RN-01 a 03 |
| `PATCH /admin/funciones/{id}` | `catalogo.administrar` (sede) | Igual; solo si `programada` y sin ventas | `ESTADO_INVALIDO`, `FUNCION_SE_CRUZA` | RF-OPE-01 |
| `POST /admin/funciones/{id}/cancelacion` | `funcion.cancelar` (sede) | `{motivo}` | `ESTADO_INVALIDO` (`en_curso`, `finalizada` o ya `cancelada`) | RF-OPE-02 |
| `POST /admin/funciones/{id}/reprogramacion` | `funcion.cancelar` (sede) | `{inicia_en, sala_id?, motivo}` → `201` con la función nueva | `FUNCION_SE_CRUZA`, `ESTADO_INVALIDO` | RF-OPE-02, S-20 |
| `POST /admin/funciones/{id}/bloqueos` | `asiento.bloquear` (sede) | `{asiento_ids, motivo}` | `ASIENTO_NO_DISPONIBLE` (alguno no está `libre`) | RF-OPE-03 |
| `DELETE /admin/funciones/{id}/bloqueos` | `asiento.bloquear` (sede) | `{asiento_ids}` | `ESTADO_INVALIDO` | RF-OPE-03 |

La respuesta de cancelación es `202 {funcion_id, estado: "cancelada", compras_afectadas: n}`: la función queda cancelada de inmediato; los avisos y las opciones a los compradores se procesan en segundo plano (E09 §8).

## 13. Precios, parámetros y aprobaciones

| Método y ruta | Quién | Entrada | Respuesta / errores | Req. |
|---|---|---|---|---|
| `GET /admin/tipos-entrada` · `POST /admin/tipos-entrada` · `PUT /admin/tipos-entrada/{codigo}` | `precio.administrar` | `POST`: `{codigo, abreviatura, nombre, descuento_pct, documento_texto}` (un tipo nuevo nunca es revendible; si tiene descuento, exige documento). `PUT`: `{nombre, descuento_pct, requiere_documento, documento_texto, activo}` (el código y la abreviatura no cambian) | `VALIDACION`: código o abreviatura repetidos o con formato inválido (E06 §4), `CO` como abreviatura, descuento sin `documento_texto`, `adulto` con descuento o desactivado, `discapacidad` desactivado. Queda en auditoría (`precio.tipo_entrada_creado`, `precio.tipo_entrada_modificado`) | RF-GER-15 |
| `GET /admin/versiones-precios` | `precio.administrar` | — | `{items: [version_resumen], vigente_id}` | RF-GER-06 |
| `POST /admin/versiones-precios` | `precio.administrar` | `{basada_en_id?, nota}` | `201 version` en `borrador` (copia de la base, o de la vigente) | RF-GER-06 |
| `GET /admin/versiones-precios/{id}` | `precio.administrar` | — | `version` (§13.1) | RF-GER-01, 02 |
| `PUT /admin/versiones-precios/{id}` | `precio.administrar` | `version` completa (solo `borrador` o `rechazada`) | `PRECIO_INVALIDO` (`datos.errores`), `ESTADO_INVALIDO` | RF-GER-01 a 04 |
| `POST /admin/versiones-precios/{id}/simulacion` | `precio.administrar` | `{semana_inicio}` | §13.2 | RF-GER-05 |
| `POST /admin/versiones-precios/{id}/publicacion` | `precio.administrar` | `{vigente_desde, vigente_hasta?}` | `200 version` (`aprobada`) o `202 {codigo: "REQUIERE_APROBACION", solicitud_aprobacion_id}`; `PRECIO_INVALIDO` | RF-GER-06, 08 |
| `GET /admin/parametros` · `PUT /admin/parametros/{clave}` | `parametro.administrar` | `{valor}` | `VALIDACION` (fuera de mínimo y máximo) | RF-GER-16 |
| `GET /admin/aprobaciones?estado=` | `aprobacion.resolver` | — | `{items: [{id, tipo, solicitante, resumen, estado, creado_en}]}` | RF-GER-08, 09 |
| `POST /admin/aprobaciones/{id}/aprobacion` | `aprobacion.resolver` | `{comentario?}` | `200`; `AUTOAPROBACION_PROHIBIDA`, `ESTADO_INVALIDO`, `ASIENTO_NO_DISPONIBLE` (cortesía) | RN-20, 21 |
| `POST /admin/aprobaciones/{id}/rechazo` | `aprobacion.resolver` | `{comentario}` | `200`; `AUTOAPROBACION_PROHIBIDA` | RN-20, 21 |

Volver a una versión anterior (RF-GER-06) = `POST /admin/versiones-precios` con `basada_en_id` de esa versión, y publicarla.

### 13.1 `version`

```json
{
  "id": "…", "numero": 7, "estado": "borrador", "nota": "Ajuste de verano",
  "tope_descuento_pct": "50.00",
  "vigente_desde": null, "vigente_hasta": null, "basada_en_id": "…",
  "precios_base": [
    { "sede_id": "…", "formato": "2D", "clase_precio": "regular", "monto": "18.00", "piso": "9.00", "techo": "30.00" }
  ],
  "reglas": [
    { "id": "…", "nombre": "Lunes a miércoles con baja demanda", "prioridad": 10, "ajuste_pct": "-30.00", "activa": true,
      "condiciones": { "dias_semana": [1, 2, 3], "hora_desde": null, "hora_hasta": null,
                       "ocupacion_actual_min": null, "ocupacion_actual_max": null,
                       "ocupacion_esperada_min": null, "ocupacion_esperada_max": 0.40,
                       "sede_ids": null, "formatos": null, "clases_precio": null } }
  ]
}
```

Semántica exacta de `condiciones` en E09 §2.2. Días: 1 = lunes … 7 = domingo.

### 13.2 Simulación

```json
{
  "semana_inicio": "2026-11-19",
  "funciones_evaluadas": 1470,
  "resumen": {
    "precio_adulto_promedio_actual": "17.40", "precio_adulto_promedio_nuevo": "15.90",
    "ingreso_esperado_actual": "412300.00", "ingreso_esperado_nuevo": "431050.00"
  },
  "errores": [ { "funcion_id": "…", "clase_precio": "regular", "tipo_entrada": "nino", "motivo": "PRECIO_INVALIDO" } ],
  "requiere_aprobacion": true,
  "cambios_grandes": [ { "tipo": "regla", "nombre": "Lunes a miércoles…", "cambio_pct": "-45.00" } ],
  "detalle": [
    { "funcion_id": "…", "clase_precio": "regular", "precio_adulto_actual": "18.00", "precio_adulto_nuevo": "12.50",
      "reglas_aplicadas": ["Lunes a miércoles con baja demanda"], "tope_aplicado": false, "limite_aplicado": null }
  ]
}
```

`ingreso_esperado` = Σ (precio adulto × entradas esperadas del pronóstico); sin pronóstico usa 50 % de la capacidad. `limite_aplicado`: `"piso"`, `"techo"` o `null`. Si `errores` no está vacío, la publicación responde `PRECIO_INVALIDO`.

## 14. Cortesías, finanzas, auditoría, pronóstico y reportes

| Método y ruta | Quién | Entrada | Respuesta / errores | Req. |
|---|---|---|---|---|
| `POST /admin/cortesias` | `cortesia.emitir` (sede) | `{motivo, destinatario_correo?, items: [{funcion_id, asiento_ids}]}` (una operación puede abarcar varias funciones) | `201 cortesia` (`emitida`, con `entradas`) o `202 {codigo: "REQUIERE_APROBACION", solicitud_aprobacion_id, cortesia_id}` si la operación suma más de `cortesia_umbral_masiva`; `CUPO_CORTESIA_EXCEDIDO`, `ASIENTO_NO_DISPONIBLE`, `VALIDACION` (motivo < 10 caracteres) | RF-GER-09, RN-20 |
| `GET /admin/cortesias?funcion_id&desde&hasta` | `cortesia.emitir` (sede) | — | `{items: [cortesia]}`; cada cortesía `emitida` trae sus `entradas` con `token_qr`, para imprimirlas si no se envió correo | RF-GER-09 |
| `POST /admin/reembolsos-manuales` **[idem]** | `reembolso.manual` | `{compra_id, entrada_ids?, monto?, motivo_texto}` | `201 reembolso`; `VALIDACION` (motivo < 10 caracteres; monto mayor al saldo reembolsable) | RF-FIN-02 |
| `GET /admin/reembolsos?estado&desde&hasta` | `reembolso.manual` | — | `{items: [reembolso]}` | RF-FIN-02 |
| `GET /admin/conciliacion/diferencias?estado=` | `conciliacion.gestionar` | — | `{items: [diferencia]}` | RF-FIN-01 |
| `POST /admin/conciliacion/ejecuciones` | `conciliacion.gestionar` | `{fecha}` | `202` (ejecuta la conciliación de ese día) | RF-FIN-01 |
| `POST /admin/conciliacion/diferencias/{id}/resolucion` | `conciliacion.gestionar` | `{resolucion}` | `200 diferencia` | RF-FIN-01 |
| `GET /admin/reportes/{tipo}.csv` | `reporte.exportar` | `tipo` ∈ `ventas`, `reembolsos`, `cortesias`; `?desde&hasta&sede_id` | `text/csv` (UTF-8 con BOM, separador `;`) | RF-FIN-03 |
| `GET /admin/auditoria?entidad&accion&actor_id&desde&hasta` | `auditoria.ver` | paginación | `{items: [{seq, ocurrido_en, actor_id, actor_rol, accion, entidad, entidad_id, datos, hash}]}` | RF-FIN-04 |
| `GET /admin/auditoria/verificacion` | `auditoria.ver` | — | `{integra: true, registros: 5321, ultimo_hash}` o `{integra: false, primer_seq_alterado: 4410}` | RF-ADM-03 |
| `GET /admin/alertas-antifraude?estado=` · `POST /admin/alertas-antifraude/{id}/revision` | `antifraude.ver` | — | lista · `200` | RF-ADM-04 |
| `GET /admin/pronosticos/funciones?semana_inicio&sede_id` | `pronostico.ver` (sede) | — | `{corrida, items: [{funcion_id, pelicula_titulo, inicia_en, capacidad, entradas_esperadas, ocupacion_esperada}]}` | RF-OPE-04 |
| `GET /admin/pronosticos/dulceria?semana_inicio&sede_id` | `pronostico.ver` (sede) | — | `{corrida, items: [{fecha, producto, unidades_esperadas}]}` | RF-OPE-04 |
| `GET /admin/pronosticos/corridas` · `POST /admin/pronosticos/corridas` | `pronostico.ver` | `{semana_inicio}` | lista con métricas · `202` | RNF-DAT-01 |
| `GET /admin/panel?desde&hasta&sede_id` | `panel.ver` | — | `{ventas_por_dia, ocupacion_por_sede, por_medio_de_pago, por_tipo_entrada, pronostico_vs_real}` | RF-GER-12 |

## 15. Eventos, avisos de pasarela y salud

| Método y ruta | Quién | Descripción |
|---|---|---|
| `GET /eventos?canal=…&canal=…` | con sesión | Flujo SSE (contrato en E08 §3). Máximo 4 canales por conexión |
| `POST /webhooks/pasarela/{pasarela}` | La pasarela (firma verificada) | Contrato en E08 §5.3. Responde `200` si la firma es válida (aunque el aviso sea repetido); `401 FIRMA_INVALIDA` si no |
| `GET /salud/vivo` | público | `200 {estado: "ok"}` si el proceso responde |
| `GET /salud/listo` | público | `200` si PostgreSQL y Redis responden; `503` si no (lo usa `proxy` para sacar la réplica de la rotación) |

La API de apoyo a pruebas (`/api/prueba/*`) está en [V03](../verificacion/V03-entorno-y-soporte-de-pruebas.md) §2 y **no existe** cuando `KC_ENTORNO = demo`.
