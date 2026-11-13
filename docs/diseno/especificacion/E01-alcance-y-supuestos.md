# E01 · Alcance y supuestos

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora, estudiante
> **Fuente de verdad:** `docs/entrada/requerimientos_kuntur_cines.md` (en adelante, "los requerimientos").

Este documento dice **qué se construye, qué no, y qué se supuso** donde los requerimientos eran ambiguos. Es lo primero que debe leer cualquier lector.

## 1. Reglas de precedencia

1. Los requerimientos (secciones 4 a 9) mandan sobre cualquier documento de diseño.
2. Entre documentos de diseño, los de `especificacion/` mandan sobre los de `aprendizaje/`. Los de `aprendizaje/` explican; nunca añaden obligaciones.
3. Si un documento de especificación contradice una regla de negocio (RN) o un estado de la sección 7 de los requerimientos, **gana el requerimiento** y la contradicción se reporta al estudiante (no se resuelve en silencio).
4. Los nombres de [E02](E02-nombres-canonicos.md) son obligatorios en código, base de datos, API, eventos y pruebas.

## 2. Qué se construye y qué no

| Marca | Significado para la IA implementadora |
|---|---|
| **C** | Se programa, se prueba y se despliega. Profundidad completa en `especificacion/`. |
| **D** | **No se programa.** Solo existe el diseño breve en [A07](../aprendizaje/A07-alcance-d-y-variantes.md). No crear tablas, endpoints ni pantallas para D, salvo los "ganchos" que se indican en la tabla 2.2. |
| **F** | **No se diseña ni se programa.** Solo está registrado en los requerimientos. |
| **Variante avanzada** | Material de estudio en [A07](../aprendizaje/A07-alcance-d-y-variantes.md) §3. **No se programa.** |

### 2.1 Alcance C (se construye)

Todos los requerimientos con alcance C de las secciones 4 y 5 de los requerimientos. Resumen por módulo (el detalle uno a uno está en [G03](../gestion/G03-trazabilidad.md)):

| Módulo (ver E02) | Requerimientos C que cubre |
|---|---|
| `cuentas` | RF-CLI-17, 19, 20, 21 · RF-ADM-01, 02 · RNF-SEG-05 · RNF-LEG-01 |
| `catalogo`, `cartelera` | RF-CLI-01, 02 · RF-OPE-01 (sedes, salas, asientos, películas, funciones), 02 (parte), 03 · RN-01 a RN-07 |
| `precios`, `parametros`, `aprobaciones` | RF-GER-01 a 08, 15, 16 · RN-13 a RN-17, RN-21 |
| `inventario` | RF-CLI-03, 04, 05 · RF-TAQ-01 · RN-08 a RN-12 · RNF-FIA-01 |
| `fila` | RF-CLI-06 · RF-GER-10 · RNF-ESP-01 a 05 · RNF-REN-06 · RN-40 a RN-42 |
| `compras`, `pagos` | RF-CLI-07, 08, 16, 26 · RF-TAQ-02, 06 · RF-OPE-02 · RF-FIN-01, 02 · RF-SIS-01, 02, 03 · RNF-FIA-02, 06 · RN-22 a RN-30 |
| `entradas` | RF-CLI-09, 11, 12 · RF-TAQ-03 |
| `ingreso` | RF-ING-01, 02, 04, 05 · RF-SUP-01, 02 · RNF-REN-04 · RN-36 a RN-39 |
| `reventa` | RF-CLI-15 · RN-31 a RN-35 |
| `comprobantes` | RF-CLI-10 · RNF-LEG-02 · RN-25 |
| `caja` | RF-TAQ-04 · RN-46 |
| `cortesias` | RF-GER-09 · RN-20 |
| `notificaciones` | RF-CLI-13, 14 · sección 9 de los requerimientos |
| `auditoria` | RF-ADM-03 · RF-FIN-04 |
| `reclamos` | RF-CLI-22 · RNF-LEG-03 |
| `antifraude` | RF-ADM-04 · RNF-SEG-09 |
| `pronostico`, `reportes` | RF-OPE-04 · RF-GER-12 · RF-FIN-03 · RNF-DAT-01 |
| Transversal | Todos los RNF con alcance C (rendimiento, fiabilidad, seguridad, usabilidad, operación, legal) |

