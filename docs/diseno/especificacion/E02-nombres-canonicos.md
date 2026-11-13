# E02 · Nombres canónicos

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> Todo nombre de este documento se escribe **exactamente igual** en código, base de datos, API, eventos, pruebas y documentos. Si hace falta un nombre nuevo, se añade aquí primero.

## 1. Convenciones

| Tema | Regla |
|---|---|
| Idioma | Los nombres del dominio van en **español, en ASCII** (sin tildes ni ñ: `nino`, `funcion`, `sesion`). Coinciden con el glosario de los requerimientos. Las palabras propias de una librería se dejan como son (`router`, `test_`, `schema`) |
| Python | `snake_case` para módulos, funciones y variables; `PascalCase` para clases; constantes en `MAYUSCULAS` |
| TypeScript | `camelCase` para variables y funciones; `PascalCase` para componentes y tipos. Los campos JSON de la API se usan tal cual (`snake_case`) |
| Tablas | Singular, `snake_case` (`asiento_funcion`). Clave primaria `id` (UUID v7) salvo que se indique otra |
| Columnas | Fechas con sufijo `_en` (`creado_en`), tipo `timestamptz`, siempre en UTC. Dinero con sufijo `_centimos` (entero). Claves foráneas `<tabla>_id` |
| API | Prefijo `/api/v1`. Recursos en plural y `kebab-case` (`/versiones-precios`). JSON en `snake_case`. Dinero como texto `"18.50"`. Fechas ISO 8601 con zona (`2026-11-12T19:30:00-05:00`) |
| Eventos de dominio | `<entidad>.<hecho_en_pasado>` (`compra.completada`) |
| Códigos de error | `MAYUSCULAS_CON_GUION_BAJO`, en español (`ASIENTO_NO_DISPONIBLE`) |
| Variables de entorno | Prefijo `KC_` |
| Claves de Redis | Prefijo `kc:` |
| Identificadores de diseño | Supuestos `S-nn` · casos borde `CB-nn` · casos de uso `CU-nn` · decisiones `ADR-nn` · amenazas `AM-nn` · controles `CS-nn` · criterios de aceptación `CA-<ID del requerimiento>-n` · tareas `T-nnn` · invariantes `INV-nn` |
| Zona horaria | `America/Lima` para mostrar; UTC para guardar |

## 2. Módulos del servidor (paquetes de `servidor/kuntur/`)

| Módulo | Responsabilidad en una línea |
|---|---|
| `plataforma` | Núcleo compartido: configuración, base de datos, reloj, errores, bandeja de salida, eventos en vivo, criptografía, observabilidad, puntos de falla |
| `parametros` | Parámetros de negocio editables sin desplegar |
| `auditoria` | Registro de auditoría encadenado con hash |
| `cuentas` | Clientes, personal, roles, inicio de sesión, sesiones, segundo factor, consentimientos, privacidad |
| `catalogo` | Sedes, salas, asientos, películas, funciones (administración) |
| `notificaciones` | Bandeja de la aplicación y correo |
| `antifraude` | Límites de peticiones, bloqueos temporales, alertas por reglas |
| `aprobaciones` | Solicitudes que exigen un segundo aprobador |
| `pronostico` | Historial sintético, entrenamiento, pronóstico de ocupación y dulcería |
| `precios` | Tipos de entrada, versiones de precios, reglas dinámicas, motor de cálculo, simulación |
| `inventario` | Estado de cada asiento por función, apartados, regla del asiento aislado, sugerencia de asientos |
| `comprobantes` | Boletas, facturas y notas de crédito |
| `caja` | Turnos de caja y arqueo |
| `fila` | Sala de espera, turnos, pases, preventas |
| `entradas` | Emisión de entradas, firma del QR, "mis entradas", manifiesto para lectores |
| `pagos` | Intentos de pago, pasarela, avisos (webhooks), reembolsos, conciliación |
| `compras` | Orquesta la compra (web y taquilla), cancelaciones y cambios de función |
| `ingreso` | Validación en puerta, sincronización, aforo, lectores |
| `cortesias` | Entradas de cortesía |
| `reventa` | Ofertas de reventa |
| `cartelera` | Lectura pública: cartelera, fichas, búsqueda, mapa de asientos con precios |
| `reclamos` | Libro de Reclamaciones virtual |
| `reportes` | Panel y exportaciones |
| `soporte_pruebas` | API de apoyo a las pruebas (solo en entornos `local` y `prueba`) |

