# A01 · Resumen del diseño y atributos de calidad

> **Tipo:** explicación · **Lector:** estudiante
> Cumple los puntos 1 y 2 de la sección 14.2 de los requerimientos. Empieza aquí: en diez minutos sabrás qué se diseñó y por qué.

## 1. El diseño en 10 líneas

1. **Un monolito modular en Python** (FastAPI), con 24 módulos de fronteras verificadas, desplegado como dos tipos de proceso: `api` (2 réplicas) y `worker` (1).
2. **PostgreSQL es la única fuente de verdad** de asientos, compras, pagos y entradas; Redis guarda solo lo que se puede perder (la fila, cachés, límites).
3. **Un asiento se vende una sola vez** porque apartar es una transacción que bloquea la fila del asiento sin hacer cola (`FOR UPDATE SKIP LOCKED`), respaldada por un índice único que hace la doble venta imposible en la base.
4. **Un cobro nunca queda sin entrada ni reembolso** porque la intención se guarda antes de cobrar, el resultado puede llegar por tres caminos (respuesta, aviso, conciliación) que ejecutan la misma operación idempotente, y lo que no se puede emitir se reembolsa solo.
5. **Las preventas no tumban el sistema** porque una fila virtual deja pasar a un ritmo fijo y con un cupo máximo; quienes esperan consultan un estado compartido que el proxy cachea un segundo.
6. **El mapa de asientos es en vivo** con Server-Sent Events, tratados como avisos de mejor esfuerzo: la verdad siempre es la instantánea del servidor.
7. **La entrada es un QR firmado con Ed25519**: el lector de puerta la verifica sin internet con la llave pública, decide con un manifiesto local y sincroniza después, registrando los conflictos.
8. **Los precios son versiones inmutables** de precios base y reglas, con piso, techo y tope; se calculan al consultar, se congelan al apartar y un cambio grande exige un segundo gerente.
9. **Pasarela, comprobantes y correo están detrás de puertos**: hoy hay simuladores con inyección de fallas; mañana, un adaptador real sin tocar la lógica de negocio.
10. **Todo es comprobable por una IA que no ve el código**: contratos de API y de eventos, más de 200 criterios de aceptación, 18 invariantes en SQL y un entorno con reloj controlable y puntos de falla.

## 2. Las cinco ideas que sostienen todo

Si entiendes estas cinco ideas, entiendes el diseño. Cada una vuelve a aparecer en varios documentos.

| Idea | En una frase | Dónde se ve |
|---|---|---|
| **La base de datos es el árbitro** | Cuando dos peticiones compiten, no decide el código: decide una restricción o un bloqueo de PostgreSQL | Apartar, intentos de pago, cruce de funciones, aprobaciones |
| **Todo lo que cruza una red puede repetirse, perderse o llegar tarde** | Por eso toda operación externa lleva una clave de idempotencia y todo receptor tolera repeticiones | Pagos, avisos, reembolsos, bandeja de salida, sincronización del lector |
| **Primero se anota la intención, después se actúa** | Si el proceso muere en medio, queda escrito qué estaba haciendo y otro lo termina | `intento_pago` antes del cobro; `outbox_evento` en la misma transacción |
| **Es mejor hacer esperar que caerse** | El sistema limita cuántos entran en vez de degradarse para todos | Fila, cortacircuitos, límites de peticiones, colas acotadas |
| **Decidir con lo que se tiene y corregir después** | Donde no se puede tener la verdad (una puerta sin internet), se decide localmente y se registra para reconciliar | Lector sin conexión, eventos en vivo |

## 3. Atributos de calidad priorizados

Un atributo de calidad no sirve como adjetivo ("el sistema será rápido"): sirve como **escenario medible** (qué pasa, en qué condiciones, qué responde el sistema y cómo se mide) más la **táctica** de arquitectura que lo consigue (Bass et al., 2021). Están ordenados por prioridad; el orden resuelve los conflictos entre ellos.