### 2.2 Alcance D (solo diseño; **no programar**)

| ID | Tema | Gancho que **sí** queda en el código C |
|---|---|---|
| RF-CLI-18 | Segundo factor opcional del cliente | Ninguno (el TOTP del personal ya existe y se reutilizaría) |
| RF-CLI-23 | Recomendación de películas | Ninguno |
| RF-ING-03 | Detección de doble aceptación sin conexión con orden causal | La tabla `validacion` ya guarda `conflicto` y `hlc`; el servidor registra el duplicado al sincronizar (eso es C por RN-39). El **orden causal y el informe** son D |
| RF-GER-11 | Promociones y cupones | Ninguno |
| RF-GER-13 | Propuesta de programación (programación lineal) | Ninguno |
| RF-OPE-05 | Reposición de dulcería | Ninguno (usa `pronostico_dulceria`, que sí es C) |
| RF-ADM-05 | Detección de anomalías con aprendizaje | Ninguno (las reglas de RF-ADM-04 sí son C) |
| RF-ADM-06 | Rotación de llaves de firma | El QR lleva `kid` y existe la tabla `llave_firma`; el **procedimiento de rotación** es D |
| RF-ADM-07 | Registro de incidentes de seguridad | Ninguno |
| RF-SIS-04 | Un solo proceso administra la fila | El despliegue C usa **un** `worker`; la elección de líder es D |
| RF-SIS-05 | Almacén de datos (modelo estrella) | Ninguno |
| RF-SIS-06 | Retención y anonimización automática | Borrado de cuenta a pedido sí es C (RF-CLI-20); el **trabajo automático por inactividad** es D |
| RNF-FIA-08 | Escalado horizontal ≥ 70 % | El despliegue C ya corre 2 réplicas de `api`; la **medición del 70 %** es D |
| RNF-OPE-04 | Infraestructura como código | `docker-compose.yml` y `render.yaml` sí son C; OpenTofu es D |
| RNF-OPE-05 | Despliegue sin caída | Ninguno |
| RNF-LEG-05 | Notificación de incidentes a la autoridad | Ninguno |

### 2.3 Alcance F (nada)

RF-CLI-24, RF-CLI-25, RF-TAQ-05, RF-GER-14 y todo lo de la sección 13 de los requerimientos. **No se diseña, no se programa, no se dejan ganchos.**

### 2.4 Orden de prioridad si falta tiempo

1. Must con alcance C (cada uno tiene diseño en `especificacion/` y prueba en `verificacion/`).
2. Should con alcance C.
3. Could con alcance C (RF-GER-12, RNF-MAN-03).

El plan de [G01](../gestion/G01-plan-de-implementacion.md) ya respeta este orden.

## 3. Restricciones vigentes

| Restricción | Cómo la respeta el diseño |
|---|---|
| Planes gratuitos | Todo corre en la PC con Docker Compose; la demo en la nube usa Render + Neon + Cloudflare Pages + Grafana Cloud en sus planes gratuitos (E11) |
| Sin dinero real | La pasarela por defecto es el servicio `simulador`; Mercado Pago en modo de prueba es un adaptador opcional (S-32) |
| Nivel de laboratorio | Las pruebas de carga se ejecutan en la PC (E11 §2, V01 §4). La nube gratuita es solo para demostrar el despliegue |
| Semana 15 | El plan G01 tiene 9 fases (0 a 8) alineadas con los hitos: PC3 al terminar la fase 3, PC4 al terminar la 6 y la entrega final al terminar la 8 |
| Equipo | **Cambiada por el encargo:** implementa una IA, verifica otra IA, supervisa un estudiante. El diseño cierra todas las decisiones |
| Python preferido | Servidor, simulador y pronóstico en Python 3.13 (ADR-02) |
| Pasarela y proveedor de comprobantes intercambiables | Puertos `PasarelaPagos` y `ProveedorComprobantes` (E03 §6) |