## 3. Unidades de despliegue

| Nombre | Qué es |
|---|---|
| `proxy` | Nginx: TLS, micro-caché, límite de peticiones, sirve la aplicación web estática |
| `api` | Proceso HTTP del servidor (réplicas `api-1`, `api-2`) |
| `worker` | Proceso de fondo del servidor (una sola instancia) |
| `db` | PostgreSQL 17 |
| `redis` | Redis 7 (o compatible) |
| `simulador` | Simulador de la pasarela de pagos y del proveedor de comprobantes |
| `correo` | Mailpit (captura de correo en local) |
| `observabilidad` | Grafana + OpenTelemetry Collector + Prometheus + Loki + Tempo (imagen `grafana/otel-lgtm`) |
| `web` | Aplicación web (PWA) compilada; la sirve `proxy` en local y Cloudflare Pages en la nube |

## 4. Puertos (interfaces hacia sistemas externos) y adaptadores

| Puerto | Adaptadores |
|---|---|
| `PasarelaPagos` | `PasarelaSimulada` (por defecto) · `PasarelaMercadoPago` (opcional) |
| `ProveedorComprobantes` | `ComprobantesSimulados` (por defecto) |
| `ServicioCorreo` | `CorreoSmtp` (local, hacia `correo`) · `CorreoHttp` (nube) |
| `Reloj` | `RelojSistema` · `RelojDePrueba` (admite desfase) |

## 5. Roles y permisos

Roles (valores exactos de `personal.rol` y de `cuenta.tipo = 'cliente'`):

`cliente` · `cajero` · `personal_ingreso` · `supervisor_sede` · `operaciones` · `gerencia_comercial` · `finanzas` · `admin_ti`

Roles **con sede obligatoria** (`personal.sede_id NOT NULL`): `cajero`, `personal_ingreso`, `supervisor_sede`, `operaciones`. Los demás operan sobre todas las sedes (RN-47).

Permisos (la matriz permiso × rol está en [E10](E10-seguridad-y-control-de-acceso.md) §4):

`taquilla.vender` · `caja.operar` · `ingreso.validar` · `aforo.ver` · `lectores.ver` · `catalogo.administrar` · `sede.administrar` · `pelicula.administrar` · `funcion.cancelar` · `asiento.bloquear` · `precio.administrar` · `preventa.administrar` · `parametro.administrar` · `panel.ver` · `pronostico.ver` · `cortesia.emitir` · `aprobacion.resolver` · `reembolso.manual` · `conciliacion.gestionar` · `reporte.exportar` · `auditoria.ver` · `personal.administrar` · `reclamo.gestionar` · `antifraude.ver`

## 6. Estados

Los cinco primeros son los de la sección 7 de los requerimientos y **no se pueden cambiar**.

