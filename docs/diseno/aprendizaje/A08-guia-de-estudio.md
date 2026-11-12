# A08 · Guía de estudio por curso

> **Tipo:** explicación · **Lector:** estudiante
> El proyecto existe para consolidar lo aprendido en la carrera (tabla 1.2 de los requerimientos). Esta guía dice, para cada curso: **qué conceptos se practican, dónde verlos en el diseño, qué hacer con las manos y cómo saber si lo entendiste.**

## Cómo usar la guía

1. Elige un curso. Lee primero la sección indicada de `aprendizaje/` (el porqué) y después la de `especificacion/` (el qué).
2. Haz **al menos un ejercicio** de cada curso con el sistema levantado. Entender leyendo es distinto de entender rompiendo.
3. Responde las preguntas **sin mirar**. Si no puedes, vuelve al documento.
4. Cuando la IA implementadora entregue una tarea, pídele que te explique el código de ese módulo y contrástalo con lo que aprendiste aquí: si no coincide, uno de los dos está mal.

## 1. Base de datos

| Concepto | Dónde verlo |
|---|---|
| Transacciones, bloqueo de filas, `SKIP LOCKED`, interbloqueos | A03 §1; E09 §4; E15 §6 |
| Restricciones como guardianes: `CHECK`, índice único parcial, restricción de exclusión | E06 §3, §5, §7, §8; A02 ADR-03 |
| Niveles de aislamiento y anomalías | A03 §1 |
| Índices y planes de ejecución | E06 §13 |
| Respaldo, archivado del registro de escritura anticipada y recuperación a un instante | E11 §7 |
| Modelo dimensional (hechos y dimensiones) | A07 §2.11 |

**Ejercicios**

1. Abre dos consolas `psql`. En ambas: `BEGIN; SELECT … FROM asiento_funcion WHERE … FOR UPDATE;` sobre la misma fila. Observa cómo la segunda espera. Repite con `SKIP LOCKED` y luego con `NOWAIT`. Explica las tres conductas.
2. Provoca un interbloqueo a propósito (dos transacciones que bloquean dos filas en orden inverso) y lee el mensaje de PostgreSQL. Luego evítalo ordenando.
3. Ejecuta `EXPLAIN (ANALYZE, BUFFERS)` de la consulta Q4 de E06 §13. Borra el índice parcial `apartado_vence_idx`, repite y compara. ¿Por qué un índice **parcial** y no uno normal?
4. Intenta insertar a mano una segunda entrada `vigente` para un asiento ya vendido y dos funciones que se crucen en una sala. Lee los errores: son las restricciones `entrada_viva_uq` y `funcion_sin_cruce`.
5. Haz el simulacro de recuperación de E11 §7 y mide el tiempo.

**Preguntas**

- ¿Por qué `UPDATE … WHERE estado = 'libre'` es seguro y "leer el estado y luego actualizar" no?
- ¿Qué garantiza `entrada_viva_uq` que el código de `apartar` no garantice por sí solo?
- ¿Qué perderías si pusieras `synchronous_commit = off` para ganar velocidad?

**Lectura:** Kleppmann (2017), cap. 7; documentación de PostgreSQL, capítulos 13 y 26.

## 2. Sistemas distribuidos y sistemas operativos

| Concepto | Dónde verlo |
|---|---|
| Idempotencia y claves de idempotencia | A03 §2; E03 §7.5; E09 §5 |
| Sagas y compensación | A03 §2; A02 ADR-09 |
| Bandeja de salida; entrega al menos una vez | A02 ADR-05; E03 §7.2 |
| Consistencia eventual y conciliación | E09 §5.7, §10.3 |
| Control de admisión, cubeta de fichas, contrapresión | A03 §3; E09 §6 |
| Tolerancia a fallas: tiempos límite, reintentos, cortacircuitos | E09 §5.4 |
| Teorema CAP en un caso real | A03 §5; A01 §4 |
| Relojes lógicos | A03 §5; A07 §2.3 |
| Elección de líder y fichas de cercado | A07 §2.10 |
| Concurrencia y paralelismo; E/S asíncrona; descriptores de archivo | A02 ADR-02; E03 §9 |

**Ejercicios**

