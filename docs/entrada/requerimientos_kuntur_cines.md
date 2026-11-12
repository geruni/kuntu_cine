# Requerimientos: plataforma de venta de entradas de Kuntur Cines

> Documento de entrada para una IA que hará el **diseño** del sistema.
> Contiene el contexto, las restricciones, los requerimientos y la forma de trabajar con el equipo.
> No contiene decisiones de arquitectura ni de tecnología: esas las debe proponer quien diseñe.

---

## 1. Contexto y objetivo

### 1.1 El proyecto

- Proyecto semestral del curso de ingeniería de software de la **Universidad Nacional de Ingeniería (Lima, Perú)**.
- Entregables: PC1 (requerimientos, hecho), PC2 (diseño y modelamiento), PC3 (interfaces y codificación, parte I), PC4 (base de datos, servidor y prototipo funcional), entrega final (pruebas, calidad y cierre). La entrega final es en la **semana 15** del semestre.
- Cada entregable debe aplicar **SWEBOK 4.0, SEBoK, ISO/IEC/IEEE 12207 e ISO/IEC/IEEE 15288**, y redactarse en **formato APA 7**.

### 1.2 Objetivo principal: aprender

El objetivo del estudiante **no es solo entregar**, sino **consolidar lo aprendido en la carrera**. Por eso varios requerimientos existen para practicar un concepto concreto, y se marcan con el curso o concepto que practican:

| Curso / área | Conceptos que se quieren practicar |
|---|---|
| Seguridad informática | Modelado de amenazas, control de acceso, multifactor, criptografía aplicada, DevSecOps |
| Base de datos | Transacciones y concurrencia, índices, respaldo y recuperación, modelo dimensional |
| Sistemas distribuidos / SO | Coordinación, tolerancia a fallas, consistencia eventual, idempotencia |
| Redes | HTTP y caché, CDN, TLS, funcionamiento sin conexión |
| Algoritmos / Investigación de operaciones | Heurísticas, optimización, programación lineal, inventarios |
| Inteligencia artificial / ciencia de datos | Pronóstico, evaluación de modelos, recomendación, detección de anomalías |
| Interacción humano-computador | Pruebas con usuarios, accesibilidad, heurísticas |
| Calidad y pruebas | Pirámide de pruebas, mutación, ISO/IEC 25010 |
| DevOps / nube | Integración y despliegue continuos, SLO, infraestructura como código |
| Legal y gestión (Perú) | Ley N.º 29733, SUNAT, Indecopi, evaluación económica |

### 1.3 La empresa (ficticia)

**Kuntur Cines S.A.C.** es una cadena peruana **inventada para el curso**: 6 sedes y 42 salas (Lima: Los Olivos, San Miguel y Surco; además Arequipa, Trujillo y Cusco). Vende por taquilla y por una web antigua sin aplicación. Todas las cifras son datos del caso, no de una empresa real.

| ID | Problema | Dato del caso |
|---|---|---|
| P-01 | La web colapsa en las preventas de estrenos masivos | 40 minutos caída en la última gran preventa |
| P-02 | Doble venta entre taquilla y web; asientos retenidos sin vencimiento | 3 a 5 reclamos por fin de semana |
| P-03 | Cobros sin entrada cuando la compra se interrumpe | 120 reclamos al mes |
| P-04 | Precio fijo toda la semana | 22 % de ocupación de lunes a miércoles; sábados agotados |
| P-05 | Dulcería comprada por intuición | 8 % de merma; quiebres de stock en estrenos |
| P-06 | Capturas de QR reenviadas; validación que depende de internet | Una sede valida a mano cuando cae la red |
| P-07 | Comprobantes emitidos aparte | El cliente web pide su boleta por correo |
| P-08 | Contraseñas débiles o robadas | Reclamos por compras no reconocidas |

**Objetivo del sistema:** una plataforma web instalable en el celular que soporte las preventas, venda cada asiento una sola vez, cobre una sola vez, valide el ingreso aun sin internet y ajuste precios y compras de dulcería según la demanda.

### 1.4 Actores

| Actor | Qué le importa |
|---|---|
| Cliente | Comprar fácil, pagar con Yape, no perder su asiento, recuperar su dinero si algo falla |
| Taquilla (cajero) | Vender con la misma disponibilidad que la web, también en efectivo |
| Control de ingreso | Validar rápido, con o sin internet |
| Supervisor de sede | Conocer el aforo real de cada sala y actuar ante una emergencia |
| Gerencia comercial y marketing | Vender más en preventas, llenar salas entre semana, controlar precios |
| Operaciones de sede | Salas, horarios y dulcería sin quiebres ni mermas |
| Finanzas | Comprobantes en regla, pagos conciliados, reembolsos controlados |
| TI / administrador | Un sistema que aguante picos, sea seguro, se despliegue solo y avise cuando falla |
| Cumplimiento | Datos personales según la Ley N.º 29733; reclamos según Indecopi |
| Pasarela de pagos, proveedor de comprobantes | Sistemas externos |

---

## 2. Restricciones

| Tipo | Restricción |
|---|---|
| Equipo | 5 estudiantes, a tiempo parcial |
| Costo | Todo debe funcionar con **planes gratuitos** (nube, observabilidad, pasarela de prueba) |
| Pagos | **Sin dinero real.** Yape y tarjeta mediante una pasarela peruana en modo de prueba (Mercado Pago Perú o Culqi) o un **simulador** si no se obtienen credenciales. Culqi exige RUC para afiliarse y el equipo probablemente no tiene. Yape con Culqi: solo soles y máximo S/ 2000 por cargo. La pasarela debe poder cambiarse sin rehacer el sistema |
| Comprobantes | Formato SUNAT (boleta, factura, nota de crédito) mediante un proveedor en modo de prueba, o simulado |
| Datos | No hay datos reales: el historial de ventas para el pronóstico será **sintético** (al menos un año) |
| Moneda e idioma | Soles (PEN), español, hora de Lima |
| Tecnología | **No está fijada.** El equipo mostró preferencia inicial por **Python**; el pronóstico y la IA serán en Python. Quien diseñe debe proponer y justificar el resto |
| Carga | Solo se diseña y se prueba para el **nivel de laboratorio** definido en la sección 5.0. No hay un nivel de producción real |
| Evidencia previa | El estudiante probó un **demo mínimo** (no el sistema) en su PC: unas **4 000 peticiones/s con 1 núcleo**. Solo indica que un diseño de un solo servidor es **viable** en esa máquina; **no predice** el rendimiento del sistema real, cuya lógica de negocio consumirá buena parte de ese margen. Debe validarse con las pruebas de la sección 10 |
| Costo de iterar | La IA que diseña tiene un costo alto por consulta: el diseño debe salir **completo en una sola pasada** (ver sección 14) |