| Entidad | Columna | Valores |
|---|---|---|
| Asiento en una función | `asiento_funcion.estado` | `libre` · `apartado` · `vendido` · `bloqueado` |
| Entrada | `entrada.estado` | `vigente` · `en_reventa` · `usada` · `anulada` · `vencida` |
| Compra | `compra.estado` | `iniciada` · `cobrada` · `completada` · `fallida` · `expirada` · `reembolsando` · `reembolsada` |
| Función | `funcion.estado` | `programada` · `en_venta` · `en_preventa` · `en_curso` · `finalizada` · `cancelada` |
| Oferta de reventa | `oferta_reventa.estado` | `publicada` · `vendida` · `retirada` · `expirada` |
| Apartado | `apartado.estado` | `activo` · `convertido` · `vencido` · `cancelado` · `fallido` |
| Intento de pago | `intento_pago.estado` | `en_proceso` · `aprobado` · `rechazado` |
| Reembolso | `reembolso.estado` | `pendiente` · `en_proceso` · `completado` · `pendiente_en_taquilla` · `requiere_revision` |
| Preventa | `preventa.estado` | `programada` · `abierta` · `agotada` · `cerrada` |
| Comprobante | `comprobante.estado` | `pendiente` · `emitido` · `rechazado` |
| Versión de precios | `version_precios.estado` | `borrador` · `pendiente_aprobacion` · `aprobada` · `rechazada` |
| Solicitud de aprobación | `solicitud_aprobacion.estado` | `pendiente` · `aprobada` · `rechazada` · `cancelada` |
| Cortesía | `cortesia.estado` | `pendiente_aprobacion` · `emitida` · `rechazada` |
| Turno de caja | `turno_caja.estado` | `abierto` · `cerrado` |
| Opción por cancelación | `opcion_cancelacion.estado` | `pendiente` · `reembolso_elegido` · `cambio_elegido` · `reembolso_automatico` |
| Reclamo | `reclamo.estado` | `registrado` · `en_atencion` · `respondido` |
| Cuenta | `cuenta.estado` | `activa` · `bloqueada` · `eliminada` |

Otros valores enumerados:

| Concepto | Valores |
|---|---|
| Tipo de entrada (`tipo_entrada.codigo`) | Semilla: `adulto` (`AD`) · `nino` (`NI`) · `adulto_mayor` (`AM`) · `discapacidad` (`DI`). Gerencia puede crear otros (RF-GER-15). `adulto` y `discapacidad` son códigos que el sistema usa por nombre (RN-31, S-14): no se borran ni se renombran. La abreviatura `CO` está reservada para cortesías |
| Tipo de asiento (`asiento.tipo`) | `regular` · `prime` · `silla_ruedas` · `acompanante` |
| Clase de precio (`asiento.clase_precio`) | `regular` · `prime` |
| Tipo de sala (`sala.tipo`) | `regular` · `3d` · `prime` |
| Formato | `2D` · `3D` |
| Idioma | `doblada` · `subtitulada` |
| Clasificación | `APT` · `M14` · `M18` |
| Zona de precio (`sede.zona_precio`) | `lima` · `provincia` |
| Canal de venta (`compra.canal`) | `web` · `taquilla` |
| Canal del apartado (`apartado.canal`) | `web` · `taquilla` · `interno` (apartado técnico de cortesías y cambios de función) |
| Origen de la compra (`compra.origen`) | `venta` · `reventa` · `regularizacion` (diferencia de tarifa cobrada en taquilla, RN-17) |
| Medio de pago | `yape` · `tarjeta` · `efectivo` |
| Tipo de comprobante | `boleta` · `factura` · `nota_credito` |
| Tipo de validación | `ingreso` · `salida` · `reingreso` |
| Modo de validación | `en_linea` · `sin_conexion` |
| Conflicto de validación | `ninguno` · `duplicada` · `entrada_no_vigente` |
| Motivo de reembolso | `falla_post_cobro` · `cancelacion_cliente` · `cancelacion_funcion` · `manual_reclamo` · `pago_a_vendedor_reventa` · `pago_sin_compra` (cargo aprobado que el sistema no conoce; E09 §5.7) |
| Tipo de solicitud de aprobación | `cambio_precio` · `cortesia_masiva` |
| Ámbito de fila | `general` · `preventa-<uuid de la preventa>` |

## 7. Tablas (definición en [E06](E06-modelo-de-datos.md))