1. Activa `despues_de_cobrar: matar`, paga y sigue en la base cómo el intento pasa de `en_proceso` a `aprobado` sin intervención. Dibuja la línea de tiempo.
2. Envía diez veces el mismo `POST …/pagos` con la misma `Idempotency-Key` y cuenta los cargos en el simulador. Repite con claves distintas.
3. Pon el simulador en `caida` y observa el cortacircuitos: cuántas fallas hasta abrirse, qué responde abierto, cuándo prueba otra vez.
4. Mata el `worker` un minuto durante una prueba de carga. ¿Qué deja de pasar? ¿Qué **no** se rompe? ¿Por qué?
5. Quita el cupo de la fila, sube la carga y observa el colapso (A03 §3).

**Preguntas**

- Explica por qué "exactamente una vez" no existe y qué se usa en su lugar.
- ¿Por qué el sistema anota el intento de pago **antes** de llamar a la pasarela?
- En la puerta se eligió disponibilidad; en los asientos, consistencia. Justifica cada elección.
- ¿Qué problema resuelve una ficha de cercado que un candado con vencimiento no resuelve?

**Lectura:** Kleppmann (2017), caps. 8, 9 y 11; Nygard (2018), caps. 4 y 5; Helland (2007).

## 3. Redes

| Concepto | Dónde verlo |
|---|---|
| Caché HTTP: `Cache-Control`, caché compartida, micro-caché | A02 ADR-08; E11 §8 |
| Red de distribución de contenido | E11 §3 |
| TLS y cabeceras de seguridad | E10 §8 |
| Server-Sent Events frente a WebSocket y sondeo | A03 §4; E08 §3 |
| Funcionamiento sin conexión: service worker, almacenamiento local | E12 §7; E09 §10.2 |
| Proxy inverso, reparto de carga, salud de réplicas | E11 §2.2 |

**Ejercicios**

1. Con `curl -I`, mira las cabeceras de `/api/v1/cartelera`, de un archivo de `/assets/` y de `/api/v1/yo/entradas`. Explica cada `Cache-Control`.
2. Con `curl -N` conéctate a `/api/v1/eventos` y mira llegar los eventos mientras apartas un asiento en el navegador.
3. En las herramientas del navegador, activa "sin conexión" y abre "Mis entradas". Revisa qué guarda el service worker y qué hay en IndexedDB.
4. Lanza 5 000 peticiones a `/api/v1/filas/general/estado` y cuenta cuántas llegaron al servidor (registros de `api`).
5. Ejecuta `testssl.sh` contra el proxy y lee el informe.

**Preguntas**

- ¿Por qué una respuesta marcada `public` no puede depender de la sesión?
- ¿Por qué el service worker **no** debe cachear ni reintentar las peticiones de pago?
- ¿Cuándo elegirías WebSocket en lugar de SSE?

**Lectura:** RFC 9111; especificación de SSE; documentación de Workbox.

## 4. Seguridad informática

| Concepto | Dónde verlo |
|---|---|
| Modelado de amenazas STRIDE | A05 |
| Control de acceso por roles con alcance; mínimo privilegio | E10 §3, §4 |
| Separación de funciones | E10 §5; E09 §2.6, §16 |
| Autenticación: sin contraseña, WebAuthn, TOTP, sesiones, CSRF | A02 ADR-12; E10 §2 |
| Criptografía aplicada: firma digital, HMAC, cifrado autenticado, derivación de claves | A03 §6; E10 §6; A02 ADR-10, ADR-11 |
| Auditoría a prueba de manipulación (cadena de hash) | E09 §12 |
| DevSecOps: SAST, SCA, DAST, secretos | E11 §5.2 |

**Ejercicios**

1. Toma un `token_qr`, decodifica su carga, cambia la butaca y preséntalo: observa el rechazo. Verifica una firma válida con la llave pública en un guion de 10 líneas.
2. Calcula a mano (con `openssl` o Python) el HMAC de un aviso y envíalo; luego cambia un carácter del cuerpo.
3. Con un usuario administrador de la base, modifica un registro de `auditoria` y llama a la verificación. Luego intenta lo mismo con el usuario de la aplicación.
4. Ingresa como cajero e intenta llamar a `/admin/versiones-precios`; ingresa como supervisor de Los Olivos y pide el aforo de Cusco.
5. Añade una fila al modelo STRIDE para una funcionalidad que no esté (por ejemplo, los cupones de A07 §2.4).

**Preguntas**