### 2.1 Datos del caso (inventados, ajustables)

| Dato | Valor |
|---|---|
| Sedes y salas | Los Olivos 9 · San Miguel 8 · Surco 8 · Arequipa 6 · Trujillo 6 · Cusco 5 = **42 salas** |
| Tipos de sala | 34 regulares de 150 butacas · 6 con equipo 3D de 180 butacas · 2 "Prime" de 60 butacas reclinables = **6 300 butacas** en total |
| Espacios para silla de ruedas | 2 por sala regular y 3D, 1 por sala Prime, cada uno con una butaca de acompañante al lado (incluidos en el total) |
| Formatos | 2D y 3D (3D solo en salas con equipo 3D); idioma doblado o subtitulado |
| Funciones | Unas 5 por sala al día, entre las 11:00 y las 23:30 |
| Semana de cine | De **jueves a miércoles**; los estrenos salen los jueves; la cartelera de la semana siguiente se publica el martes |
| Precios base (2D / 3D / Prime) | S/ 18 / S/ 22 / S/ 35 en Lima; S/ 15 / S/ 19 / S/ 30 en provincias |
| Tipos de entrada | Adulto (precio completo) · Niño de 2 a 11 años (−30 %) · Adulto mayor de 60 años (−30 %) · Persona con discapacidad con carné CONADIS (−30 %) |
| Promedio de entradas por compra | 2,5 |
| Historial para el pronóstico | Sintético: al menos 1 año de ventas de funciones y de dulcería por sede |

---

## 3. Cómo leer los requerimientos

- **Prioridad (MoSCoW):** Must (obligatorio) · Should (debería) · Could (podría).
- **Alcance:**
  - **C** = construir en el prototipo.
  - **D** = solo diseñar y documentar (no se programa en este semestre).
  - **F** = futuro, fuera de esta versión (solo se registra).
- **Practica:** curso o concepto que el requerimiento ayuda a aprender (vacío si es solo de negocio).
- **Ant.:** ID en la línea base anterior, para trazabilidad (vacío si es nuevo).
- Los requerimientos dicen **qué** debe pasar, no **cómo**. Cuando un requerimiento sí fija una técnica (por ejemplo STRIDE o RBAC), es porque esa técnica es el objetivo de aprendizaje.
- Las **reglas de negocio** (RN, sección 6) dicen cómo funciona el cine; los requerimientos las usan.
- Los **casos borde** no están aquí: deben identificarse y resolverse en el diseño (sección 14).

---

## 4. Requerimientos funcionales

### 4.1 Cliente

| ID | El sistema debe permitir al cliente… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-CLI-01 | Buscar funciones por película, sede, fecha, horario y formato, aun con errores de escritura | Must | C | | RF-01 |
| RF-CLI-02 | Ver la ficha de cada película con sus funciones disponibles | Must | C | | RF-02 |
| RF-CLI-03 | Ver el mapa de asientos con su estado en tiempo real: libre, apartado, vendido o bloqueado | Must | C | Sistemas distribuidos | RF-03 |
| RF-CLI-04 | Recibir una sugerencia de asientos según pasillo, centro, cantidad de asientos juntos y presupuesto | Should | C | Algoritmos, heurísticas | RF-23 |
| RF-CLI-05 | Apartar los asientos elegidos durante 8 minutos mientras paga; se liberan solos al vencer o si cancela | Must | C | Concurrencia | RF-04 |
| RF-CLI-06 | En una preventa, esperar turno en una fila justa por orden de llegada, viendo su posición y la espera estimada | Must | C | Sistemas distribuidos | RF-06 |
| RF-CLI-07 | Pagar con Yape o tarjeta | Must | C | | RF-09 |
| RF-CLI-08 | Si algo falla después de cobrar, recibir la entrada o el reembolso completo de forma automática; nunca quedar cobrado sin entrada | Must | C | Sistemas distribuidos | RF-10 |
| RF-CLI-09 | Recibir cada entrada con un código QR que no se pueda falsificar ni usar dos veces | Must | C | Criptografía aplicada | RF-13 |
| RF-CLI-10 | Recibir un comprobante electrónico (boleta o factura) por cada compra y una nota de crédito si se le reembolsa | Must | C | | RF-15 |
| RF-CLI-11 | Ver "mis entradas" y el historial de compras | Must | C | | |
| RF-CLI-26 | Elegir el tipo de entrada de cada asiento (adulto, niño, adulto mayor, persona con discapacidad) y el comprobante (boleta, o factura con RUC) | Must | C | | |
| RF-CLI-12 | Ver sus entradas y su QR aun sin conexión a internet | Should | C | Redes, funcionamiento sin conexión | |
| RF-CLI-13 | Recibir la entrada y el comprobante por correo | Should | C | | |
| RF-CLI-14 | Recibir avisos: compra completada, función cancelada o reprogramada, reventa vendida | Should | C | | |
| RF-CLI-15 | Revender una entrada a un precio no mayor al que pagó, con comisión; desde la reventa la entrada deja de servir al vendedor y solo sirve al comprador | Should | C | | RF-24 |
| RF-CLI-16 | Solicitar un reembolso según la política de cancelación publicada | Should | C | Legal (consumidor) | |
| RF-CLI-17 | Registrarse e iniciar sesión **sin contraseña**, con un respaldo por correo | Should | C | Seguridad, autenticación | RF-08 |
| RF-CLI-18 | Activar un segundo factor de autenticación opcional | Could | D | Seguridad, multifactor | |
| RF-CLI-19 | Ver sus sesiones activas por dispositivo y cerrarlas | Should | C | Seguridad, sesiones | |
| RF-CLI-20 | Dar y retirar su consentimiento (separando el de marketing), descargar sus datos y borrar su cuenta | Must | C | Legal (Ley N.º 29733) | RF-21 |
| RF-CLI-21 | Aceptar los términos y condiciones y la política de privacidad | Must | C | Legal | |
| RF-CLI-22 | Presentar un reclamo en el **Libro de Reclamaciones virtual** y ver su estado | Must | C | Legal (Indecopi) | |
| RF-CLI-23 | Recibir recomendaciones de películas según lo que compraron clientes parecidos | Could | D | IA, sistemas de recomendación | |
| RF-CLI-24 | Anotarse en una lista de espera de una función agotada y recibir aviso si se libera un asiento | Could | F | | |
| RF-CLI-25 | Consultar dudas sobre la cartelera con un asistente que responde solo con datos del sistema | Could | F | IA (recuperación de información) | |

