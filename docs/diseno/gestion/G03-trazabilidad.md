# G03 · Trazabilidad

> **Tipo:** especificación normativa · **Lectores:** los tres
> Cumple el punto 12 de la sección 14.2 de los requerimientos. De cada requerimiento a: los elementos del diseño que lo cumplen, los criterios que lo prueban y la tarea que lo construye.
> Al cerrar el proyecto (T-060), el estudiante añade una columna "Resultado" con el estado de cada criterio.

Abreviaturas: módulos de E02 §2; `E09 §4` = documento y sección; `CA-…` = criterios de V02; `T-…` = tareas de G01; `A07 §2.n` = diseño breve de un requerimiento de alcance D.

## 1. Requerimientos funcionales

### 1.1 Cliente

| ID | Prio. | Alc. | Elementos del diseño | Criterios | Tareas |
|---|---|---|---|---|---|
| RF-CLI-01 | Must | C | `cartelera`; índice de trigramas `pelicula_titulo_trgm` (E06 §3, Q7); E07 §4 | CA-RF-CLI-01-1 a 3 | T-012, T-014 |
| RF-CLI-02 | Must | C | `cartelera`; E07 §4.1 | CA-RF-CLI-02-1 | T-012, T-014 |
| RF-CLI-03 | Must | C | `inventario.mapa`; `plataforma.vivo`; `asiento_funcion.version`; E08 §3 | CA-RF-CLI-03-1, 2 | T-004, T-018, T-020 |
| RF-CLI-04 | Should | C | `inventario.sugerir`; E09 §14 | CA-RF-CLI-04-1, 2 | T-019, T-020 |
| RF-CLI-05 | Must | C | `inventario.apartar`, `expirar_apartados`; E09 §4; E06 §5 | CA-RF-CLI-05-1 a 5 | T-018 |
| RF-CLI-06 | Must | C | `fila`; scripts Lua; E09 §6; E07 §5; E15 §3 | CA-RF-CLI-06-1 a 5 | T-036 a T-038 |
| RF-CLI-07 | Must | C | `pagos`, puerto `PasarelaPagos`; E07 §6.3; E08 §5 | CA-RF-CLI-07-1, 2 | T-021, T-023, T-028 |
| RF-CLI-08 | Must | C | `compras.procesar_resultado_pago`, `emitir`; `conciliar_pagos`; `reembolso`; E09 §5; E15 §2 | CA-RF-CLI-08-1, 2 | T-023 a T-025 |
| RF-CLI-09 | Must | C | `entradas`; firma Ed25519; `entrada_viva_uq`; E09 §9, §10 | CA-RF-CLI-09-1 a 3 | T-022, T-032 |
| RF-CLI-10 | Must | C | `comprobantes`, puerto `ProveedorComprobantes`; E09 §17.1 | CA-RF-CLI-10-1 a 3 | T-026 |
| RF-CLI-11 | Must | C | `entradas`, `compras`; E07 §6, §7 | CA-RF-CLI-11-1 | T-022, T-028 |
| RF-CLI-26 | Must | C | `compras.crear_compra`; `apartado_asiento.precios_por_tipo`; E07 §6.2 | CA-RF-CLI-26-1, 2 | T-023, T-028 |
| RF-CLI-12 | Should | C | Service worker, IndexedDB, QR dibujado en el dispositivo; E12 §7 | CA-RF-CLI-12-1 | T-028 |
| RF-CLI-13 | Should | C | `notificaciones`, `ServicioCorreo`; E08 §2 | CA-RF-CLI-13-1 | T-027 |
| RF-CLI-14 | Should | C | `notificaciones`; canal `cuenta:<id>`; E08 §2 | CA-RF-CLI-14-1 | T-027, T-051 |
| RF-CLI-15 | Should | C | `reventa`; E09 §11; E05 §2.5; E15 §5 | CA-RF-CLI-15-1 a 6 | T-040, T-044 |
| RF-CLI-16 | Should | C | `compras.cancelar_compra`; E09 §7 | CA-RF-CLI-16-1, 2 | T-025, T-044 |
| RF-CLI-17 | Should | C | `cuentas`; código por correo y WebAuthn; E10 §2.1 | CA-RF-CLI-17-1 a 4 | T-009, T-015 |
| RF-CLI-18 | Could | D | A07 §2.1 | — | — |
| RF-CLI-19 | Should | C | `sesion`; E10 §2.3 | CA-RF-CLI-19-1 | T-009 |
| RF-CLI-20 | Must | C | `consentimiento`; exportación; borrado; E10 §7.2 | CA-RF-CLI-20-1 a 4 | T-009, T-048 |
| RF-CLI-21 | Must | C | `documento_legal`, `consentimiento`; E12 §11 | CA-RF-CLI-21-1 | T-009 |
| RF-CLI-22 | Must | C | `reclamos`; E07 §10; E06 §11 | CA-RF-CLI-22-1, 2 | T-047 |
| RF-CLI-23 | Could | D | A07 §2.2 | — | — |
| RF-CLI-24, 25 | Could | F | Sin diseño | — | — |