## 4. Supuestos

Cada supuesto resuelve una ambigüedad de los requerimientos. Los que afectan una regla de negocio están repetidos en [A10](../aprendizaje/A10-decisiones-para-revisar.md) para que el estudiante pueda cambiarlos.

| ID | Supuesto | Motivo | Afecta |
|---|---|---|---|
| S-01 | El archivo de requerimientos estaba en la raíz del proyecto; se copió a `docs/entrada/` sin modificarlo | El encargo lo referencia en esa ruta | — |
| S-02 | PC de referencia: 12 hilos de CPU, 12 GB de RAM, Linux con Docker | Medido en la PC del estudiante | RNF-REN-* |
| S-03 | El dinero se guarda en **céntimos enteros** (`*_centimos`); en la API viaja como texto con exactamente 2 decimales (`"18.50"`) | Evita errores de coma flotante y cumple "exactamente 2 decimales" | RF-GER-03 |
| S-04 | El redondeo a S/ 0,50 es "mitad hacia arriba" (12,25 → 12,50) | RN-14 no dice qué hacer en el empate | RN-14 |
| S-05 | Piso y techo se definen por (sede, formato, clase de butaca) y aplican a la **tarifa adulto** después de las reglas dinámicas; las tarifas reducidas se calculan sobre ese valor ya acotado. **Consecuencia:** una tarifa reducida puede quedar por debajo del piso (ejemplo de E09 §2.3: piso 9,00, niño 6,50). La validación de piso y techo de RF-GER-03 se aplica a la tarifa adulto; a las reducidas se les garantiza > 0 y múltiplo de 0,50 | Un piso único por sede no sirve a la vez para S/ 18 y S/ 35; aplicar el piso después del descuento de niño anularía el descuento | RN-13, RN-14, RF-GER-03 (ver DR-20) |
| S-06 | Las reglas dinámicas se combinan **multiplicando** factores `(1 + ajuste/100)`. El tope (50 %) limita solo el descuento acumulado; los recargos los limita el techo | RN-13 dice "× ajustes"; RN-14 habla de descuento | RF-GER-04 |
| S-07 | "Cambio mayor al 30 %" (RN-21) significa: un precio base cambia más de 30 % respecto de la versión vigente, **o** el `ajuste_pct` de una regla cambia en más de 30 puntos (una regla nueva se compara contra 0) | RN-21 no define la medida | RF-GER-08 |
| S-08 | IGV 18 % incluido: `base imponible = total / 1,18`, redondeado al céntimo | RN-15; tratamiento real [A VERIFICAR] AV-03 | RNF-LEG-02 |
| S-09 | El apartado congela, por asiento, la tabla de precios **de todos los tipos de entrada**; el cliente elige el tipo después (paso 3) sin que el precio cambie | Permite apartar primero y cumplir RN-16 | RF-CLI-26, RN-16 |
| S-10 | Un pago rechazado **reintentable** (fondos insuficientes, código Yape incorrecto) deja la compra en `iniciada` para reintentar dentro del mismo apartado. La compra pasa a `fallida` con un rechazo no reintentable o al tercer rechazo (`pago_max_intentos`) | 7.3 dice "iniciada → fallida (pago rechazado)"; fallar al primer error obligaría a elegir asientos de nuevo | 7.3, RF-ADM-04 |
| S-11 | Si el cobro ya se envió a la pasarela antes de vencer el apartado, la liberación de esos asientos se congela hasta conocer el resultado, con un tope duro de `pago_gracia_seg` = 120 s. El cliente no puede extender nada | RN-12 dice que el apartado no se extiende; sin esta gracia habría reembolsos innecesarios | RN-12, caso borde CB-07 |
| S-12 | Un apartado vencido se libera en ≤ 10 s (barrido cada 5 s) | "Se liberan solos al vencer" no fija tolerancia | RF-CLI-05 |
| S-13 | Excepción de RN-11 ("salvo que no exista otra combinación"): se permite dejar un asiento aislado solo si en toda la función **no existe** un bloque libre donde quepan los mismos asientos sin dejar uno aislado (definición exacta en E09 §3) | RN-11 no define "otra combinación" | RN-11 |
| S-14 | Un espacio para silla de ruedas solo se vende con tipo de entrada `discapacidad`; la butaca de acompañante solo se vende en la misma compra que su espacio pareado | RN-08 dice que se reservan | RN-08 |
| S-15 | Quienes esperan en la fila consultan un **estado compartido cacheable** cada 6 s (sondeo), no una conexión en vivo. Los eventos en vivo (SSE) son para los ≤ 2 000 admitidos | 20 000 conexiones abiertas no caben en planes gratuitos; RNF-ESP-03 pide ≤ 30 s | RF-CLI-06, RNF-REN-07 |
| S-16 | El control de admisión está **siempre activo**: toda función pertenece a un ámbito de fila (`general` o el de su preventa). Sin congestión, la admisión es inmediata e invisible | Cumple RNF-ESP-01 con un solo camino de código | RNF-ESP-01 |
| S-17 | Unirse a la fila exige sesión iniciada | RN-41 (un turno por cuenta) y RN-26 | RF-CLI-06 |
| S-18 | Una función en `en_preventa` no pasa a `en_venta`: sigue `en_preventa` hasta `en_curso`. Cuando la preventa se cierra, sus funciones usan el ámbito `general` | 7.4 no lista esa transición | 7.4 |
| S-19 | La cartelera de la semana siguiente se publica el **martes a las 10:00** (hora de Lima): es el valor por defecto de `funcion.venta_desde` | RN-04 no fija la hora | RN-04 |
| S-20 | **Reprogramar** una función = cancelar la original y crear otra enlazada (`reprogramada_desde_id`). La nueva es la opción de cambio sugerida | 7.4 no tiene estado "reprogramada" | RF-OPE-02, RN-29 |
| S-21 | En un cambio de función (RN-29) no se cobra ni se devuelve la diferencia de precio; el cliente elige asientos en la función destino | "Sin costo adicional" | RN-29 |
| S-22 | La cancelación por el cliente (RN-27) reembolsa **todas** las entradas aún `vigente` de la compra (no se elige una parte) | RN-27 dice "cancelar su compra" | RN-27 |
| S-23 | `completada → reembolsada` es directa (como en 7.3): la compra sigue `completada` hasta que la pasarela confirma el reembolso; el avance vive en la entidad `reembolso`. Las entradas se anulan al solicitar (RN-30) | 7.3 no permite `completada → reembolsando` | 7.3 |
| S-24 | Reventa: cada compra de reventa adquiere **una** oferta. El vendedor cobra su neto como **reembolso parcial de su pago original** (si pagó en efectivo, en taquilla) | No se maneja dinero real ni cuentas bancarias; es coherente con RN-35 | RN-32, RN-34, RN-35 |
| S-25 | Una cortesía masiva pendiente de aprobación **bloquea** sus asientos (`bloqueado`, motivo `cortesia_pendiente`) hasta que se aprueba o rechaza | Evita aprobar asientos ya vendidos | RN-20 |
| S-26 | Cada cuenta de personal tiene **un** rol. Las cuentas de personal son distintas de las de cliente | Simplifica RBAC | RF-ADM-01 |
| S-27 | Los reclamos los atienden `supervisor_sede` (su sede) y `finanzas` (todas). La sección 8 no lo indica | Falta en la matriz de permisos | RF-CLI-22 |
| S-28 | La mayoría de edad (RN-43) se registra como **declaración** con fecha, sin pedir fecha de nacimiento | Minimización de datos (Ley N.º 29733) | RN-43, RN-44 |
| S-29 | El canal "App" de la sección 9 = bandeja de notificaciones dentro de la aplicación + evento en vivo si el usuario está conectado. No hay notificaciones push del sistema operativo | Web Push queda como variante avanzada | RF-CLI-14 |
| S-30 | En la puerta, con red, decide el servidor (tiempo límite 700 ms); sin red o si se excede el tiempo, decide el lector con sus datos locales | Cumple ≤ 1 s en ambos casos | RNF-REN-04 |
| S-31 | Si dos lectores aceptan la misma entrada sin conexión, el servidor da por válida la primera validación que **procesa** y marca la otra como `duplicada`. Ambas cuentan para el aforo (hubo dos personas) | RN-39; el orden causal es D (RF-ING-03) | RN-38, RN-39 |
| S-32 | La pasarela por defecto es el servicio `simulador`. El adaptador de Mercado Pago es una tarea opcional | No hay garantía de obtener credenciales | Restricción de pagos |
| S-33 | Los comprobantes se emiten contra el `simulador` de proveedor por defecto | Ídem | RNF-LEG-02 |
| S-34 | El historial sintético cubre **104 semanas** (2 años) | Con 1 año no se puede validar estacionalidad anual | RNF-DAT-01 |
| S-35 | El límite por cuenta en preventa (RN-10) cuenta entradas `vigente`, `en_reventa` y `usada` de esa cuenta en funciones de la película, más los asientos de su apartado activo | RN-10 no dice qué cuenta | RN-10 |
| S-36 | RN-18 (menores de 2 años) es solo un texto informativo en la ficha y en la entrada; no genera entrada ni cuenta en el aforo del sistema | No ocupan butaca | RN-18 |
| S-37 | No se puede borrar una cuenta con entradas `vigente` o `en_reventa` de funciones futuras, ni con reembolsos en curso | Evita perder entradas pagadas | RF-CLI-20 |
| S-38 | En taquilla, Yape y tarjeta se cobran por la misma pasarela (el cajero ingresa el token que da el simulador) | RN-22 | RF-TAQ-02 |
| S-39 | La disponibilidad (RNF-FIA-03) se mide en laboratorio como proporción de peticiones exitosas de una sonda sintética cada 10 s durante la ventana de prueba | No hay un mes de producción real | RNF-FIA-03 |
| S-40 | El pase de la fila se consume al completar la compra; para comprar otra vez hay que pedir un turno nuevo | Justicia de la fila | RN-41 |
| S-41 | La venta en taquilla no pasa por la fila (los cajeros son pocos y tienen sesión de personal) | RNF-ESP-05 habla de la web | RF-TAQ-01 |
| S-42 | Las películas son un catálogo global: cualquier usuario `operaciones` puede crearlas; salas y funciones quedan limitadas a su sede | La matriz de la sección 8 dice "sede" | RF-OPE-01 |
| S-43 | Las sedes también son catálogo global: cualquier usuario `operaciones` puede crearlas y editarlas (permiso `sede.administrar`). Una sede nueva no vende hasta tener precios base en una versión publicada | RF-OPE-01 pide administrar sedes y la sección 8 no dice quién; una sede no puede pertenecer a "su sede" antes de existir | RF-OPE-01 |