### 4.2 Taquilla

| ID | El sistema debe permitir al cajero… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-TAQ-01 | Vender con el mismo mapa, la misma disponibilidad y las mismas reglas de precio que la web | Must | C | Concurrencia | RF-12 |
| RF-TAQ-02 | Cobrar en efectivo, además de Yape y tarjeta | Must | C | | |
| RF-TAQ-03 | Imprimir la entrada o mostrar su QR | Should | C | | |
| RF-TAQ-04 | Abrir su turno con un fondo de caja y cerrarlo con arqueo: ventas por medio de pago y diferencias | Should | C | | |
| RF-TAQ-06 | Vender sin que el cliente tenga cuenta (venta anónima) | Must | C | | |
| RF-TAQ-05 | Seguir vendiendo si se cae el internet de la sede, sin generar doble venta | Could | F | Sistemas distribuidos | |

### 4.3 Control de ingreso

| ID | El sistema debe permitir al personal de puerta… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-ING-01 | Validar una entrada con o sin internet y rechazar las usadas, anuladas, revendidas o de otra función | Must | C | Criptografía, sin conexión | RF-14 |
| RF-ING-02 | Sincronizar las validaciones hechas sin conexión cuando vuelva la red | Must | C | Consistencia eventual | RF-14 |
| RF-ING-03 | Detectar y registrar cuando dos lectores sin conexión aceptaron la misma entrada | Should | D | Relojes y sincronización | |
| RF-ING-04 | Registrar una salida temporal y el reingreso de una persona, para que el aforo sea correcto | Should | C | | |
| RF-ING-05 | Ver en el lector cuándo una entrada exige verificar un documento (tarifa reducida, película +18) | Must | C | | |

### 4.4 Supervisor de sede

| ID | El sistema debe permitir al supervisor… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-SUP-01 | Ver en tiempo real cuántas personas hay dentro de cada sala y recibir una alerta al acercarse a su capacidad | Must | C | Eventos en tiempo real | RF-25 |
| RF-SUP-02 | Ver cuántos lectores tienen validaciones pendientes de sincronizar, para saber si el conteo está completo | Should | C | | |

### 4.5 Gerencia comercial y marketing (precios y preventas)

| ID | El sistema debe permitir a la gerencia… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-GER-01 | Definir el **precio base** por sede, formato (2D, 3D…) y tipo de asiento | Must | C | | |
| RF-GER-02 | Definir reglas de ajuste del precio por día, hora, ocupación actual y ocupación esperada, con piso y techo | Must | C | | RF-16 |
| RF-GER-03 | Que el sistema rechace todo precio final que no sea **mayor que S/ 0**, que salga del piso o del techo, o que no tenga exactamente 2 decimales | Must | C | Validación de datos | |
| RF-GER-04 | Que, aunque se combinen varias reglas, el descuento total no supere un tope configurable (por ejemplo 50 %) | Must | C | Reglas de negocio | |
| RF-GER-05 | Simular el efecto de las reglas sobre las funciones de la semana antes de publicarlas | Should | C | | |
| RF-GER-06 | Programar la vigencia de las reglas (desde, hasta) y volver a una versión anterior | Should | C | Versionado | |
| RF-GER-07 | Que el precio se calcule al consultar la función y quede fijo desde que el cliente aparta los asientos | Must | C | | RF-17 |
| RF-GER-08 | Que un cambio de precio grande (por ejemplo, más de 30 %) necesite la aprobación de un segundo gerente | Should | C | Seguridad, separación de funciones | |
| RF-GER-09 | Emitir **entradas de cortesía (S/ 0)** como un flujo aparte de la venta: solo un rol autorizado, con motivo obligatorio, cupo por función, registro en auditoría y doble aprobación si son masivas | Should | C | Seguridad, control interno | |
| RF-GER-10 | Configurar una preventa: inicio, ritmo de admisión de la fila y límite de asientos por compra y por cuenta | Must | C | | RF-05, RF-07 |
| RF-GER-11 | Crear promociones y cupones con vigencia y límite de usos | Could | D | | |
| RF-GER-12 | Ver un panel de ocupación, ventas y pronóstico | Could | C | | RF-19 |
| RF-GER-13 | Recibir una propuesta de programación de funciones (qué película, en qué sala y horario) que maximice el ingreso esperado | Could | D | Investigación de operaciones, programación lineal | |
| RF-GER-14 | Recibir una propuesta de precio óptimo según la elasticidad de la demanda, dentro del piso y el techo | Could | F | Optimización, economía | |
| RF-GER-15 | Definir los tipos de entrada y su descuento | Must | C | | |
| RF-GER-16 | Configurar los parámetros de negocio de la sección 6 (tiempos de retención, plazos de reembolso y reventa, comisión, límites) sin desplegar código | Should | C | Diseño configurable | |

### 4.6 Operaciones de sede

| ID | El sistema debe permitir a operaciones… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-OPE-01 | Administrar películas, sedes, salas, asientos y funciones | Must | C | | RF-20 |
| RF-OPE-02 | Cancelar o reprogramar una función, avisando y reembolsando a todos sus compradores | Must | C | Procesos masivos | |
| RF-OPE-03 | Bloquear asientos (dañados, reservados para personas con discapacidad) | Should | C | | |
| RF-OPE-04 | Recibir cada semana el pronóstico de ocupación por función y de dulcería por sede | Should | C | IA, series de tiempo | RF-18 |
| RF-OPE-05 | Recibir una sugerencia de reposición de dulcería (cuándo y cuánto comprar) según el pronóstico | Could | D | Investigación de operaciones, inventarios | |

