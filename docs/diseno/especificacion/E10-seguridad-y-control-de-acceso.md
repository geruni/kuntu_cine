# E10 · Seguridad y control de acceso

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> Aquí están los **controles que se construyen**. El análisis de amenazas que los justifica (STRIDE, RNF-SEG-01) está en [A05](../aprendizaje/A05-modelo-de-amenazas-stride.md). El marco legal está en [A06](../aprendizaje/A06-legal-peru.md).

## 1. Principios

1. **El servidor decide todo.** El navegador nunca envía precios, estados, roles ni resultados de pago.
2. **Negar por defecto.** Toda ruta exige sesión y permiso salvo las marcadas `público` en E07.
3. **Mínimo privilegio** (RF-ADM-01): cada rol tiene solo los permisos de §4, limitados a su sede cuando aplica.
4. **Defensa en capas:** validación de entrada → control de acceso → regla de negocio → restricción en la base de datos.
5. **Mínimos datos** (RNF-LEG-01): no se pide ni se guarda lo que no hace falta; el QR, el manifiesto y los eventos no llevan datos personales.

## 2. Autenticación

### 2.1 Clientes: sin contraseña (RF-CLI-17)

| Método | Regla |
|---|---|
| **Código por correo** (siempre disponible; es el respaldo) | 6 dígitos generados con `secrets`. Vence a los 10 min. Un solo uso. Máximo 5 intentos por código. Pedir otro código invalida el anterior. Se guarda solo `HMAC-SHA-256(KC_CLAVE_SESION, correo ‖ codigo)`. `POST /autenticacion/codigos` responde siempre `202` y tarda lo mismo exista o no la cuenta |
| **Llave de acceso (passkey, WebAuthn)** (opcional; se ofrece tras el primer ingreso) | Librerías `webauthn` (servidor) y `@simplewebauthn/browser`. RP ID = dominio de `KC_URL_PUBLICA`. Credencial descubrible; verificación de usuario `preferred`; atestación `none`. El desafío vive 5 min en Redis. Se verifica y actualiza el contador de firmas |
| Registro | Un correo sin cuenta recibe `token_registro` (firmado con HMAC, vence en 15 min). `POST /cuentas` exige nombre, `declara_mayor_edad = true` (RN-43) y la versión aceptada de términos y privacidad (RF-CLI-21) |

### 2.2 Personal: contraseña + segundo factor obligatorio (RF-ADM-02)

| Elemento | Regla |
|---|---|
| Contraseña | Mínimo 12 caracteres; se rechaza si está en la lista de contraseñas comunes incluida en el repositorio. Hash **Argon2id** (memoria 19 MiB, 2 iteraciones, paralelismo 1) |
| Primera vez | `admin_ti` crea la cuenta con una contraseña inicial; `personal.debe_cambiar_contrasena = true` obliga a `PUT /yo/contrasena` antes de cualquier otra acción |
| TOTP | RFC 6238: SHA-1, 6 dígitos, 30 s, tolerancia ± 1 paso. Secreto de 160 bits, cifrado en reposo. Un código no se puede usar dos veces (`totp_ultimo_paso`) |
| Flujo | Contraseña correcta → sesión **sin** segundo factor (solo puede llamar a las rutas de TOTP y de contraseña; lo demás responde `MFA_REQUERIDO`) → TOTP correcto → se emite un **token de sesión nuevo** con `mfa_verificado_en` |
| Enrolamiento | La primera vez, `…/totp/enrolamiento` entrega el secreto (como URI `otpauth://` para QR); queda activo al verificar el primer código |
| Pérdida del factor | Solo `admin_ti` puede restablecerlo (`…/restablecimiento-mfa`); queda en auditoría |

### 2.3 Sesiones (RF-CLI-19)