### 1.2 Taquilla, ingreso y supervisor

| ID | Prio. | Alc. | Elementos del diseño | Criterios | Tareas |
|---|---|---|---|---|---|
| RF-TAQ-01 | Must | C | La misma `inventario.apartar` y el mismo motor de precios para ambos canales; E09 §4; E05 §2.4 | CA-RF-TAQ-01-1 a 4 | T-030 |
| RF-TAQ-02 | Must | C | `compras` (efectivo), `caja`; E09 §5.3 | CA-RF-TAQ-02-1, 2 | T-030 |
| RF-TAQ-03 | Should | C | `entradas`; E07 §6, §7 | CA-RF-TAQ-03-1 | T-030, T-031 |
| RF-TAQ-04 | Should | C | `caja`; E09 §17.2 | CA-RF-TAQ-04-1 a 3 | T-030, T-031 |
| RF-TAQ-06 | Must | C | `compra.cuenta_id` nulo; E06 §7 | CA-RF-TAQ-06-1 | T-030 |
| RF-TAQ-05 | Could | F | Sin diseño | — | — |
| RF-ING-01 | Must | C | `ingreso`; lector sin conexión; manifiesto; E09 §10; E15 §4 | CA-RF-ING-01-1 a 4 | T-032, T-034 |
| RF-ING-02 | Must | C | `POST /ingreso/sincronizaciones`; `validacion.id` del lector; E09 §10.3 | CA-RF-ING-02-1 a 4 | T-033, T-034 |
| RF-ING-03 | Should | D | A07 §2.3 (el registro del conflicto sí es C por RN-39) | CA-RF-ING-02-3 (parte C) | — |
| RF-ING-04 | Should | C | `validacion.tipo`, `entrada.fuera`, `aforo_funcion`; E09 §10.1 | CA-RF-ING-04-1, 2 | T-032 |
| RF-ING-05 | Must | C | Banderas `d` del QR; `verificar` en la respuesta; E12 §8 | CA-RF-ING-05-1, 2 | T-032, T-034 |
| RF-SUP-01 | Must | C | `aforo_funcion`; canal `aforo:<sede_id>`; evento `aforo.umbral_alcanzado` | CA-RF-SUP-01-1 a 3 | T-032, T-035 |
| RF-SUP-02 | Should | C | `dispositivo`, latidos, `conteo_completo`; E09 §10.4 | CA-RF-SUP-02-1 | T-033, T-035 |

### 1.3 Gerencia, operaciones, finanzas