### 4.7 Finanzas

| ID | El sistema debe permitir a finanzas… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-FIN-01 | Conciliar los pagos de la pasarela con las ventas registradas y ver las diferencias | Should | C | | |
| RF-FIN-02 | Hacer un reembolso manual por reclamo, con motivo y registro en auditoría | Should | C | | |
| RF-FIN-03 | Exportar reportes de ventas, reembolsos y cortesías | Should | C | | |
| RF-FIN-04 | Consultar la auditoría de cambios de precio, cortesías y reembolsos | Should | C | | RF-22 |

### 4.8 Administración y seguridad

| ID | El sistema debe… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-ADM-01 | Permitir gestionar los usuarios del personal y sus **roles**, con permisos limitados a su sede (mínimo privilegio) | Must | C | Seguridad, RBAC | |
| RF-ADM-02 | Exigir un **segundo factor** de autenticación a todo el personal | Must | C | Seguridad, multifactor | |
| RF-ADM-03 | Guardar una auditoría **a prueba de manipulación**: si alguien altera o borra un registro, se detecta | Should | C | Seguridad, funciones hash | |
| RF-ADM-04 | Bloquear temporalmente cuentas y pagos tras varios intentos fallidos, y alertar compras anómalas por reglas | Should | C | Seguridad, antifraude | |
| RF-ADM-05 | Detectar compras anómalas (bots, reventa masiva) con un modelo de aprendizaje | Could | D | IA, detección de anomalías | |
| RF-ADM-06 | Cambiar las llaves de firma del QR sin invalidar las entradas vigentes | Could | D | Criptografía, gestión de llaves | |
| RF-ADM-07 | Registrar los incidentes de seguridad y su respuesta | Should | D | Seguridad, respuesta a incidentes | |

### 4.9 Procesos automáticos

| ID | El sistema debe, sin intervención humana… | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RF-SIS-01 | No cobrar dos veces el mismo intento de pago, aunque el cliente reintente o recargue | Must | C | Idempotencia | RF-11 |
| RF-SIS-02 | Aceptar los avisos de la pasarela solo si se verifica que vienen de ella | Must | C | Seguridad, autenticación de mensajes | |
| RF-SIS-03 | Si la pasarela falla, reintentar de forma controlada, dejar de llamarla si falla mucho y mostrar un mensaje claro | Should | C | Tolerancia a fallas | |
| RF-SIS-04 | Garantizar que la fila de la preventa la administre un solo proceso aunque haya varios servidores | Should | D | Coordinación distribuida | |
| RF-SIS-05 | Cargar cada noche los datos de ventas en un almacén para análisis (modelo estrella) | Could | D | Base de datos, inteligencia de negocios | |
| RF-SIS-06 | Eliminar o anonimizar datos personales según una política de retención | Should | D | Legal, privacidad | |

---

## 5. Requerimientos no funcionales (ISO/IEC 25010)

### 5.0 Supuestos de carga (nivel de laboratorio)

Todas las metas de carga son de **un solo nivel, el de laboratorio**, alcanzable en la PC del equipo o en un plan gratuito. Se derivan de estos supuestos:

| Supuesto | Valor |
|---|---|
| Duración promedio de una compra | 4 min |
| Actividad de un usuario mientras compra | 1 petición cada 5 s (0,2 peticiones/s), sin contar la conexión de eventos en vivo |
| Entradas por compra | 2,5 |
| Relación (Ley de Little) | usuarios comprando a la vez = compras por minuto × 4 min → 500 × 4 = **2 000** |
| Peticiones por segundo | 2 000 × 0,2 = 400 de base; hasta 800 con margen por ráfagas |
| Coherencia con el inventario | 500 compras/min × 2,5 = 1 250 entradas/min; 15 min de carga ≈ 18 750 entradas, menos que los asientos de la semana de estreno de una película |

### 5.1 Rendimiento

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-REN-01 | **Carga sostenida:** 2 000 usuarios comprando a la vez y 500 compras por minuto (400 a 800 peticiones/s) durante 15 min, con tasa de errores < 1 % | Must | C | Planificación de capacidad, pruebas de carga | RNF-01 |
| RNF-REN-02 | **Tiempos de respuesta bajo la carga de REN-01** (sin contar la pasarela): cartelera y funciones p95 < 200 ms, p99 < 500 ms · mapa de asientos p95 < 300 ms, p99 < 800 ms · apartar asiento p95 < 300 ms, p99 < 1 s · confirmar compra p95 < 1 s, p99 < 2 s | Must | C | Rendimiento, percentiles | RNF-04 |
| RNF-REN-03 | Un cambio de estado de un asiento llega a los demás clientes en ≤ 2 s | Must | C | | RNF-05 |
| RNF-REN-04 | Validación de una entrada en la puerta en ≤ 1 s, con o sin red | Must | C | | RNF-06 |
| RNF-REN-05 | Las 5 consultas más críticas responden en < 50 ms, con su plan de ejecución documentado | Should | C | Base de datos, índices | |
| RNF-REN-06 | **Llegada masiva:** 20 000 personas llegan en 1 min (≈ 333/s en promedio) sin que ninguna vea un error; el excedente va a la fila y nunca hay más de 2 000 comprando a la vez | Must | C | Control de admisión | RNF-01 |
| RNF-REN-07 | Mantener al menos **2 000 conexiones simultáneas** de eventos en vivo (mapa, fila, avance de la compra) | Must | C | Redes, sistemas operativos | |
| RNF-REN-08 | **Prueba de estrés:** aumentar la carga hasta el punto de quiebre y documentar el margen real y el primer componente que se satura | Should | C | Capacidad | |

### 5.1.1 Sala de espera

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-ESP-01 | La fila se activa en cada preventa configurada y, fuera de ellas, cuando la carga supera la de REN-01 | Must | C | | RF-06 |
| RNF-ESP-02 | El ritmo de admisión (500/min en laboratorio) se cambia sin detener el sistema y se cumple con ±10 % | Must | C | | RF-07 |
| RNF-ESP-03 | La posición y el tiempo estimado se actualizan cada ≤ 30 s | Should | C | | |
| RNF-ESP-04 | Al agotarse las entradas, todos los que esperan reciben el aviso en ≤ 10 s | Must | C | | |
| RNF-ESP-05 | Nadie puede ver el mapa ni comprar en una preventa sin haber sido admitido por la fila | Must | C | Seguridad | |