| Tema | Regla |
|---|---|
| Token | 256 bits aleatorios en base64url. En la base solo se guarda su SHA-256 (`sesion.token_hash`) |
| Cookie | `kc_sesion=<token>; HttpOnly; Secure; SameSite=Lax; Path=/` |
| Duración | Cliente: 30 días desde el último uso (se renueva a lo sumo una vez por hora). Personal: 12 h absolutas |
| CSRF | Cookie `kc_csrf` (legible por la aplicación) = `HMAC(KC_CLAVE_SESION, id de sesión)`. Toda petición que modifica debe traerla en `X-KC-CSRF` y tener cabecera `Origin` igual a `KC_URL_PUBLICA` |
| Caché | La sesión se cachea 60 s en Redis (`kc:sesion:<hash>`); cerrar o revocar una sesión borra la clave |
| Listar y cerrar | `GET /yo/sesiones`, `DELETE /yo/sesiones/{id}` |
| Revocación automática | Al cambiar rol, sede o estado de un usuario de personal; al borrar la cuenta; al restablecer el segundo factor |
| Reautenticación | `DELETE /yo` exige un código de acceso emitido en los últimos 10 min |

## 3. Autorización

```python
# cuentas/fachada.py
def exigir_permiso(usuario: Usuario, permiso: str, sede_id: UUID | None = None) -> None:
    # 1. usuario.rol debe tener el permiso (tabla de §4)                    → SIN_PERMISO
    # 2. si el rol tiene alcance de sede para ese permiso:
    #       sede_id es obligatorio y debe ser igual a usuario.sede_id        → SIN_PERMISO
    # 3. personal sin mfa_verificado_en                                      → MFA_REQUERIDO
```

Reglas:

1. La tabla permiso → roles vive en **un solo archivo** (`cuentas/permisos.py`). Los routers declaran el permiso con una dependencia de FastAPI; ningún router compara roles a mano.
2. `sede_id` se obtiene **del recurso en la base de datos** (la sede de la función, de la sala, del turno), nunca de un parámetro que envía el cliente.
3. Recursos de un cliente (compras, entradas, apartados, ofertas, reclamos): si no es el dueño, la respuesta es `404 NO_ENCONTRADO` (no revela que existe).
4. Una prueba automática recorre **todas** las rutas de `openapi.json` y verifica que cada una es `público` o declara un permiso (T-010).

## 4. Matriz de permisos (sección 8 de los requerimientos)

"sede" = solo recursos de su sede. "✓" = todas las sedes.

| Permiso | `cajero` | `personal_ingreso` | `supervisor_sede` | `operaciones` | `gerencia_comercial` | `finanzas` | `admin_ti` |
|---|---|---|---|---|---|---|---|
| `taquilla.vender` | sede | | | | | | |
| `caja.operar` | sede | | | | | | |
| `ingreso.validar` | | sede | sede | | | | |
| `aforo.ver` | | | sede | sede | ✓ | | |
| `lectores.ver` | | | sede | | | | |
| `catalogo.administrar` | | | | sede | | | |
| `sede.administrar` | | | | ✓ (S-43) | | | |
| `pelicula.administrar` | | | | ✓ (S-42) | | | |
| `funcion.cancelar` | | | | sede | | | |
| `asiento.bloquear` | | | | sede | | | |
| `pronostico.ver` | | | | sede | ✓ | | |
| `precio.administrar` | | | | | ✓ | | |
| `preventa.administrar` | | | | | ✓ | | |
| `parametro.administrar` | | | | | ✓ | | |
| `panel.ver` | | | | | ✓ | | |
| `cortesia.emitir` | | | sede (cupo) | | ✓ | | |
| `aprobacion.resolver` | | | | | ✓ (otro gerente) | | |
| `reembolso.manual` | | | | | | ✓ | |
| `conciliacion.gestionar` | | | | | | ✓ | |
| `reporte.exportar` | | | | | | ✓ | |
| `reclamo.gestionar` | | | sede (S-27) | | | ✓ (S-27) | |
| `auditoria.ver` | | | | | ✓ | ✓ | ✓ |
| `antifraude.ver` | | | | | | ✓ | ✓ |
| `personal.administrar` | | | | | | | ✓ |