| ID | Prio. | Alc. | Elementos del diseño | Criterios | Tareas |
|---|---|---|---|---|---|
| RF-GER-01 | Must | C | `precio_base`; E06 §4 | CA-RF-GER-01-1 | T-017, T-045 |
| RF-GER-02 | Must | C | `regla_precio`, motor; E09 §2.2, §2.3 | CA-RF-GER-02-1 a 3 | T-016, T-017 |
| RF-GER-03 | Must | C | Validación de E09 §2.5; restricciones de `precio_base` y `compra_item` | CA-RF-GER-03-1 a 3 | T-016, T-017 |
| RF-GER-04 | Must | C | Columna `version_precios.tope_descuento_pct` (no es un parámetro: E02 §10); E09 §2.3 | CA-RF-GER-04-1, 2 | T-016 |
| RF-GER-05 | Should | C | Simulación; E07 §13.2 | CA-RF-GER-05-1 | T-017, T-045 |
| RF-GER-06 | Should | C | `version_precios` inmutable con vigencia; E06 §4 | CA-RF-GER-06-1, 2 | T-017 |
| RF-GER-07 | Must | C | Cálculo al consultar; `apartado_asiento`; E09 §2.7 | CA-RF-GER-07-1 | T-017, T-018 |
| RF-GER-08 | Should | C | `aprobaciones`; E09 §2.6; E10 §5 | CA-RF-GER-08-1 a 3 | T-017 |
| RF-GER-09 | Should | C | `cortesias`; E09 §16 | CA-RF-GER-09-1 a 4 | T-042 |
| RF-GER-10 | Must | C | `preventa`; E09 §6; E07 §5 | CA-RF-GER-10-1, 2 | T-037, T-045 |
| RF-GER-11 | Could | D | A07 §2.4 | — | — |
| RF-GER-12 | Could | C | `reportes`; E07 §14 | CA-RF-GER-12-1 | T-050 |
| RF-GER-13 | Could | D | A07 §2.5 | — | — |
| RF-GER-14 | Could | F | Sin diseño | — | — |
| RF-GER-15 | Must | C | `tipo_entrada` (crear y editar); E07 §13; E06 §4 | CA-RF-GER-15-1, 2 | T-017 |
| RF-GER-16 | Should | C | `parametros`; E02 §10 | CA-RF-GER-16-1, 2 | T-006, T-045 |
| RF-OPE-01 | Must | C | `catalogo` (sedes con `sede.administrar`, S-43); restricción `funcion_sin_cruce`; E06 §3; E07 §12 | CA-RF-OPE-01-1 a 5 | T-011, T-045 |
| RF-OPE-02 | Must | C | Evento `funcion.cancelada` y sus suscriptores; `opcion_cancelacion`; E09 §8; E15 §7 | CA-RF-OPE-02-1 a 5 | T-041 |
| RF-OPE-03 | Should | C | Estado `bloqueado`; E07 §12 | CA-RF-OPE-03-1 | T-042 |
| RF-OPE-04 | Should | C | `pronostico`; E09 §15 | CA-RF-OPE-04-1 | T-049 |
| RF-OPE-05 | Could | D | A07 §2.6 | — | — |
| RF-FIN-01 | Should | C | `conciliar_pagos`, `conciliacion_diaria`, `diferencia_conciliacion`; E09 §5.7 | CA-RF-FIN-01-1, 2 | T-024, T-046 |
| RF-FIN-02 | Should | C | `POST /admin/reembolsos-manuales`; auditoría | CA-RF-FIN-02-1 | T-046 |
| RF-FIN-03 | Should | C | `reportes`; E07 §14 | CA-RF-FIN-03-1 | T-046 |
| RF-FIN-04 | Should | C | `auditoria`; E09 §12 | CA-RF-FIN-04-1 | T-006, T-046 |

### 1.4 Administración y procesos automáticos

| ID | Prio. | Alc. | Elementos del diseño | Criterios | Tareas |
|---|---|---|---|---|---|
| RF-ADM-01 | Must | C | `personal`, `cuentas/permisos.py`, `exigir_permiso`; E10 §3, §4 | CA-RF-ADM-01-1 a 3 | T-010 |
| RF-ADM-02 | Must | C | TOTP obligatorio; E10 §2.2 | CA-RF-ADM-02-1, 2 | T-010 |
| RF-ADM-03 | Should | C | Cadena de hash, ancla, tabla de solo inserción; E09 §12 | CA-RF-ADM-03-1, 2 | T-006 |
| RF-ADM-04 | Should | C | `antifraude`; E09 §13 | CA-RF-ADM-04-1 a 3 | T-043 |
| RF-ADM-05 | Could | D | A07 §2.7 | — | — |
| RF-ADM-06 | Could | D | A07 §2.8 (el QR ya lleva `kid`) | — | — |
| RF-ADM-07 | Should | D | A07 §2.9 | — | — |
| RF-SIS-01 | Must | C | `Idempotency-Key`, `intento_pago` y sus índices únicos; E09 §5.1; E03 §7.5 | CA-RF-SIS-01-1 a 3 | T-021, T-023 |
| RF-SIS-02 | Must | C | Firma HMAC, ventana de tiempo, `webhook_pasarela`; E09 §5.5; E08 §5.3 | CA-RF-SIS-02-1, 2 | T-024 |
| RF-SIS-03 | Should | C | Tiempos límite, reintentos, cortacircuitos; E09 §5.4 | CA-RF-SIS-03-1 a 4 | T-003, T-021 |
| RF-SIS-04 | Should | D | A07 §2.10 | — | — |
| RF-SIS-05 | Could | D | A07 §2.11 | — | — |
| RF-SIS-06 | Should | D | A07 §2.12 | — | — |