| Módulo | Tablas |
|---|---|
| `plataforma` | `outbox_evento`, `ejecucion_trabajo` |
| `parametros` | `parametro` |
| `auditoria` | `auditoria`, `auditoria_ancla` |
| `cuentas` | `cuenta`, `personal`, `credencial_passkey`, `codigo_acceso`, `sesion`, `consentimiento`, `documento_legal` |
| `catalogo` | `sede`, `sala`, `asiento`, `pelicula`, `funcion` |
| `precios` | `tipo_entrada`, `version_precios`, `precio_base`, `regla_precio` |
| `inventario` | `asiento_funcion`, `apartado`, `apartado_asiento` |
| `fila` | `preventa` (el resto vive en Redis) |
| `compras` | `compra`, `compra_item`, `opcion_cancelacion` |
| `pagos` | `intento_pago`, `webhook_pasarela`, `reembolso`, `reembolso_entrada`, `diferencia_conciliacion` |
| `entradas` | `entrada`, `llave_firma` |
| `ingreso` | `dispositivo`, `validacion`, `aforo_funcion` |
| `reventa` | `oferta_reventa` |
| `comprobantes` | `serie_comprobante`, `comprobante` |
| `caja` | `turno_caja`, `movimiento_caja` |
| `cortesias` | `cortesia`, `cortesia_asiento` |
| `aprobaciones` | `solicitud_aprobacion` |
| `reclamos` | `reclamo` |
| `notificaciones` | `notificacion`, `correo_saliente` |
| `antifraude` | `alerta_antifraude`, `bloqueo` |
| `pronostico` | `historial_funcion`, `historial_dulceria`, `producto_dulceria`, `corrida_pronostico`, `pronostico_funcion`, `pronostico_dulceria` |

## 8. Eventos de dominio (contrato en [E08](E08-contratos-eventos.md))

`apartado.creado` · `apartado.liberado` · `compra.cobrada` · `compra.completada` · `compra.fallida` · `compra.expirada` · `compra.reembolsando` · `compra.reembolsada` · `reembolso.solicitado` · `reembolso.completado` · `entrada.emitida` · `entrada.anulada` · `funcion.cancelada` · `oferta.publicada` · `oferta.vendida` · `oferta.retirada` · `oferta.expirada` · `comprobante.emitido` · `aforo.umbral_alcanzado` · `aprobacion.solicitada` · `aprobacion.resuelta` · `conciliacion.diferencia_detectada` · `caja.diferencia_registrada` · `preventa.agotada` · `reclamo.registrado` · `cuenta.eliminada` · `antifraude.alerta_creada`

Canales de eventos en vivo (SSE): `funcion:<funcion_id>` · `compra:<compra_id>` · `cuenta:<cuenta_id>` · `aforo:<sede_id>`

Tipos de evento en vivo: `asientos.cambiados` · `funcion.agotada` · `funcion.cancelada` · `compra.actualizada` · `notificacion.nueva` · `aforo.actualizado` · `aforo.alerta` · `resincronizar` · `fin`

## 9. Trabajos del `worker`