El rol `cliente` no tiene permisos de esta tabla: accede solo a sus propios recursos (regla 3 de §3).

## 5. Separación de funciones (RF-GER-08, RF-GER-09)

| Regla | Dónde se impone |
|---|---|
| Nadie aprueba su propia solicitud | Servicio (`AUTOAPROBACION_PROHIBIDA`) **y** restricción `CHECK (aprobador_id <> solicitante_id)` |
| Un cambio grande de precio no rige sin un segundo gerente | La versión queda `pendiente_aprobacion`; el motor solo usa versiones `aprobada` |
| Una cortesía masiva no se emite sin aprobación | Los asientos quedan `bloqueado` hasta resolver |
| `admin_ti` gestiona usuarios pero no precios, reembolsos ni cortesías | Matriz de §4 |
| Quien cobra en efectivo no audita su caja | El cierre con diferencia notifica a `finanzas` y queda en auditoría |

## 6. Criptografía aplicada

| Uso | Algoritmo | Llave | Dónde vive la llave |
|---|---|---|---|
| Firma del QR (RF-CLI-09) | Ed25519 | Par por `kid` | Privada: `llave_firma.clave_privada_cifrada`. Pública: se reparte a los lectores |
| Cifrado de datos sensibles (RNF-SEG-05) | AES-256-GCM | `KC_CLAVE_DATOS` | Variable de entorno |
| Búsqueda sobre datos cifrados | HMAC-SHA-256 (índice ciego) | `KC_CLAVE_INDICE` | Variable de entorno |
| Contraseñas del personal | Argon2id | Sal aleatoria por contraseña | En el propio hash |
| Códigos de acceso, CSRF, token de registro | HMAC-SHA-256 | `KC_CLAVE_SESION` | Variable de entorno |
| Tokens de sesión | 256 bits aleatorios; se guarda SHA-256 | — | — |
| Avisos de la pasarela (RF-SIS-02) | HMAC-SHA-256 | `KC_PASARELA_SECRETO_WEBHOOK` | Variable de entorno |
| Auditoría (RF-ADM-03) | SHA-256 encadenado | — | — |
| Segundo factor | TOTP (HMAC-SHA-1, RFC 6238) | Secreto por usuario, cifrado con AES-256-GCM | `personal.totp_secreto_cifrado` |
| Transporte | TLS 1.2 o 1.3 | Certificado | `proxy` (local: `mkcert`); nube: el proveedor |

**Formato de un valor cifrado** (`*_cifrado`):

```
byte 0      : versión de la llave (0x01)
bytes 1–12  : nonce aleatorio de 96 bits (nuevo en cada cifrado)
resto       : texto cifrado + etiqueta de autenticación de 16 bytes
datos asociados (AAD): "<tabla>.<columna>"      -- impide mover un valor cifrado a otra columna
```

Reglas: solo primitivas de la librería `cryptography` (en el navegador, `@noble/ed25519`); nada de criptografía propia. Aleatoriedad solo con `secrets` (Python) y `crypto.getRandomValues` (navegador). Comparación de códigos, firmas y tokens en **tiempo constante** (`hmac.compare_digest`). Un guion (`guiones/generar_llaves.py`) crea las llaves locales; nunca se confirman en el repositorio.

## 7. Protección de datos y privacidad (Ley N.º 29733)

### 7.1 Inventario de datos personales