## 5. Datos por verificar

Todo lo marcado **[A VERIFICAR]** en el diseño remite a esta lista. El estudiante debe confirmarlo con la fuente oficial antes de afirmarlo en un entregable.

| ID | Dato | Valor que asume el diseño | Dónde se usa |
|---|---|---|---|
| AV-01 | Plazo de conservación de comprobantes (SUNAT) | 5 años | `comprobante`, RN-45 |
| AV-02 | Boleta mayor a S/ 700 exige DNI | Sí (parámetro `boleta_monto_dni_centimos`) | RN-25 |
| AV-03 | Tratamiento tributario de las entradas de cine (IGV, impuesto municipal a espectáculos) | IGV 18 % incluido | RN-15 |
| AV-04 | Cortesías como transferencia gratuita | Comprobante con total 0 y marca `es_gratuita` | RNF-LEG-02 |
| AV-05 | Reventa: nota de crédito al vendedor y boleta al comprador | Tal como dice RN-35 | RN-35 |
| AV-06 | Categorías de clasificación de películas | `APT`, `M14`, `M18` | RN-07 |
| AV-07 | Reserva de espacios accesibles (Ley N.º 29973 y reglamento de edificaciones) | Los del caso (2 por sala; 1 en Prime) | RN-08 |
| AV-08 | Notificación de incidentes de datos personales | 48 h desde que se conoce, a la autoridad, cuando afecta gran volumen (D.S. 016-2024-JUS, art. 34, vigente desde el 30-03-2025). Confirmado por búsqueda en fuentes secundarias; citar el texto oficial | RNF-LEG-05 (D) |
| AV-09 | Plazo de respuesta del Libro de Reclamaciones | 15 días hábiles improrrogables (D.S. 101-2022-PCM). Confirmado por búsqueda; citar el texto oficial | RF-CLI-22 |
| AV-10 | Contenido mínimo de la hoja de reclamación y política de reembolso frente al Código de Protección y Defensa del Consumidor | Campos de E06 §11 | RNF-LEG-03, 04 |
| AV-11 | Mercado Pago Perú: credenciales de prueba, Yape por token (celular + código), firma de avisos | Según su documentación para desarrolladores | Adaptador opcional |
| AV-12 | Culqi: exige RUC; Yape solo soles y máximo S/ 2 000 | Dato de los requerimientos | RN-22 |
| AV-13 | Proveedor de comprobantes con modo demo (por ejemplo, Nubefact) | No se integra; solo simulador | RNF-LEG-02 |
| AV-14 | Render plan gratuito: 512 MB, 0,1 CPU, se duerme a los 15 min, 750 h/mes, sin procesos de fondo gratuitos, almacén clave-valor gratuito de 25 MB | Consultado en noviembre de 2026 | E11 §3 |
| AV-15 | Neon plan gratuito: 1 GB por proyecto, 100 horas-CU/mes, suspensión a los 5 min, restauración de las últimas 6 h | Consultado en noviembre de 2026 | E11 §3 |
| AV-16 | Cloudflare Pages y Pages Functions gratuitos (100 000 invocaciones/día); que una Pages Function pueda reenviar un flujo SSE largo; que la API de caché funcione en un dominio `*.pages.dev` | Sin confirmar. E11 §3 define qué hacer si alguno falla | E11 §3 |
| AV-17 | Grafana Cloud gratuito (métricas, registros y trazas por OTLP) | Sin confirmar | E11 §6 |
| AV-18 | Proveedor de correo con plan gratuito y API HTTP (por ejemplo, Resend); Render gratuito puede bloquear SMTP saliente | Sin confirmar | `ServicioCorreo` |
| AV-19 | GitHub Actions gratuito sin límite de minutos en repositorios públicos; en privados, un cupo mensual de minutos | Sin confirmar. E11 §5.1 reduce el flujo en las solicitudes de integración por si el repositorio es privado | E11 §5 |
| AV-20 | Descuentos de niño, adulto mayor y CONADIS | Son datos del caso, no obligación legal confirmada | RN-17 |
| AV-21 | Flujo transfronterizo de datos personales (los servicios de nube gratuitos alojan datos fuera del Perú) | Se informa en la política de privacidad | RNF-LEG-01 |
| AV-22 | Documentos de identidad aceptados (DNI, carné de extranjería, pasaporte) y formato del RUC | DNI 8 dígitos; RUC 11 dígitos con dígito verificador | RN-25 |