## 2. Requerimientos no funcionales

| ID | Prio. | Alc. | Elementos del diseño (táctica) | Criterios | Tareas |
|---|---|---|---|---|---|
| RNF-REN-01 | Must | C | 2 réplicas sin estado; micro-caché; transacciones cortas; A04 | CA-RNF-REN-01-1 | T-039, T-053 |
| RNF-REN-02 | Must | C | Índices de E06 §13; caché de lecturas; pasarela fuera de la transacción | CA-RNF-REN-02-1 | T-053 |
| RNF-REN-03 | Must | C | Publicación tras `COMMIT`; agrupación de 500 ms; E08 §3.4 | CA-RNF-REN-03-1; CA-RF-CLI-03-1 | T-004, T-053 |
| RNF-REN-04 | Must | C | Decisión local; tiempo límite de 700 ms; E09 §10.2 | CA-RNF-REN-04-1 | T-032, T-034 |
| RNF-REN-05 | Should | C | Q1 a Q5 de E06 §13 | CA-RNF-REN-05-1 | T-053 |
| RNF-REN-06 | Must | C | Control de admisión; cupo de 2 000; estado de fila cacheable; E09 §6 | CA-RNF-REN-06-1 | T-036, T-039, T-053 |
| RNF-REN-07 | Must | C | SSE sobre `asyncio`; límites de descriptores; E03 §9; E11 §2.2 | CA-RNF-REN-07-1 | T-004, T-053 |
| RNF-REN-08 | Should | C | Prueba de estrés; V01 §4.6 | CA-RNF-REN-08-1 | T-053 |
| RNF-ESP-01 | Must | C | Ámbito `general` siempre activo (S-16) | CA-RNF-ESP-01-1 | T-036 |
| RNF-ESP-02 | Must | C | Cubeta de fichas; ritmo leído en cada ciclo; E09 §6.4 | CA-RNF-ESP-02-1, 2 | T-036, T-037 |
| RNF-ESP-03 | Should | C | Sondeo cada 6 s de un estado con caché de 1 s | CA-RNF-ESP-03-1 | T-036, T-038 |
| RNF-ESP-04 | Must | C | Detección de agotado en cada ciclo; E09 §6.5 | CA-RNF-ESP-04-1, 2 | T-037 |
| RNF-ESP-05 | Must | C | Pase verificado en el servidor; falla cerrada; E09 §6.6 | CA-RNF-ESP-05-1, 2 | T-036 |
| RNF-FIA-01 | Must | C | `FOR UPDATE SKIP LOCKED`; `UPDATE … WHERE estado`; `entrada_viva_uq`; E09 §4.1; E15 §6 | CA-RNF-FIA-01-1 a 3 | T-018, T-053 |
| RNF-FIA-02 | Must | C | Intención antes del cobro; tres caminos idempotentes; conciliación; E09 §5 | CA-RNF-FIA-02-1, 2 | T-023 a T-025 |
| RNF-FIA-03 | Must | C | Fila en lugar de caída; réplicas; SLO-4; E11 §6.4 | CA-RNF-FIA-03-1, 2 | T-036, T-053 |
| RNF-FIA-04 | Should | C | Archivado de WAL y restauración a un instante; E11 §7 | CA-RNF-FIA-04-1 | T-056 |
| RNF-FIA-05 | Should | C | Puntos de falla; guiones de caos; V01 §4.5, §5 | CA-RNF-FIA-05-1 | T-003, T-053 |
| RNF-FIA-06 | Must | C | Trabajo `conciliar_pagos`; reembolso automático de cargos sin compra (E09 §5.7.1); métrica `kc_compras_atascadas`; E09 §5.7 | CA-RNF-FIA-06-1; CA-RF-FIN-01-1 | T-024 |
| RNF-FIA-07 | Should | C | Réplicas sin estado; `synchronous_commit = on`; reconexión SSE | CA-RNF-FIA-07-1 | T-039, T-053 |
| RNF-FIA-08 | Could | D | A07 §2.13 | — | — |
| RNF-SEG-01 | Must | C | A05 (STRIDE) | CA-RNF-SEG-01-1 | T-054 |
| RNF-SEG-02 | Should | C | E10 §12 | CA-RNF-SEG-02-1 | T-054 |
| RNF-SEG-03 | Must | C | `proxy`: TLS y cabeceras; E10 §8 | CA-RNF-SEG-03-1, 2 | T-039 |
| RNF-SEG-04 | Must | C | Tokenización en la pasarela; E07 §6.3 | CA-RNF-SEG-04-1, 2 | T-021, T-028 |
| RNF-SEG-05 | Should | C | AES-256-GCM + índice ciego; E10 §6 | CA-RNF-SEG-05-1 | T-002, T-009 |
| RNF-SEG-06 | Must | C | Variables de entorno; `gitleaks`; E10 §10 | CA-RNF-SEG-06-1 | T-001, T-054 |
| RNF-SEG-07 | Should | C | `seguridad.yml`; E11 §5.2 | CA-RNF-SEG-07-1 | T-054 |
| RNF-SEG-08 | Must | C | Filtro de registros; E10 §7.3 | CA-RNF-SEG-08-1 | T-002 |
| RNF-SEG-09 | Should | C | Límites en `proxy` y `antifraude`; E09 §13 | CA-RNF-SEG-09-1, 2 | T-039, T-043 |
| RNF-USA-01 | Must | C | PWA; flujo de 5 pasos; E12 §2, §7 | CA-RNF-USA-01-1, 2 | T-014, T-028 |
| RNF-USA-02 | Should | C | Protocolo SUS; E12 §10 | CA-RNF-USA-02-1 | T-057 |
| RNF-USA-03 | Should | C | Mapa accesible; WCAG; E12 §4, §5 | CA-RNF-USA-03-1, 2 | T-020, T-057 |
| RNF-USA-04 | Should | C | Evaluación heurística; E12 §9 | CA-RNF-USA-04-1 | T-013 |
| RNF-USA-05 | Must | C | `Intl` con `es-PE` y `America/Lima`; E12 §1 | CA-RNF-USA-05-1 | T-014 |
| RNF-COM-01 | Must | C | Playwright en tres motores; E12 §7 | CA-RNF-COM-01-1 | T-028 |
| RNF-COM-02 | Must | C | Puertos y adaptadores; E03 §6 | CA-RNF-COM-02-1 | T-021, T-026 |
| RNF-MAN-01 | Must | C | Umbral de cobertura en `ci.yml`; V01 §2 | CA-RNF-MAN-01-1 | T-005, T-060 |
| RNF-MAN-02 | Should | C | Pirámide; V01 §1 | CA-RNF-MAN-02-1 | T-005, T-060 |
| RNF-MAN-03 | Could | C | `mutmut`; V01 §7 | CA-RNF-MAN-03-1 | T-058 |
| RNF-MAN-04 | Should | C | G04 §2 | CA-RNF-MAN-04-1 | T-060 |
| RNF-OPE-01 | Should | C | OpenTelemetry; alerta `ErroresAltos`; E11 §6 | CA-RNF-OPE-01-1, 2 | T-052 |
| RNF-OPE-02 | Should | C | `ci.yml`, `despliegue.yml`, Docker Compose; E11 §5 | CA-RNF-OPE-02-1, 2 | T-005, T-055 |
| RNF-OPE-03 | Should | C | SLO y presupuesto de errores; E11 §6.4 | CA-RNF-OPE-03-1 | T-052 |
| RNF-OPE-04 | Could | D | A07 §2.14 | — | — |
| RNF-OPE-05 | Could | D | A07 §2.15 | — | — |
| RNF-OPE-06 | Should | C | Micro-caché y CDN; E11 §8 | CA-RNF-OPE-06-1 | T-039, T-055 |
| RNF-LEG-01 | Must | C | Minimización, consentimientos, borrado; E10 §7; A06 §1 | CA-RNF-LEG-01-1 | T-009, T-048 |
| RNF-LEG-02 | Must | C | `comprobantes`; conservación; E09 §17.1; A06 §2 | CA-RNF-LEG-02-1, 2 | T-026, T-042 |
| RNF-LEG-03 | Must | C | `reclamos`; A06 §3 | CA-RNF-LEG-03-1 | T-047 |
| RNF-LEG-04 | Must | C | `documento_legal` (política de cancelación); E09 §7, §8; A06 §4 | CA-RNF-LEG-04-1 | T-048 |
| RNF-LEG-05 | Should | D | A07 §2.16 | — | — |
| RNF-DAT-01 | Should | C | Validación temporal y línea base; E09 §15.2 | CA-RNF-DAT-01-1 | T-049 |