| Dato | Dónde | Para qué | Protección | Conservación |
|---|---|---|---|---|
| Correo, nombre | `cuenta` | Identificar la cuenta, enviar entradas | Control de acceso | Hasta borrar la cuenta |
| DNI | `cuenta.dni_cifrado`, `compra.receptor_doc_cifrado`, `comprobante.receptor_doc_cifrado` | Boleta > S/ 700, tarifa por discapacidad (RN-44) | AES-256-GCM | En `comprobante`: plazo tributario (AV-01). En el resto: hasta borrar la cuenta |
| RUC y razón social | `compra`, `comprobante` | Factura | AES-256-GCM (RUC) | Plazo tributario |
| Teléfono | `cuenta.telefono_cifrado`, `reclamo.telefono_cifrado` | Contacto opcional; reclamo | AES-256-GCM | Hasta borrar la cuenta / plazo del reclamo |
| Domicilio, documento del reclamante | `reclamo` | Libro de Reclamaciones (AV-10) | AES-256-GCM | Plazo legal del reclamo |
| Consentimientos | `consentimiento` | Probar el consentimiento | Solo inserción | Mientras exista la relación |
| Dispositivo de la sesión | `sesion.dispositivo` | Mostrar sesiones activas | — | Hasta cerrar la sesión |
| Datos de tarjeta, celular y código de Yape | **No se guardan** (RNF-SEG-04) | — | Tokenización en la pasarela | — |

No se guardan direcciones IP en tablas de negocio. No se pide fecha de nacimiento (S-28).

### 7.2 Derechos del titular (RF-CLI-20)

| Derecho | Implementación |
|---|---|
| Consentimiento separado de marketing | `consentimiento` con tipo `marketing`, independiente de `terminos` y `privacidad`; se retira con `PUT /yo/consentimientos/marketing` |
| Acceso y portabilidad | `GET /yo/datos`: archivo JSON con todo lo que el sistema tiene del titular |
| Cancelación (borrado) | `DELETE /yo` (algoritmo abajo) |
| Rectificación | `PATCH /yo` |

```
DELETE /yo  (tras verificar el código reciente):
  tiene entradas 'vigente' o 'en_reventa' de funciones futuras, reembolsos sin completar
  u opciones de cancelación pendientes                         → CUENTA_CON_ENTRADAS_VIGENTES   (S-37)
  T:
    cuenta: correo, nombre, dni_*, telefono_* = NULL ; estado = 'eliminada' ; eliminada_en = ahora
    borrar: sesion, credencial_passkey, codigo_acceso, notificacion, correo_saliente pendiente
    compra: receptor_doc_cifrado = NULL, receptor_nombre = NULL, correo_entrega = NULL
    se conservan: comprobante (obligación tributaria, RN-45), consentimiento, reclamo, compra y entrada sin datos personales
    auditoria 'cuenta.eliminada' ; outbox cuenta.eliminada
  cerrar todas las sesiones (borra la caché en Redis)
```

### 7.3 Registros sin datos personales (RNF-SEG-08)

- Registros en JSON con `structlog`. Un procesador final aplica **lista de campos permitidos** por evento y, como red de seguridad, borra todo valor que parezca un correo, un número de 8 a 16 dígitos seguidos o un texto de más de 40 caracteres en base64.
- Nunca se registran: cuerpos de peticiones o respuestas, cabeceras `Cookie` y `Authorization`, `token_qr`, códigos, nombres, correos, documentos, teléfonos.
- Sí se registran: `traza_id`, `cuenta_id` (identificador sin significado), `rol`, ruta, código de respuesta, duración, `codigo` de error, identificadores de entidades.
- Lo mismo aplica a los atributos de las trazas de OpenTelemetry.

## 8. Transporte y cabeceras (RNF-SEG-03)

`proxy` termina TLS (mínimo 1.2; cifrados modernos) y redirige HTTP a HTTPS. Cabeceras en **todas** las respuestas:

```
Strict-Transport-Security: max-age=31536000; includeSubDomains
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:;
    font-src 'self'; connect-src 'self' <origen de tokenización de la pasarela>; worker-src 'self';
    manifest-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
```