| # | Atributo | Escenario (estímulo → respuesta medible) | Táctica elegida | Requerimientos | Se practica |
|---|---|---|---|---|---|
| 1 | **Integridad de la venta** | 1 000 clientes piden la misma butaca en el mismo instante → exactamente 1 la obtiene; los demás reciben un rechazo claro en < 1 s; 0 asientos vendidos dos veces con cualquier carga | Bloqueo pesimista de fila sin espera; transición condicional de estado; restricción única como última defensa | RNF-FIA-01, RF-TAQ-01 | Base de datos: transacciones y concurrencia |
| 2 | **Consistencia del cobro** | El servidor muere justo después de que la pasarela aprueba un cargo → en ≤ 5 min la compra termina en entrada emitida o reembolso completo; 0 cobros huérfanos | Registro de intención; idempotencia de extremo a extremo; saga con compensación; conciliación periódica; bandeja de salida | RNF-FIA-02, FIA-06, RF-SIS-01 | Sistemas distribuidos: idempotencia, consistencia eventual |
| 3 | **Disponibilidad ante picos** | 20 000 personas llegan en 1 min a una preventa → ninguna ve un error; nunca más de 2 000 compran a la vez; disponibilidad ≥ 99,9 % en la ventana | Control de admisión (fila con cubeta de fichas y cupo); caché del estado compartido; réplicas sin estado; cortacircuitos | RNF-REN-06, FIA-03, ESP-01 a 05 | Sistemas distribuidos: control de admisión |
| 4 | **Seguridad** | Un atacante presenta un QR fabricado, un aviso de pago falso o intenta operar otra sede → es rechazado y queda registrado; 0 accesos indebidos | Firma digital; HMAC con ventana de tiempo; control de acceso por rol y sede en el servidor; separación de funciones; auditoría encadenada | RNF-SEG-01 a 09, RF-ADM-01 a 04 | Seguridad informática |
| 5 | **Operación sin conexión** | Se cae internet en una sede durante el ingreso → cada entrada se valida en ≤ 1 s; al volver la red, todas las validaciones se sincronizan sin duplicarse y los conflictos quedan registrados | Verificación local con llave pública; manifiesto descargado; cola local; sincronización idempotente; detección de conflictos | RF-ING-01, 02, RNF-REN-04 | Redes: funcionamiento sin conexión; consistencia eventual |
| 6 | **Rendimiento** | Con 2 000 usuarios y 500 compras/min durante 15 min → apartar p95 < 300 ms; confirmar p95 < 1 s; un cambio de asiento llega a los demás en ≤ 2 s | Transacciones cortas; llamadas externas fuera de la transacción; índices a medida; caché de lecturas; eventos agrupados | RNF-REN-01 a 07 | Planificación de capacidad; índices |
| 7 | **Modificabilidad** | Se cambia el simulador por Mercado Pago, o la comisión de reventa de 10 % a 8 % → lo primero es un adaptador nuevo sin tocar `compras`; lo segundo, un cambio de parámetro sin desplegar | Puertos y adaptadores; fronteras de módulos verificadas; parámetros en tabla; versiones de precios | RNF-COM-02, RF-GER-16 | Diseño: desacoplamiento |
| 8 | **Capacidad de prueba** | Una IA sin acceso al código debe verificar que un apartado vence a los 8 min y que una falla tras el cobro termina bien → lo hace en segundos, de forma repetible | Reloj inyectable; puntos de falla con nombre; simulador con fallas; invariantes en SQL; dominio puro | RNF-MAN-01 a 03, RNF-FIA-05 | Calidad y pruebas |
| 9 | **Usabilidad y accesibilidad** | Una persona con un celular de gama media, o que usa solo teclado, compra 2 entradas → lo logra en ≤ 5 pasos; SUS ≥ 70; 0 barreras WCAG AA serias | Una decisión por pantalla; estado siempre visible; mapa con alternativa accesible; mensajes que dicen qué pasa con el dinero | RNF-USA-01 a 05 | Interacción humano-computador |
| 10 | **Operabilidad** | Los errores suben a 3 % un sábado → TI recibe una alerta en ≤ 5 min y encuentra la causa siguiendo una traza | Trazas, métricas y registros enlazados; SLO con presupuesto de errores; despliegue automático | RNF-OPE-01 a 03 | DevOps, SRE |
| 11 | **Cumplimiento y privacidad** | Un cliente pide borrar su cuenta → sus datos personales desaparecen y sus comprobantes se conservan; los registros nunca tuvieron sus datos | Minimización; cifrado de campos; consentimiento versionado; filtro de registros | RNF-LEG-01 a 04, RNF-SEG-05, 08 | Legal (Perú) |