| Nombre | Cada | Qué hace |
|---|---|---|
| `despachar_outbox` | 1 s (si quedan pendientes, sigue sin esperar) | Entrega los eventos de `outbox_evento` a sus suscriptores (E03 §7.2) |
| `admitir_fila` | 1 s | Abre las preventas que llegaron a su hora (PostgreSQL y Redis) y admite turnos de cada fila abierta según su ritmo y su cupo (E09 §6) |
| `emitir_comprobantes` | 2 s | Envía al proveedor los comprobantes `pendiente` (E09 §17.1) |
| `enviar_correos` | 2 s | Envía los `correo_saliente` `pendiente` por `ServicioCorreo` |
| `expirar_apartados` | 5 s | Libera apartados vencidos (respetando S-11) y expira sus compras |
| `procesar_reembolsos` | 30 s | Envía a la pasarela los reembolsos `pendiente` y reintenta los fallidos |
| `conciliar_pagos` | 60 s | Resuelve intentos `en_proceso` y compras `cobrada` atascadas; detecta pagos sin compra |
| `actualizar_estados_funcion` | 60 s | Avanza `programada → en_venta → en_curso → finalizada` y `en_preventa → en_curso`; cierra las preventas cuyas funciones ya empezaron. La apertura de preventas (`programada → en_preventa`) la hace `admitir_fila` |
| `expirar_ofertas_reventa` | 60 s | `publicada → expirada` al inicio de la función; libera reservas vencidas |
| `vencer_entradas` | 5 min | `vigente → vencida` cuando la función terminó |
| `resolver_opciones_cancelacion` | 10 min | Reembolso automático a las 48 h (RN-29) |
| `limpiar_sesiones` | 1 h | Borra sesiones y códigos vencidos |
| `conciliacion_diaria` | 03:00 | Compara la lista de cargos de la pasarela con el sistema |
| `ancla_auditoria` | 00:05 | Guarda y publica el hash de cierre diario de la auditoría |
| `vigilar_reclamos` | 08:00 | Avisa de reclamos próximos a vencer |
| `pronostico_semanal` | lunes 03:00 | Entrena, evalúa y guarda el pronóstico de la semana de cine siguiente |

Los trabajos con hora fija (`conciliacion_diaria`, `ancla_auditoria`, `vigilar_reclamos`, `pronostico_semanal`) guardan su última ejecución en `ejecucion_trabajo`. En cada ciclo, el `worker` ejecuta el que tenga una hora programada posterior a su última ejecución: si el proceso estaba detenido o dormido (nube gratuita), el trabajo corre al despertar en vez de perderse.

## 10. Parámetros de negocio (`parametro.clave`)

Editables por `gerencia_comercial` (RF-GER-16). Valor por defecto = dato del caso.

| Clave | Valor | Unidad | Regla |
|---|---|---|---|
| `apartado_duracion_seg` | 480 | s | RN-12 |
| `pago_gracia_seg` | 120 | s | S-11 |
| `pago_max_intentos` | 3 | intentos | S-10 |
| `max_asientos_por_compra` | 10 | asientos | RN-10 |
| `preventa_max_asientos_por_cuenta` | 6 | asientos | RN-10 |
| `publicidad_min` | 15 | min | RN-01 |
| `limpieza_min` | 20 | min | RN-02 |
| `taquilla_venta_hasta_min` | 20 | min después del inicio | RN-06 |
| `cambio_precio_umbral_aprobacion_pct` | 30 | % | RN-21 |
| `cortesia_cupo_pct` | 5 | % de la sala | RN-20 |
| `cortesia_umbral_masiva` | 20 | cortesías | RN-20 |
| `boleta_monto_dni_centimos` | 70000 | céntimos | RN-25 |
| `yape_max_cargo_centimos` | 200000 | céntimos | RN-22 |
| `reembolso_plazo_min` | 120 | min antes del inicio | RN-27 |
| `cancelacion_plazo_eleccion_h` | 48 | h | RN-29 |
| `reventa_comision_pct` | 10 | % | RN-32 |
| `reventa_max_ofertas_por_funcion` | 4 | ofertas | RN-34 |
| `ingreso_abre_min_antes` | 30 | min | RN-36 |
| `ingreso_cierra_min_despues` | 30 | min | RN-36 |
| `aforo_alerta_pct` | 90 | % | RN-38 |
| `pase_duracion_seg` | 600 | s | RN-41 |
| `fila_max_activos` | 2000 | personas | RNF-REN-06 |
| `fila_ritmo_general_por_min` | 500 | admisiones/min | RNF-ESP-02 |
| `fila_sondeo_seg` | 6 | s (± 1 s aleatorio) | RNF-ESP-03, 04 |
| `acceso_max_intentos` | 5 | intentos | RF-ADM-04 |
| `acceso_bloqueo_min` | 15 | min | RF-ADM-04 |
| `pago_rechazos_para_bloqueo` | 3 | rechazos en 30 min | RF-ADM-04 |
| `pago_bloqueo_min` | 30 | min | RF-ADM-04 |
| `antifraude_max_compras_hora` | 5 | compras por cuenta por hora | RF-ADM-04 |
| `limite_cuenta_por_seg` | 5 | peticiones/s por cuenta (el límite de 10/s por origen es fijo en `proxy`) | RNF-SEG-09 |
| `reclamo_plazo_dias_habiles` | 15 | días hábiles | AV-09 |
| `cuenta_inactividad_dias` | 1095 | días | RN-45 (D) |