### 5.2 Fiabilidad

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-FIA-01 | 0 asientos vendidos dos veces con cualquier carga, incluida una prueba de **1 000 usuarios pidiendo la misma butaca: gana exactamente 1**; documentar cómo se controla la concurrencia | Must | C | Base de datos, transacciones | RNF-02 |
| RNF-FIA-02 | 0 cobros sin entrada ni reembolso al inyectar fallas en cada paso de la compra | Must | C | Sistemas distribuidos | RNF-03 |
| RNF-FIA-03 | Disponibilidad ≥ 99,5 % mensual y **≥ 99,9 % durante la ventana de una preventa**; ante un pico el sistema hace esperar a las personas en lugar de caerse | Must | C | | RNF-07 |
| RNF-FIA-06 | **Conciliación:** todo pago aprobado por la pasarela sin entrada asociada se detecta en ≤ 5 min y termina en entrada emitida o reembolso | Must | C | Consistencia | |
| RNF-FIA-07 | Si cae un componente de procesamiento durante la carga de REN-01, se siguen cumpliendo REN-01 y FIA-01 sin perder ventas confirmadas | Should | C | Tolerancia a fallas | |
| RNF-FIA-08 | Escalado horizontal: cada unidad de procesamiento añadida aporta al menos el 70 % de la capacidad de una unidad | Could | D | Sistemas distribuidos, escalabilidad | |
| RNF-FIA-04 | Respaldo de la base con pérdida máxima de 15 min y recuperación en menos de 1 h, probado al menos una vez | Should | C | Base de datos, recuperación | |
| RNF-FIA-05 | Pruebas de caos: apagar componentes durante una prueba de carga y verificar que se siguen cumpliendo FIA-01 y FIA-02 | Should | C | Ingeniería del caos | |

### 5.3 Seguridad

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-SEG-01 | **Modelado de amenazas STRIDE** de la compra, la entrada QR y el panel de administración, entregado como documento | Must | C | Seguridad, modelado de amenazas | |
| RNF-SEG-02 | Cumplir **OWASP ASVS nivel 2** (o al menos el Top 10 en los módulos que no se alcancen) | Should | C | Seguridad, verificación | RNF-08 |
| RNF-SEG-03 | Comunicación solo por HTTPS con TLS 1.2 o superior y cabeceras de seguridad (HSTS, CSP) | Must | C | Redes, TLS | RNF-08 |
| RNF-SEG-04 | El sistema nunca almacena datos de tarjeta | Must | C | | RNF-08 |
| RNF-SEG-05 | Los datos personales sensibles (DNI, teléfono) se guardan cifrados | Should | C | Criptografía, cifrado simétrico | |
| RNF-SEG-06 | Los secretos (llaves, contraseñas de servicios) nunca están en el repositorio | Must | C | | |
| RNF-SEG-07 | Análisis de seguridad automático en el pipeline: del código (SAST), de las dependencias (SCA) y de la app desplegada (DAST) | Should | C | DevSecOps | |
| RNF-SEG-08 | Los registros (logs) no contienen datos personales ni tokens | Must | C | Privacidad | |
| RNF-SEG-09 | Máximo **10 peticiones/s por origen** y límite por cuenta; freno a bots y a compras masivas para reventa en las preventas | Should | C | Seguridad, abuso | NEC-15 |

### 5.4 Usabilidad y accesibilidad

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-USA-01 | Aplicación instalable en el celular; compra en 5 pasos o menos en un celular de gama media | Must | C | | RNF-12 |
| RNF-USA-02 | Prueba de usabilidad con al menos 5 usuarios: puntaje SUS ≥ 70 | Should | C | IHC, evaluación con usuarios | |
| RNF-USA-03 | Accesibilidad WCAG 2.1 nivel AA en el flujo de compra | Should | C | IHC, diseño inclusivo | |
| RNF-USA-04 | Evaluación heurística (Nielsen) de las pantallas antes de programarlas | Should | C | IHC, inspección | |
| RNF-USA-05 | Interfaz en español, montos en soles, hora de Lima | Must | C | | |

### 5.5 Compatibilidad

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-COM-01 | Funciona en las dos últimas versiones de Chrome, Safari y Firefox, en Android e iOS | Must | C | | |
| RNF-COM-02 | La pasarela de pagos y el proveedor de comprobantes se pueden cambiar (o simular) sin modificar la lógica de negocio | Must | C | Diseño, desacoplamiento | |

### 5.6 Mantenibilidad y calidad

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-MAN-01 | Cobertura de pruebas ≥ 70 % en compra y precios | Must | C | | RNF-13 |
| RNF-MAN-02 | Pirámide de pruebas: unitarias, de integración contra una base de datos real y de extremo a extremo | Should | C | Calidad, estrategia de pruebas | |
| RNF-MAN-03 | Pruebas de mutación en el cálculo de precios | Could | C | Calidad, mutación | |
| RNF-MAN-04 | Cada RNF de este documento queda asociado a una característica de ISO/IEC 25010 con su métrica | Should | C | Calidad formal | |

### 5.7 Operación y despliegue

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-OPE-01 | Trazas, métricas y registros en el 100 % de las compras; alerta si los errores superan el 2 % en 5 minutos | Should | C | Observabilidad | RNF-10 |
| RNF-OPE-02 | Cada cambio en la rama principal pasa las pruebas y se despliega solo; entorno reproducible | Should | C | DevOps | RNF-11 |
| RNF-OPE-03 | Objetivos de nivel de servicio (SLO) con presupuesto de errores para la compra y la validación | Should | C | SRE | |
| RNF-OPE-04 | Infraestructura descrita como código | Could | D | DevOps | |
| RNF-OPE-05 | Despliegue sin caída del servicio | Could | D | DevOps | |
| RNF-OPE-06 | Cartelera e imágenes servidas con caché y CDN | Should | C | Redes, caché | |

### 5.8 Legal y cumplimiento (Perú)