## 4. Cómo se resolvieron los conflictos entre atributos

Los atributos chocan. Decidir cuál gana en cada choque **es** hacer arquitectura.

| Conflicto | Qué se eligió | Por qué |
|---|---|---|
| Integridad de la venta ↔ disponibilidad | Si PostgreSQL no responde, **no se vende** | Vender sin el árbitro es vender dos veces (P-02). Es una decisión "consistencia antes que disponibilidad" |
| Operación sin conexión ↔ uso único de la entrada | En la puerta, **se deja entrar** aunque no se pueda consultar al servidor (RN-39) | Dejar fuera a 180 personas con entrada válida es peor que dejar entrar a un duplicado ocasional, que además queda registrado. Aquí gana la disponibilidad |
| Rendimiento ↔ consistencia del mapa en vivo | Los eventos en vivo pueden perderse; se corrigen con instantáneas | Garantizar la entrega de cada evento a 2 000 conexiones costaría mucho y no hace falta: el servidor rechaza cualquier intento sobre un asiento ocupado |
| Seguridad ↔ usabilidad | Clientes sin contraseña; personal con segundo factor obligatorio | El riesgo no es simétrico: una cuenta de gerente puede cambiar precios; una de cliente, comprar entradas |
| Simplicidad ↔ escalabilidad | Monolito con un solo `worker` | La carga de laboratorio cabe en una PC. Lo que haría falta para escalar más está explicado (A07), no construido |
| Justicia de la fila ↔ costo | Sondeo de un estado compartido en lugar de 20 000 conexiones abiertas | La posición se calcula en el cliente con dos números; el servidor casi no trabaja |
| Regla de negocio ↔ experiencia | El apartado no se extiende (RN-12), pero un pago ya enviado congela la liberación hasta 120 s | Sin esa gracia, un pago lento terminaría en reembolso aunque el cliente hizo todo bien (S-11) |

## 5. Lo que este diseño **no** intenta

Dejarlo claro evita defender lo indefendible:

- No es un sistema de producción: no tiene alta disponibilidad de la base de datos, ni varias regiones, ni soporte 24 × 7.
- No procesa dinero real ni emite comprobantes con validez tributaria.
- No resuelve la reventa fuera de la plataforma (alguien puede vender su cuenta).
- No impide que dos personas entren con el mismo QR si **dos** puertas están sin internet a la vez: lo detecta después (CB-04). La variante que lo reduce (QR dinámico) está en A07 §3.
- No escala más allá de lo que da una PC; el límite real se mide en la prueba de estrés (V01 §4.6).

## 6. Por dónde seguir

| Si quieres… | Lee |
|---|---|
| Entender por qué se eligió cada tecnología | [A02](A02-decisiones-adr.md) |
| Aprender a fondo los temas difíciles | [A03](A03-temas-dificiles.md) |
| Ver las cuentas de capacidad | [A04](A04-capacidad-y-costos.md) |
| Estudiar por curso | [A08](A08-guia-de-estudio.md) |
| Comprobar que entendiste | [A09](A09-preguntas-de-comprobacion.md) |
| Saber qué podrías cambiar | [A10](A10-decisiones-para-revisar.md) |