El **tope de descuento** de RN-14 y RF-GER-04 no es un parámetro: es la columna `version_precios.tope_descuento_pct` (valor del caso: 50), porque se versiona, se simula y se publica junto con las reglas que limita.

## 11. Códigos de error de la API

Formato en [E07](E07-contratos-api.md) §2. Lista cerrada:

| Código | HTTP | Cuándo |
|---|---|---|
| `VALIDACION` | 422 | Datos de entrada inválidos |
| `NO_AUTENTICADO` | 401 | Falta sesión o venció |
| `MFA_REQUERIDO` | 403 | Personal sin segundo factor verificado en la sesión |
| `SIN_PERMISO` | 403 | El rol o la sede no permiten la acción |
| `NO_ENCONTRADO` | 404 | El recurso no existe o no es visible para el usuario |
| `ESTADO_INVALIDO` | 409 | La transición no está permitida desde el estado actual |
| `LIMITE_DE_PETICIONES` | 429 | Se superó un límite de peticiones (trae `Retry-After`) |
| `CUENTA_BLOQUEADA` | 423 | Bloqueo temporal por intentos fallidos |
| `CODIGO_INVALIDO` | 401 | Código de acceso o TOTP incorrecto o vencido |
| `PASE_REQUERIDO` | 403 | No tiene pase vigente de la fila para ese ámbito |
| `FILA_AGOTADA` | 409 | La fila cerró por entradas agotadas |
| `VENTA_CERRADA` | 409 | La función no admite venta por ese canal en este momento |
| `ASIENTO_NO_DISPONIBLE` | 409 | Al menos un asiento pedido no está `libre` |
| `ASIENTO_AISLADO` | 422 | La selección deja un asiento aislado (RN-11) |
| `LIMITE_ASIENTOS` | 422 | Supera el máximo por compra o por cuenta |
| `ASIENTO_RESTRINGIDO` | 422 | Silla de ruedas o acompañante sin cumplir S-14 |
| `APARTADO_ACTIVO_EXISTENTE` | 409 | Ya tiene un apartado activo en esa función (RN-12) |
| `APARTADO_VENCIDO` | 410 | El apartado ya no está activo |
| `PRECIO_INVALIDO` | 422 | Un precio no cumple RF-GER-03 |
| `DOCUMENTO_REQUERIDO` | 422 | Falta DNI o RUC exigido por RN-25 |
| `PAGO_RECHAZADO` | 402 | La pasarela rechazó el cobro (trae `reintentable`) |
| `PAGOS_BLOQUEADOS` | 423 | Bloqueo temporal de pagos de la cuenta |
| `MONTO_EXCEDE_LIMITE` | 422 | Supera el máximo por cargo del medio de pago |
| `PASARELA_NO_DISPONIBLE` | 503 | La pasarela no responde o el cortacircuitos está abierto |
| `IDEMPOTENCIA_EN_CURSO` | 409 | Ya hay una petición con esa clave en proceso |
| `IDEMPOTENCIA_CONFLICTO` | 422 | La misma clave se reutilizó con otro contenido |
| `FIRMA_INVALIDA` | 401 | Aviso de pasarela con firma incorrecta |
| `FUERA_DE_PLAZO` | 409 | Venció el plazo para cancelar, revender o elegir |
| `NO_REVENDIBLE` | 409 | La entrada no cumple RN-31 |
| `OFERTA_NO_DISPONIBLE` | 409 | La oferta no está `publicada` o está reservada por otro comprador |
| `FUNCION_SE_CRUZA` | 409 | Choca con otra función de la sala (RN-02) |
| `SALA_SIN_3D` | 422 | Función 3D en sala sin equipo (RN-03) |
| `REQUIERE_APROBACION` | 202 | La acción quedó pendiente de un segundo aprobador (no es un error) |
| `AUTOAPROBACION_PROHIBIDA` | 403 | El aprobador es el mismo solicitante |
| `CUPO_CORTESIA_EXCEDIDO` | 409 | Supera el cupo de cortesías de la función |
| `TURNO_CAJA_REQUERIDO` | 409 | El cajero no tiene un turno de caja abierto |
| `CUENTA_CON_ENTRADAS_VIGENTES` | 409 | No se puede borrar la cuenta (S-37) |
| `ERROR_INTERNO` | 500 | Falla no prevista (sin detalles internos) |