| ID | Requerimiento | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-LEG-01 | Ley N.º 29733: solo datos necesarios, consentimiento registrado y borrado efectivo de la cuenta | Must | C | Legal | RNF-09 |
| RNF-LEG-02 | Comprobantes según SUNAT y conservados el plazo que exige la norma (plazo a verificar). Las cortesías se registran con el tratamiento de transferencia gratuita (a verificar) | Must | C | Legal | |
| RNF-LEG-03 | Libro de Reclamaciones virtual según Indecopi | Must | C | Legal | |
| RNF-LEG-04 | Política de cancelación y reembolso acorde al Código de Protección y Defensa del Consumidor | Must | C | Legal | |
| RNF-LEG-05 | Notificar incidentes de seguridad de datos personales a la autoridad según el reglamento vigente de la Ley N.º 29733 (plazo y obligación a verificar) | Should | D | Legal, respuesta a incidentes | |

### 5.9 Calidad de datos e IA

| ID | Requerimiento y métrica | Prio. | Alc. | Practica | Ant. |
|---|---|---|---|---|---|
| RNF-DAT-01 | El pronóstico tiene un error (MAPE) menor que un promedio simple de las semanas previas, medido con validación temporal | Should | C | IA, evaluación de modelos | |

---

## 6. Reglas de negocio

Cómo funciona el cine. Los valores numéricos son **datos del caso** (configurables según RF-GER-16). Lo marcado "a verificar" depende de una norma peruana que el diseño debe confirmar.

### 6.1 Cartelera y funciones

- **RN-01** Una función tiene película, sala, fecha y hora de inicio, formato e idioma. Su fin = inicio + duración de la película + **15 min de publicidad**.
- **RN-02** Entre dos funciones de la misma sala debe haber al menos **20 min de limpieza** después del fin; el sistema rechaza funciones que se crucen.
- **RN-03** Una función 3D solo puede programarse en una sala con equipo 3D.
- **RN-04** La semana de cine va de jueves a miércoles. La cartelera de la semana siguiente se publica el martes; desde entonces se puede comprar.
- **RN-05** Una **preventa** permite vender una película antes de su semana de estreno. Solo existe si la gerencia la configura (RF-GER-10).
- **RN-06** La venta web y la reventa cierran **al inicio** de la función; la taquilla puede vender hasta **20 min después** del inicio.
- **RN-07** Clasificación de películas: Apta para todos, Mayores de 14, Mayores de 18 (categorías a verificar). En películas +18 el personal de puerta verifica el documento de identidad.

### 6.2 Asientos

- **RN-08** Tipos de butaca: regular, Prime (reclinable), espacio para silla de ruedas y butaca de acompañante. Los espacios para silla de ruedas se reservan para personas con discapacidad (norma de accesibilidad a verificar, Ley N.º 29973).
- **RN-09** Estado de un asiento en una función: **libre, apartado, vendido o bloqueado** (ver 7.1). Un asiento bloqueado no se vende ni se sugiere.
- **RN-10** Máximo **10 asientos por compra**. En preventa, máximo **6 asientos por cuenta** por película (configurable).
- **RN-11** El cliente no puede dejar **un solo asiento libre aislado** entre su selección y otro asiento ocupado o el borde de la fila, salvo que no exista otra combinación posible (regla usual de los cines para no perder butacas).
- **RN-12** Un cliente tiene como máximo **un apartado activo por función**. El apartado dura **8 min**, no se extiende, y al vencer los asientos vuelven a estar libres.

### 6.3 Precios

- **RN-13** Precio final de una entrada = precio base (sede, formato, tipo de butaca) × ajustes de las reglas dinámicas × descuento del tipo de entrada.
- **RN-14** El descuento acumulado de las reglas dinámicas no supera el **50 %**; el precio final queda entre el piso y el techo de la sede, es **mayor que S/ 0** y se redondea al múltiplo de **S/ 0,50** más cercano.
- **RN-15** El precio mostrado **incluye todos los impuestos**. El caso asume IGV del 18 % incluido (tratamiento tributario de entradas de cine a verificar). No hay cargo por servicio en esta versión.
- **RN-16** El precio queda fijo desde que se apartan los asientos. Si el apartado vence, se recalcula al volver a elegir.
- **RN-17** Las tarifas reducidas (niño, adulto mayor, persona con discapacidad) exigen mostrar un documento al ingresar. Si no se presenta, la persona paga la diferencia en taquilla o no entra.
- **RN-18** Los menores de 2 años no pagan si no ocupan butaca, y solo en películas Apta para todos.
- **RN-19** Un cupón por compra; los cupones no aplican a cortesías ni, salvo configuración, a preventas.
- **RN-20** Las cortesías (S/ 0) solo pueden emitirlas los roles autorizados, con motivo, hasta un cupo del **5 % de la sala** por función; superar 20 cortesías en una operación exige doble aprobación. No se revenden ni se reembolsan.
- **RN-21** Un cambio de precio base o de regla mayor al **30 %** exige la aprobación de un segundo gerente.

### 6.4 Compra y pago

- **RN-22** Medios de pago: Yape y tarjeta (web y taquilla); efectivo solo en taquilla. Máximo por cargo con Yape: el de la pasarela (S/ 2000 con Culqi).
- **RN-23** Toda compra termina en uno de estos estados finales: **completada, reembolsada, fallida o expirada** (ver 7.3). Nunca queda un cobro sin entrada ni reembolso.
- **RN-24** Un intento de pago se cobra a lo sumo una vez, aunque el cliente reintente o recargue.
- **RN-25** Comprobante: **boleta por defecto**; factura si el cliente da un RUC válido (11 dígitos) y su razón social. Una boleta mayor a **S/ 700** exige el DNI del cliente (regla SUNAT a verificar).
- **RN-26** La compra web exige cuenta; la compra en taquilla puede ser anónima.

### 6.5 Cancelación y reembolso

- **RN-27** El cliente puede cancelar su compra hasta **2 horas antes** de la función: reembolso del 100 % al mismo medio de pago (si pagó en efectivo, en taquilla) y nota de crédito.
- **RN-28** Pasado ese plazo no hay reembolso por decisión del cliente, pero puede revender (6.6).
- **RN-29** Si el cine cancela o reprograma una función, cada comprador elige entre **reembolso del 100 %** o **cambio a otra función** de la misma película sin costo adicional. Si no elige en 48 h, se reembolsa automáticamente.
- **RN-30** Un reembolso anula las entradas y libera sus asientos.