Sin `'unsafe-inline'` ni `'unsafe-eval'`: la aplicación web no usa guiones ni estilos en línea. La cámara se permite solo al propio origen (lector de QR). La API no envía cabeceras CORS: la aplicación y la API comparten origen.

## 9. Endurecimiento de la API

| Tema | Regla |
|---|---|
| Validación | Modelos Pydantic con `extra = 'forbid'`; longitudes máximas en todo texto; listas acotadas (≤ 10 asientos, ≤ 500 validaciones) |
| Tamaño | Cuerpo máximo 64 KB (1 MB en sincronización del lector) |
| SQL | Solo consultas parametrizadas (SQLAlchemy); prohibido concatenar texto en SQL |
| Salida | La aplicación web no usa `dangerouslySetInnerHTML`; el contenido legal en Markdown se convierte con una librería que escapa HTML |
| Asignación masiva | Los modelos de entrada listan explícitamente los campos editables; `estado`, `precio`, `rol` y `cuenta_id` nunca vienen del cliente |
| Enumeración | Identificadores UUID v7; `404` uniforme para recursos ajenos; `202` uniforme al pedir código |
| Errores | Sin trazas de pila ni mensajes de la base de datos |
| Archivos | No hay subida de archivos en esta versión |
| Exportación CSV | Se antepone `'` a toda celda que empiece con `=`, `+`, `-` o `@` (inyección de fórmulas) |
| Límite de peticiones | E09 §13 |
| Tiempos | Tiempo límite de 15 s por petición (salvo SSE); tiempo límite de sentencia SQL de 5 s |

## 10. Secretos (RNF-SEG-06)

- Solo en variables de entorno (`KC_*`): archivo `.env` local ignorado por git; en la nube, el gestor de secretos del proveedor y los secretos de GitHub Actions.
- `.env.ejemplo` lista las variables con valores falsos.
- `gitleaks` revisa cada cambio y el historial completo en la integración continua.
- Las llaves locales se generan con `make preparar`; cada entorno tiene llaves distintas.
- El arranque **falla** si falta una llave o si tiene menos de 32 bytes.

## 11. Catálogo de controles

Referenciados por el modelo de amenazas (A05) y por la trazabilidad (G03).