## 3. Reglas de negocio

| Regla | Dónde se cumple | Mecanismo | Criterio |
|---|---|---|---|
| RN-01 | `catalogo` | `termina_en = inicia_en + duración + publicidad_min` | CA-RF-OPE-01-1 |
| RN-02 | E06 §3 | Restricción de exclusión `funcion_sin_cruce` con `ocupa_sala_hasta` | CA-RF-OPE-01-2, 4 |
| RN-03 | E06 §3 | Servicio + disparador `funcion_valida_formato` | CA-RF-OPE-01-3 |
| RN-04 | E05 §2.4 | `venta_desde` (S-19) y trabajo `actualizar_estados_funcion` | V02 §11 (RN-04) |
| RN-05 | `fila` | `preventa` y estado `en_preventa` | CA-RF-GER-10-1 |
| RN-06 | E05 §2.4 | Ventanas por canal evaluadas al apartar | CA-RF-TAQ-01-4 |
| RN-07 | E09 §9, §10 | `pelicula.clasificacion`; bandera 2 del QR | CA-RF-ING-05-1 |
| RN-08 | E06 §3; E09 §3 | `asiento.tipo`, `pareja_asiento_id`, S-14 | V02 §11 (RN-08) |
| RN-09 | E05 §2.1 | Cuatro estados con restricciones `CHECK` | CA-RF-CLI-03-1; CA-RF-OPE-03-1 |
| RN-10 | E09 §3 | Reglas 1 y 2 de selección | CA-RF-GER-10-2 |
| RN-11 | E09 §3.1 | Detección de asiento aislado con excepción | V02 §11 (RN-11) |
| RN-12 | E06 §5 | Índice único parcial; `vence_en` inmutable | CA-RF-CLI-05-2, 4; V02 §11 (RN-12) |
| RN-13, RN-14 | E09 §2.3 | Motor: producto de factores, tope, piso y techo, redondeo | CA-RF-GER-02-1 a 3; CA-RF-GER-04-1 |
| RN-15 | E09 §1 | IGV incluido; sin cargos adicionales | V02 §11 (RN-15) |
| RN-16 | E09 §2.7 | Precios congelados en `apartado_asiento` | CA-RF-GER-07-1 |
| RN-17 | E09 §9, §17.3; E07 §6 | `requiere_documento`; regularización en taquilla como compra de origen `regularizacion` | CA-RF-ING-05-1; V02 §11 (RN-17) |
| RN-18 | E07 §4.1 | `aviso_menores` (S-36) | V02 §11 (RN-18) |
| RN-19 | A07 §2.4 | Cupones: alcance D | — |
| RN-20 | E09 §16 | Cupo, motivo, umbral de masivas, no revendibles | CA-RF-GER-09-1 a 4 |
| RN-21 | E09 §2.6 | Detección de cambio grande y aprobación | CA-RF-GER-08-1 a 3 |
| RN-22 | E07 §6.3 | Medios por canal; `yape_max_cargo_centimos` | CA-RF-CLI-07-2; CA-RF-TAQ-02-2 |
| RN-23 | E05 §2.3 | Máquina de estados cerrada; INV-09 | CA-RF-CLI-08-1; V02 §11 (RN-23) |
| RN-24 | E06 §7 | Idempotencia e índices únicos | CA-RF-SIS-01-1 a 3 |
| RN-25 | E07 §6.2 | Boleta por defecto; validación de RUC y DNI | CA-RF-CLI-26-2; CA-RF-CLI-10-2 |
| RN-26 | E06 §7 | `CHECK ((canal = 'web') = (cuenta_id IS NOT NULL))` | CA-RF-TAQ-06-1 |
| RN-27, RN-28 | E09 §7 | Plazo; reembolso al mismo medio | CA-RF-CLI-16-1, 2 |
| RN-29 | E09 §8 | `opcion_cancelacion` con plazo de 48 h | CA-RF-OPE-02-1 a 3 |
| RN-30 | E09 §7 | Anulación y liberación en la misma transacción | CA-RF-CLI-16-1 |
| RN-31, RN-32 | E09 §11.1 | Condiciones de publicación; comisión | CA-RF-CLI-15-1, 4 |
| RN-33 | E05 §2.2 | Estado `en_reventa` sin QR | CA-RF-CLI-15-3, 6 |
| RN-34 | E09 §11.3 | Finalizador de reventa; máximo de ofertas | CA-RF-CLI-15-2, 4 |
| RN-35 | E09 §17.1 | Boleta al comprador y nota de crédito al vendedor (AV-05) | V02 §11 (RN-35) |
| RN-36 | E09 §10.1 | Ventana de ingreso | V02 §11 (RN-36) |
| RN-37 | E09 §10.1 | `usada` de un solo uso; `fuera` para el reingreso | CA-RF-ING-04-1 |
| RN-38 | E09 §10.4 | `aforo_funcion`; alerta | CA-RF-SUP-01-1, 2 |
| RN-39 | E09 §10.2, §10.3 | Aceptar sin conexión y registrar el conflicto | CA-RF-ING-02-3, 4 |
| RN-40 | E09 §6.3 | Sala previa con extracción al azar; contador para los demás; apertura atómica en el primer script de la fila tras `abre_en` | CA-RF-CLI-06-1, 2 |
| RN-41 | E09 §6.2 | Un turno por cuenta; pase de 10 min | CA-RF-CLI-06-3, 4 |
| RN-42 | E09 §6.5 | Estado `agotada` | CA-RNF-ESP-04-1 |
| RN-43 | E10 §2.1 | Declaración de mayoría de edad (S-28) | CA-RF-CLI-21-1 |
| RN-44 | E10 §7.1 | Datos mínimos | CA-RNF-LEG-01-1 |
| RN-45 | E10 §7.2 | Borrado que conserva comprobantes; la anonimización por inactividad es D (A07 §2.12) | CA-RF-CLI-20-3 |
| RN-46 | E09 §17.2 | Arqueo con motivo obligatorio | CA-RF-TAQ-04-2, 3 |
| RN-47 | E10 §3, §4 | Alcance por sede | CA-RF-SUP-01-3; CA-RF-ADM-01-1 |