Motivos de rechazo en la puerta (`validacion.motivo_rechazo`): `QR_ILEGIBLE` · `FIRMA_INVALIDA` · `OTRA_SEDE` · `OTRA_FUNCION` · `FUERA_DE_HORARIO` · `ENTRADA_ANULADA` · `ENTRADA_EN_REVENTA` · `ENTRADA_YA_USADA` · `ENTRADA_VENCIDA` · `ENTRADA_DESCONOCIDA` · `ASIENTO_YA_INGRESADO` · `ENTRADA_NO_INGRESADA` · `SIN_SALIDA_REGISTRADA`

## 12. Variables de entorno

| Variable | Ejemplo | Uso |
|---|---|---|
| `KC_ENTORNO` | `local` · `prueba` · `demo` | Activa o desactiva `soporte_pruebas` y los puntos de falla |
| `KC_PROCESO` | `api` · `worker` · `todo` | Qué arranca el contenedor (`todo` solo en la nube gratuita) |
| `KC_BD_URL` | `postgresql+asyncpg://…` | Base de datos |
| `KC_REDIS_URL` | `redis://redis:6379/0` | Redis |
| `KC_URL_PUBLICA` | `https://localhost:8443` | Origen público (cookies, enlaces, WebAuthn) |
| `KC_PASARELA` | `simulada` · `mercadopago` | Adaptador de `PasarelaPagos` |
| `KC_PASARELA_URL`, `KC_PASARELA_CLAVE_SECRETA`, `KC_PASARELA_CLAVE_PUBLICA`, `KC_PASARELA_SECRETO_WEBHOOK` | — | Credenciales de la pasarela |
| `KC_COMPROBANTES_URL`, `KC_COMPROBANTES_TOKEN` | — | Proveedor de comprobantes |
| `KC_CORREO` | `smtp` · `http` | Adaptador de `ServicioCorreo` |
| `KC_CORREO_SMTP_URL`, `KC_CORREO_HTTP_TOKEN`, `KC_CORREO_REMITENTE` | — | Correo |
| `KC_CLAVE_DATOS` | 32 bytes en base64 | Llave maestra para cifrar datos sensibles y llaves privadas |
| `KC_CLAVE_INDICE` | 32 bytes en base64 | Llave del índice ciego (HMAC) de DNI y correo |
| `KC_CLAVE_SESION` | 32 bytes en base64 | Firma de tokens de registro y CSRF |
| `KC_OTEL_ENDPOINT` | `http://observabilidad:4318` | Destino OTLP |
| `KC_FALLAS` | `despues_de_cobrar:abortar` | Puntos de falla activos (solo `local`/`prueba`) |
| `KC_CLAVE_PRUEBA` | texto aleatorio | Cabecera `X-KC-Clave-Prueba` que exige la API de apoyo a pruebas (solo `local`/`prueba`) |