- ¿Qué garantiza la firma del QR y qué no?
- ¿Por qué los lectores tienen la llave pública y no una clave compartida?
- ¿Por qué se guarda el hash del token de sesión y no el token?
- Nombra un riesgo residual del diseño y cómo lo reducirías.

**Lectura:** Shostack (2014), caps. 1 a 3; OWASP ASVS; RFC 8032, 6238, 9106.

## 5. Algoritmos e investigación de operaciones

| Concepto | Dónde verlo |
|---|---|
| Heurística voraz con función de puntaje | E09 §14 (sugerencia de asientos) |
| Verificación de una restricción combinatoria | E09 §3.1 (asiento aislado) |
| Cubeta de fichas | E09 §6.4 |
| Programación lineal entera | A07 §2.5 |
| Modelos de inventario | A07 §2.6 |
| Teoría de colas básica | A04 §2; A03 §3 |

**Ejercicios**

1. Implementa `asientos_aislados` de E09 §3.1 en 30 líneas y pruébalo con los casos de V02 §11 (RN-11). Encuentra un caso donde la excepción aplica.
2. Cambia los pesos de la sugerencia y observa qué asientos propone. ¿Puedes construir una sala donde la heurística voraz dé un resultado claramente peor que el óptimo para grupos que llegan en secuencia?
3. Modela en PuLP la programación de un día de una sede (A07 §2.5) con datos inventados y resuélvela.
4. Calcula el nivel objetivo de reposición para un producto con demanda media de 400 por semana, desviación 60, entrega en 2 días y revisión semanal (A07 §2.6).

**Preguntas**

- ¿Cuál es la complejidad de la sugerencia de asientos? ¿Por qué no hace falta algo mejor?
- ¿Por qué la regla del asiento aislado no se verifica bajo bloqueo? ¿Qué se arriesga?

**Lectura:** Winston (2004), caps. 3, 9 y 15.

## 6. Inteligencia artificial y ciencia de datos

| Concepto | Dónde verlo |
|---|---|
| Pronóstico como regresión con variables explicativas | A03 §8; E09 §15 |
| Línea base, validación temporal, fuga de datos | A03 §8; A02 ADR-14 |
| Métricas: MAPE, WAPE y sus trampas | E09 §15.2 |
| Recomendación por filtrado colaborativo | A07 §2.2 |
| Detección de anomalías no supervisada | A07 §2.7 |

**Ejercicios**

1. Corre el pronóstico y compara MAPE del modelo y de la línea base por pliegue. ¿En qué pliegue gana por menos? ¿Por qué?
2. Cambia la validación temporal por una partición aleatoria: mira cómo "mejora" el error y explica por qué es falso.
3. Quita la variable de popularidad y mide cuánto empeora. ¿Qué te dice sobre películas nuevas?
4. Cambia la semilla o el ruido del generador de datos y repite: ¿el modelo sigue ganando?

**Preguntas**

- ¿Por qué con datos sintéticos el resultado demuestra el método y no el valor de negocio?
- ¿Qué pasa con las reglas de precio si el pronóstico no está disponible? ¿Por qué es un buen diseño?

**Lectura:** Hyndman y Athanasopoulos (2021), caps. 5 y 7.

## 7. Interacción humano-computador

| Concepto | Dónde verlo |
|---|---|
| Evaluación heurística | E12 §9 |
| Prueba con usuarios y escala SUS | E12 §10 |
| Accesibilidad: WCAG, navegación por teclado, lectores de pantalla | E12 §4, §5 |
| Diseño de mensajes de error | E12 §6 |
| Visibilidad del estado del sistema | E12 §2 |

**Ejercicios**

1. Haz la evaluación heurística sobre los bocetos con dos compañeros, por separado, y comparen: ¿encontraron los mismos problemas?
2. Completa una compra **solo con teclado** y luego con el lector de pantalla de tu celular. Anota cada tropiezo.
3. Ejecuta la prueba con 5 personas y calcula el SUS a mano.
4. Reescribe tres mensajes de error de E12 §6 para una persona que nunca compró por internet.

**Preguntas**

- ¿Por qué 5 usuarios bastan para encontrar la mayoría de los problemas de usabilidad?
- ¿Por qué el estado de un asiento no puede distinguirse solo por color?
- El límite de 8 minutos, ¿viola el criterio de tiempo ajustable de WCAG? Argumenta.

**Lectura:** Nielsen (1994); Brooke (1996); WCAG 2.1.