## 4. Estados de la sección 7 de los requerimientos

| Sección | Dónde se especifica | Criterios |
|---|---|---|
| 7.1 Asiento | E05 §2.1 | CA-RF-CLI-03-1; CA-RF-CLI-05-2, 3; CA-RF-CLI-16-1; CA-RF-OPE-03-1 |
| 7.2 Entrada | E05 §2.2 | CA-RF-CLI-15-1 a 3, 6; CA-RF-ING-01-1; V02 §11 (7.2) |
| 7.3 Compra | E05 §2.3 | CA-RF-CLI-08-1, 2; V02 §11 (7.3) |
| 7.4 Función | E05 §2.4 | V02 §11 (7.4); CA-RF-OPE-02-4 |
| 7.5 Oferta de reventa | E05 §2.5 | CA-RF-CLI-15-2, 5, 6 |

## 5. Problemas del caso y cómo los ataca el diseño

| Problema | Elementos del diseño | Cómo se verifica |
|---|---|---|
| P-01 La web colapsa en preventas | Fila con cupo y ritmo; estado cacheable; réplicas sin estado | V01 §4.2 |
| P-02 Doble venta y asientos retenidos sin vencimiento | Un solo inventario para web y taquilla; apartado con vencimiento | V01 §4.3; CA-RF-CLI-05-2 |
| P-03 Cobros sin entrada | Intención antes del cobro, tres caminos idempotentes, conciliación, reembolso automático | V01 §4.4 |
| P-04 Precio fijo | Reglas dinámicas con piso, techo y tope; pronóstico | CA-RF-GER-02-1 a 3 |
| P-05 Dulcería por intuición | Pronóstico de dulcería (la reposición es D) | CA-RF-OPE-04-1 |
| P-06 QR reenviado y validación que depende de internet | QR firmado, uso único, lector sin conexión, sincronización con conflictos | CA-RF-ING-01-3, 4; CA-RF-ING-02-3 |
| P-07 Comprobantes aparte | Comprobante automático por cada compra y reembolso | CA-RF-CLI-10-1 a 3 |
| P-08 Contraseñas débiles | Acceso sin contraseña; segundo factor para el personal; sesiones visibles | CA-RF-CLI-17-1 a 4; CA-RF-ADM-02-1 |