### 6.6 Reventa

- **RN-31** Solo se revende una entrada vigente de tarifa adulto, no validada, hasta el **inicio de la función**. Las cortesías y las tarifas reducidas no se revenden.
- **RN-32** Precio de reventa ≤ precio pagado. Comisión del **10 %**, descontada al vendedor.
- **RN-33** Mientras está publicada, la entrada original no sirve para ingresar. Si el vendedor la retira o la función empieza sin venta, vuelve a estar vigente para él.
- **RN-34** Al venderse: la entrada del vendedor queda anulada, el comprador recibe una entrada nueva y el vendedor recibe el monto neto. Máximo **4 ofertas activas por cliente** por función.
- **RN-35** Tratamiento tributario de la reventa: el caso asume nota de crédito al vendedor y boleta al comprador (a verificar).

### 6.7 Ingreso y aforo

- **RN-36** El ingreso abre **30 min antes** del inicio y cierra **30 min después**.
- **RN-37** Cada entrada sirve para un solo ingreso, en su función y en su sala. Una salida temporal registrada permite un reingreso.
- **RN-38** Aforo de una sala = ingresos − salidas registradas. Alerta al **90 %** de la capacidad. Al terminar la función y la limpieza, el aforo vuelve a 0.
- **RN-39** Si un lector sin conexión no puede saber si la entrada se usó en otra puerta, la acepta y el conflicto se registra al sincronizar.

### 6.8 Preventa y fila

- **RN-40** La fila abre a la hora configurada. Quienes llegan **antes** de la apertura se ordenan **al azar** al abrir; quienes llegan después, por orden de llegada.
- **RN-41** Un turno por cuenta. El pase de admisión dura **10 min** para elegir asientos; si vence, la persona vuelve al final de la fila.
- **RN-42** Al agotarse las entradas, la fila se cierra y se avisa a todos (RNF-ESP-04).

### 6.9 Cuentas, datos y taquilla

- **RN-43** Para crear una cuenta hay que ser **mayor de 18 años**; los menores compran a través de un adulto.
- **RN-44** Datos mínimos: correo y nombre. El DNI solo se pide para factura, boletas mayores a S/ 700 o tarifa por discapacidad.
- **RN-45** Al borrar una cuenta, los comprobantes se conservan por obligación tributaria, desvinculados de los datos personales que no sean necesarios. Una cuenta inactiva por **3 años** se anonimiza.
- **RN-46** Cada cajero abre su turno con un fondo de caja y lo cierra con arqueo; toda diferencia queda registrada con su motivo.
- **RN-47** Un supervisor solo opera sobre su sede; la gerencia, finanzas y TI operan sobre todas.

---

## 7. Estados del dominio

### 7.1 Asiento en una función
- libre → apartado (cliente lo elige) → vendido (compra completada)
- apartado → libre (vence a los 8 min, cliente cancela, compra fallida)
- vendido → libre (reembolso o cancelación)
- libre ↔ bloqueado (operaciones)

### 7.2 Entrada
- vigente → usada (validada en puerta)
- vigente → en reventa → vigente (retirada o función iniciada sin venta)
- en reventa → anulada (vendida; el comprador recibe una entrada nueva, vigente)
- vigente → anulada (reembolso, cancelación de la función)
- vigente → vencida (la función terminó sin ingreso)

### 7.3 Compra
- iniciada → cobrada → completada
- iniciada → fallida (pago rechazado) · iniciada → expirada (vence el apartado antes de pagar)
- cobrada → reembolsando → reembolsada (falla después del cobro)
- completada → reembolsada (cancelación del cliente o del cine)

### 7.4 Función
- programada → en venta (o en preventa) → en curso → finalizada
- programada, en venta o en preventa → cancelada (dispara RN-29)

### 7.5 Oferta de reventa
- publicada → vendida · publicada → retirada · publicada → expirada (inicio de la función)

---

## 8. Roles y permisos

| Acción | Cliente | Cajero | Personal de ingreso | Supervisor de sede | Operaciones | Gerencia comercial | Finanzas | Admin TI |
|---|---|---|---|---|---|---|---|---|
| Comprar, ver y revender sus entradas | ✓ | | | | | | | |
| Vender en taquilla, abrir y cerrar caja | | ✓ sede | | | | | | |
| Validar entradas, registrar salidas | | | ✓ sede | ✓ sede | | | | |
| Ver aforo en tiempo real | | | | ✓ sede | ✓ sede | ✓ | | |
| Administrar salas, funciones, bloquear asientos, cancelar funciones | | | | | ✓ sede | | | |
| Precios, reglas, preventas, cupones | | | | | | ✓ | | |
| Emitir cortesías | | | | ✓ sede (cupo) | | ✓ | | |
| Aprobar cambios grandes de precio y cortesías masivas | | | | | | ✓ (otro gerente) | | |
| Reembolsos manuales, conciliación, reportes | | | | | | | ✓ | |
| Ver auditoría | | | | | | ✓ | ✓ | ✓ |
| Gestionar usuarios y roles del personal | | | | | | | | ✓ |

"sede" = solo sobre su sede. Todo el personal usa segundo factor (RF-ADM-02). Nadie aprueba su propia solicitud.

---

## 9. Notificaciones

| Evento | A quién | Canal |
|---|---|---|
| Compra completada (entrada y comprobante) | Cliente | App y correo |
| Compra reembolsada o fallida | Cliente | App y correo |
| Turno de la fila: posición, admisión, agotado | Cliente | App (en vivo) |
| Función cancelada o reprogramada (con opciones de RN-29) | Compradores | App y correo |
| Reventa publicada, vendida o expirada | Vendedor | App y correo |
| Aforo al 90 % | Supervisor de la sede | App (en vivo) |
| Solicitud pendiente de aprobación | Gerente aprobador | App y correo |
| Diferencias de conciliación o de caja | Finanzas | App |
| Tasa de errores alta, incidente de seguridad | TI | Alerta |

---

## 10. Criterios de aceptación de carga y consistencia (nivel de laboratorio)