## 8. Calidad y pruebas

| Concepto | Dónde verlo |
|---|---|
| Pirámide de pruebas | V01 §1 |
| Pruebas basadas en propiedades | E09 §2.3 (P1 a P7); A03 §7 |
| Pruebas de mutación | V01 §7 |
| Pruebas de carga, estrés y caos | V01 §4, §5 |
| Invariantes como criterio de corrección | E05 §4; V03 §5 |
| ISO/IEC 25010 | G04 §2 |
| Criterios de aceptación verificables | V02 |

**Ejercicios**

1. Escribe una propiedad nueva para el motor de precios y deja que `hypothesis` busque un contraejemplo.
2. Corre `mutmut` y analiza un mutante que sobreviva: ¿qué prueba falta?
3. Introduce a propósito un error en `apartar` (quita el `WHERE estado = 'libre'`) y mira cuáles pruebas lo detectan y en qué nivel de la pirámide.
4. Ejecuta `make invariantes` después de una prueba de caos.

**Preguntas**

- ¿Por qué las pruebas de integración usan PostgreSQL real?
- ¿Qué mide el puntaje de mutación que la cobertura no mide?
- ¿Por qué el criterio final de las pruebas de fallas es un invariante y no una respuesta HTTP?

**Lectura:** Jia y Harman (2011); Basiri et al. (2016).

## 9. DevOps y nube

| Concepto | Dónde verlo |
|---|---|
| Integración y despliegue continuos | E11 §5 |
| Entornos y paridad | E11 §1; A02 ADR-18 |
| Observabilidad: trazas, métricas, registros | E11 §6 |
| Objetivos de nivel de servicio y presupuesto de errores | E11 §6.4 |
| Infraestructura como código; despliegue sin caída | A07 §2.14, §2.15 |
| Planificación de capacidad | A04 |

**Ejercicios**

1. Rompe una prueba a propósito y comprueba que el flujo impide el despliegue.
2. Sigue una compra por su identificador de traza desde la petición hasta el correo.
3. Calcula el presupuesto de errores de SLO-1 para un mes con 300 000 intentos de pago. ¿Cuántos fallos caben?
4. Escribe tu hipótesis de cuello de botella antes de la prueba de estrés y compárala con el resultado (A04 §5).

**Preguntas**

- ¿Por qué el rendimiento no se mide en la nube gratuita?
- ¿Qué diferencia hay entre una métrica, una traza y un registro? ¿Cuándo usas cada uno?
- ¿Por qué se alerta por percentiles y por tasa de quema, y no por promedio?

**Lectura:** Beyer et al. (2016), caps. 4 y 6; Humble y Farley (2010).

## 10. Legal y gestión (Perú)

| Concepto | Dónde verlo |
|---|---|
| Protección de datos personales | A06 §1; E10 §7 |
| Comprobantes de pago | A06 §2; E09 §17.1 |
| Libro de Reclamaciones | A06 §3 |
| Protección al consumidor | A06 §4 |
| Evaluación económica | A04 §6 |

**Ejercicios**

1. Verifica en la fuente oficial tres datos marcados [A VERIFICAR] y corrige el diseño si hace falta.
2. Ejerce cada derecho del titular en el sistema (acceso, rectificación, cancelación, oposición) y captura la evidencia.
3. Rehaz el cálculo de A04 §6.3 con otro descuento (−20 %) y otro margen de dulcería.
4. Presenta un reclamo de prueba y sigue su ciclo completo.

**Preguntas**

- ¿Qué datos se conservan al borrar una cuenta y con qué base?
- ¿Por qué el motor de precios no recibe ningún dato del cliente?
- ¿Qué supuesto domina el retorno de la inversión?

## 11. Arquitectura de software (transversal)

| Concepto | Dónde verlo |
|---|---|
| Atributos de calidad, escenarios y tácticas | A01 §3 |
| Estilos: monolito modular, puertos y adaptadores | A02 ADR-01; E03 |
| Registro de decisiones y compromisos | A02; A10 |
| Vistas: lógica, de procesos, física, de casos de uso | E03, E15, E11, E13 |

**Preguntas**

- Si mañana hubiera que soportar diez veces la carga, ¿qué tres cosas cambiarías primero y por qué en ese orden?
- Elige una decisión de A02 con la que **no** estés de acuerdo y defiende la alternativa.