## 13. Claves de Redis

| Clave | Tipo | Contenido |
|---|---|---|
| `kc:fila:<ambito>:estado` | HASH | `estado`, `admitidos_hasta`, `ritmo_por_min`, `max_activos`, `fichas`, `ultimo_tick_ms`, `abre_en_ms` |
| `kc:fila:<ambito>:seq` | STRING (contador) | Último ordinal entregado |
| `kc:fila:<ambito>:previa` | SET | Cuentas que llegaron antes de la apertura |
| `kc:fila:<ambito>:espera` | ZSET | cuenta → ordinal (quienes esperan) |
| `kc:fila:<ambito>:turnos` | HASH | cuenta → ordinal (todos los turnos entregados) |
| `kc:fila:<ambito>:activos` | ZSET | cuenta → vencimiento del pase en ms |
| `kc:sesion:<hash>` | STRING, TTL 60 s | Caché de la sesión |
| `kc:limite:<alcance>:<sujeto>` | HASH, TTL | Cubeta de fichas del límite de peticiones |
| `kc:cache:<nombre>:<clave>` | STRING, TTL | Caché de lecturas (cartelera, ficha) |
| `kc:vivo:<canal>` | canal Pub/Sub | Eventos en vivo entre procesos |
| `kc:prueba:reloj_desfase_seg` | STRING | Desfase del reloj de prueba |
| `kc:prueba:fallas` | HASH | Puntos de falla activos en caliente |
| `kc:cortacircuitos:<nombre>` | HASH | Estado del cortacircuitos de la pasarela |

## 14. Formatos de identificadores visibles

| Dato | Formato | Ejemplo |
|---|---|---|
| Código de compra (`compra.codigo`) | `KC-` + 8 caracteres base32 Crockford | `KC-7H2K9QXM` |
| Etiqueta de asiento | fila + `-` + número | `F-12` |
| Código de sede | 3 letras | `LOL`, `SMG`, `SUR`, `AQP`, `TRU`, `CUS` |
| Serie de comprobante | `B001` boleta · `F001` factura · `BC01` nota de crédito de boleta · `FC01` nota de crédito de factura | `B001-00000123` |
| Número de reclamo | `LR-<año>-<6 dígitos>` | `LR-2026-000017` |
| Reloj lógico híbrido (`validacion.hlc`) | `<ms, 13 dígitos>-<contador, 6 dígitos con ceros>-<dispositivo_id>`. Con ancho fijo, el orden de texto es el orden del reloj | `1795300364000-000003-0193…` |
| Token del QR | `KC1.<kid>.<carga>.<firma>` (E09 §9) | — |

## 15. Acciones de auditoría (`auditoria.accion`)

Tienen la misma forma `<entidad>.<hecho>` que los eventos de dominio, pero son **otra lista**: una acción de auditoría no se publica en la bandeja de salida (salvo que figure también en §8, como `cuenta.eliminada`). Algoritmo en E09 §12.

`precio.version_publicada` · `precio.version_aprobada` · `precio.version_rechazada` · `precio.tipo_entrada_creado` · `precio.tipo_entrada_modificado` · `parametro.modificado` · `preventa.creada` · `preventa.modificada` · `preventa.ritmo_cambiado` · `preventa.cerrada` · `cortesia.solicitada` · `cortesia.emitida` · `cortesia.rechazada` · `reembolso.creado` · `reembolso.pagado_en_taquilla` · `sede.creada` · `sede.modificada` · `funcion.creada` · `funcion.cancelada` · `asiento.bloqueado` · `asiento.desbloqueado` · `personal.creado` · `personal.modificado` · `personal.mfa_restablecido` · `caja.turno_abierto` · `caja.turno_cerrado` · `conciliacion.diferencia_resuelta` · `reclamo.respondido` · `cuenta.eliminada`