| Prueba | Valida | Carga |
|---|---|---|
| Carga sostenida | RNF-REN-01, REN-02, REN-07 | 2 000 usuarios a la vez, 500 compras/min, 15 min |
| Llegada masiva | RNF-REN-06, ESP-01 a ESP-05 | 20 000 llegadas en 1 min |
| Mismo asiento | RNF-FIA-01, RN-09 | 1 000 usuarios piden la misma butaca: gana exactamente 1 |
| Fallas en la compra | RNF-FIA-02, FIA-06 | Inyectar una falla en cada paso de la compra y verificar estado final |
| Caída de un componente | RNF-FIA-07 | Carga de REN-01 y se apaga una unidad de procesamiento |
| Estrés | RNF-REN-08 | Subir la carga hasta el punto de quiebre |

---

## 11. Glosario

| Término | Significado |
|---|---|
| Función | Proyección de una película en una sala, fecha y hora |
| Apartado (retención) | Reserva temporal de asientos mientras el cliente paga |
| Preventa | Venta anticipada de un estreno, con fila virtual |
| Fila virtual / sala de espera | Cola que ordena a quienes llegan a una preventa y los deja pasar a un ritmo fijo |
| Pase | Permiso temporal para comprar, entregado por la fila |
| Cortesía | Entrada gratuita autorizada |
| Tarifa reducida | Precio con descuento para niño, adulto mayor o persona con discapacidad |
| Aforo | Personas dentro de una sala en un momento dado |
| Conciliación | Comparar los pagos de la pasarela con las ventas registradas |
| Nota de crédito | Comprobante que anula total o parcialmente una boleta o factura |
| Arqueo | Conteo del dinero de caja al cerrar un turno |

---

## 12. Entregables de análisis (no son funcionalidades)

| Entregable | Requerimiento relacionado | Practica |
|---|---|---|
| Modelo de amenazas STRIDE | RNF-SEG-01 | Seguridad |
| Evaluación heurística de pantallas | RNF-USA-04 | IHC |
| Matriz RNF vs ISO/IEC 25010 | RNF-MAN-04 | Calidad |
| Informe de pruebas de carga antes y después | RNF-REN-01 | Rendimiento |
| Costo por transacción y retorno de la inversión del sistema | — | Gestión, economía |

---

## 13. Fuera de esta versión

Registrados como necesidades, sin diseño:

- Compra en grupo con pago dividido.
- Pedido de dulcería por adelantado.
- Subtítulos en el celular, incluido quechua.
- Reseñas de películas, funciones bajo demanda, resumen anual del cliente.
- Además: RF-CLI-24, RF-CLI-25, RF-TAQ-05 y RF-GER-14 (alcance F).

---

## 14. Instrucciones para la IA que hará el diseño

### 14.1 Forma de trabajo

1. **Una sola pasada.** Consultarte es costoso: entrega el diseño **completo en una respuesta**, sin preguntas intermedias. Si algo es ambiguo, elige la opción más razonable, decláralo como supuesto y sigue.
2. **El objetivo es que el estudiante aprenda.** En cada decisión importante (estilo de arquitectura, lenguaje y frameworks, base de datos, control de concurrencia, consistencia de la compra, funcionamiento sin conexión, seguridad) escribe: qué eliges, 1 o 2 alternativas, por qué las descartas, y el curso o concepto de la columna "Practica" que aplica.
3. **No compliques de más.** Si una solución simple cumple, úsala y dilo. Recuerda: 5 personas, planes gratuitos, semana 15, y la evidencia de la sección 2 (un solo servidor es viable en la PC del equipo).
4. **Respeta el alcance:** profundidad completa para **C**, diseño breve sin implementación para **D**, nada para **F**.
5. **Respeta las reglas de negocio (sección 6) y los estados (sección 7).** Si una regla parece mal planteada, no la cambies en silencio: anótalo en "Decisiones para revisar".
6. **Mantén la trazabilidad:** cada elemento del diseño cita los IDs (RF, RNF, RN) que cumple.
7. **Marca como "a verificar"** todo dato legal, de una pasarela o de un proveedor que no puedas confirmar.
8. **Aplica los estándares** del curso: SWEBOK 4.0, SEBoK, ISO/IEC/IEEE 12207 e ISO/IEC/IEEE 15288. Diagramas en UML 2.5.1, cada uno con su código **PlantUML**.

### 14.2 Qué debe contener tu respuesta, en este orden

1. **Resumen** del diseño en 10 líneas.
2. **Atributos de calidad priorizados**, cada uno con su escenario medible y la táctica elegida.
3. **Casos borde:** para cada requerimiento Must y cada regla de negocio sensible, el caso borde y cómo lo resuelve el diseño. Como mínimo: dos clientes eligen el mismo asiento a la vez; el servidor cae después de cobrar; la pasarela no responde; la misma entrada aparece en dos puertas sin internet; las reglas de precio bajan de cero; se cancela una función con reventas publicadas; el apartado vence mientras se procesa el pago; un cajero vende en taquilla el asiento que alguien está pagando en la web.
4. **Casos de uso:** diagrama y especificación (formato completo de Cockburn) de los de mayor riesgo; el resto en un catálogo.
5. **Modelo de dominio:** diagrama de clases con multiplicidades y diagramas de estado de la sección 7.
6. **Arquitectura del software:** estilo, módulos o componentes con sus responsabilidades e interfaces, dependencias y registro de decisiones.
7. **Secuencias** de los flujos críticos: compra con falla después del cobro, fila de preventa, validación sin conexión y reventa.
8. **Arquitectura física y despliegue** en el plan gratuito y en la PC del equipo.
9. **Modelo de datos** con restricciones de integridad y qué datos viven fuera de la base principal.
10. **Seguridad:** modelo de amenazas STRIDE y control de acceso según la sección 8.
11. **Plan de pruebas** que cubra la sección 10.
12. **Trazabilidad** de requerimientos a elementos del diseño.
13. **Aplicación de los estándares** (dónde se evidencia cada uno).
14. **Decisiones para revisar:** lista de las decisiones que el estudiante podría querer cambiar, con la alternativa y su impacto.
15. **Preguntas de comprobación:** 10 preguntas de casos borde, con su respuesta esperada, para que el estudiante verifique que entendió el diseño.