| ID | Control | Dónde está especificado |
|---|---|---|
| CS-01 | TLS 1.2+ con HSTS | §8 |
| CS-02 | Sesión con token opaco, cookie `HttpOnly; Secure; SameSite=Lax`, hash en la base | §2.3 |
| CS-03 | Protección CSRF (token + `Origin`) | §2.3 |
| CS-04 | Código de acceso de un solo uso, con vencimiento y límite de intentos | §2.1 |
| CS-05 | Llaves de acceso (WebAuthn) | §2.1 |
| CS-06 | Contraseña con Argon2id + TOTP obligatorio para el personal | §2.2 |
| CS-07 | RBAC con alcance por sede, verificado en el servidor en cada petición | §3, §4 |
| CS-08 | Verificación de propiedad del recurso (`404` si es ajeno) | §3 |
| CS-09 | Separación de funciones (aprobador ≠ solicitante, también en la base) | §5 |
| CS-10 | Idempotencia de pagos (clave del cliente + clave hacia la pasarela + índices únicos) | E09 §5, E06 §7 |
| CS-11 | Avisos de pasarela con HMAC, ventana de tiempo y deduplicación | E08 §5.3, E09 §5.5 |
| CS-12 | Tokenización en la pasarela: el sistema nunca ve datos de tarjeta | E07 §6.3 |
| CS-13 | Precio calculado y congelado en el servidor | E09 §2 |
| CS-14 | Restricciones de integridad en la base (asiento, intento, cruce de funciones) | E06 |
| CS-15 | QR firmado con Ed25519; la llave privada no sale del servidor | E09 §9 |
| CS-16 | Uso único de la entrada (estado en la base; manifiesto y registro local sin conexión) | E09 §10 |
| CS-17 | Registro de conflictos al sincronizar validaciones | E09 §10.3 |
| CS-18 | Entrada en reventa sin QR; entrada nueva para el comprador | E09 §11 |
| CS-19 | Cifrado AES-256-GCM de datos sensibles + índice ciego | §6 |
| CS-20 | Registros y trazas sin datos personales ni tokens | §7.3 |
| CS-21 | Auditoría encadenada con hash, ancla externa y tabla de solo inserción | E09 §12, E06 §10 |
| CS-22 | Límite de peticiones por origen y por cuenta | E09 §13 |
| CS-23 | Bloqueo temporal por intentos fallidos (acceso y pagos) | E09 §13 |
| CS-24 | Pase de la fila verificado en el servidor en mapa, apartado y eventos | E09 §6 |
| CS-25 | Límites de asientos por compra y por cuenta + alertas antifraude | E09 §3, §13 |
| CS-26 | Validación estricta de entrada y SQL parametrizado | §9 |
| CS-27 | Cabeceras de seguridad y CSP sin `unsafe-inline` | §8 |
| CS-28 | Secretos fuera del repositorio + escaneo de secretos | §10 |
| CS-29 | SAST, SCA, DAST y escaneo de imágenes en el flujo de integración | E11 §5 |
| CS-30 | Mínimo privilegio en la base (usuario de aplicación sin DDL) | E06 §1 |
| CS-31 | Tiempos límite, reintentos acotados y cortacircuitos | E09 §5.4 |
| CS-32 | Admisión controlada y límites de conexiones | E09 §6, E08 §3.4 |
| CS-33 | Respaldo y restauración probados | E11 §7 |
| CS-34 | Sesiones visibles y revocables; revocación al cambiar privilegios | §2.3 |
| CS-35 | API de pruebas y puntos de falla deshabilitados fuera de `local` y `prueba` | V03 §2 |
| CS-36 | Minimización: sin datos personales en QR, manifiesto ni eventos | §1, E08 |
| CS-37 | Métricas y alertas de seguridad (firmas inválidas, bloqueos, `403`) | E11 §6 |

## 12. Verificación frente a OWASP ASVS nivel 2 (RNF-SEG-02)

Referencia: ASVS 4.0.3. Existe la versión 5.0, que reorganiza los capítulos; confirmar con el docente cuál exige el curso y, si es la 5.0, reasignar esta tabla (decisión DT-14 de A10). El detalle requisito por requisito se entrega como lista de verificación en la tarea T-054.

| Capítulo ASVS | Controles que lo cubren | Alcance |
|---|---|---|
| V1 Arquitectura y modelado de amenazas | A05, E03 | Nivel 2 |
| V2 Autenticación | CS-04, CS-05, CS-06, CS-23 | Nivel 2 |
| V3 Gestión de sesiones | CS-02, CS-03, CS-34 | Nivel 2 |
| V4 Control de acceso | CS-07, CS-08, CS-09 | Nivel 2 |
| V5 Validación, saneamiento y codificación | CS-26, CS-27 | Nivel 2 |
| V6 Criptografía almacenada | CS-15, CS-19, §6 | Nivel 2 |
| V7 Errores y registros | CS-20, CS-21, CS-37 | Nivel 2 |
| V8 Protección de datos | CS-19, CS-36, §7 | Nivel 2 |
| V9 Comunicaciones | CS-01 | Nivel 2 |
| V10 Código malicioso | CS-29 | Top 10 (no se alcanza nivel 2) |
| V11 Lógica de negocio | CS-10, CS-13, CS-14, CS-24, CS-25 | Nivel 2 |
| V12 Archivos y recursos | No aplica (sin subida de archivos) | — |
| V13 API y servicios web | CS-11, CS-26 | Nivel 2 |
| V14 Configuración | CS-27, CS-28, CS-29, CS-35 | Nivel 2 |
