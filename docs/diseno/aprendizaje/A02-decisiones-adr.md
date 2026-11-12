# A02 · Registro de decisiones de arquitectura

> **Tipo:** explicación · **Lector:** estudiante
> Cumple el "registro de decisiones" del punto 6 y la regla 2 de la sección 14.1 de los requerimientos: en cada decisión importante, **qué se elige, una o dos alternativas, por qué se descartan y qué concepto se practica**.
> Formato: registro de decisión de arquitectura (Nygard, 2011). Lo normativo (qué construir) está en `especificacion/`; aquí está el razonamiento.

## Índice

| ADR | Decisión | Curso o concepto |
|---|---|---|
| 01 | Monolito modular con puertos y adaptadores | Arquitectura de software |
| 02 | Python 3.13 con FastAPI asíncrono | Redes, sistemas operativos (E/S asíncrona) |
| 03 | PostgreSQL como única fuente de verdad | Base de datos |
| 04 | Concurrencia de asientos: bloqueo de fila sin espera | Base de datos: transacciones y concurrencia |
| 05 | Bandeja de salida transaccional y `worker` propio | Sistemas distribuidos: consistencia eventual |
| 06 | Redis solo para estado efímero | Sistemas distribuidos |
| 07 | Tiempo real con Server-Sent Events | Redes |
| 08 | Nginx como proxy con micro-caché | Redes: HTTP y caché |
| 09 | Compra consistente: intención, idempotencia, conciliación | Sistemas distribuidos: idempotencia, tolerancia a fallas |
| 10 | QR firmado con Ed25519 y validación con manifiesto | Criptografía aplicada |
| 11 | Cifrado en la aplicación e índice ciego | Criptografía: cifrado simétrico |
| 12 | Acceso sin contraseña para clientes; contraseña y TOTP para personal | Seguridad: autenticación, sesiones |
| 13 | Una sola aplicación web instalable (PWA) | Redes: sin conexión; IHC |
| 14 | Pronóstico con árboles potenciados y validación temporal | IA: series de tiempo, evaluación |
| 15 | Fila con número de orden, cubeta de fichas y sondeo | Sistemas distribuidos: control de admisión |
| 16 | Observabilidad con OpenTelemetry | DevOps, SRE |
| 17 | Estrategia y herramientas de prueba | Calidad y pruebas |
| 18 | Laboratorio en la PC; demo en nube gratuita | DevOps, nube |
| 19 | Dinero en céntimos y precios como versiones inmutables | Validación de datos, versionado |
| 20 | Nombres del dominio en español | Diseño guiado por el dominio |

---

## ADR-01 · Monolito modular con puertos y adaptadores

**Contexto.** Hay ~95 requerimientos por construir en un semestre, una carga de laboratorio que cabe en una PC, planes gratuitos y un equipo formado por IA supervisadas por un estudiante. Las reglas de negocio cruzan muchos temas (una compra toca asientos, precios, pagos, entradas, fila, comprobantes).

**Decisión.** Un solo programa de servidor dividido en módulos con fronteras verificadas por herramienta (`import-linter`), una sola base de datos, y los sistemas externos detrás de interfaces (puertos) con implementaciones intercambiables (adaptadores).

**Alternativas descartadas.**

- *Microservicios (un servicio por módulo).* Cada llamada entre módulos pasaría a ser una llamada de red que puede fallar; "apartar + cobrar + emitir" se volvería una transacción distribuida entre cuatro servicios; habría que operar descubrimiento, despliegues independientes y trazas entre servicios. Todo eso cuesta y no da nada que la carga de laboratorio necesite. Además, los planes gratuitos dan un solo contenedor pequeño.
- *Monolito sin fronteras ("gran bola de barro").* Más rápido al inicio, pero una IA implementadora que puede importar cualquier cosa desde cualquier lugar termina acoplando todo, y cada tarea rompe otra.

**Consecuencias.** (+) Una transacción local resuelve lo que en microservicios sería una saga entre servicios. (+) Un despliegue, una traza, una base. (+) Si algún día un módulo necesita separarse, sus fronteras ya existen. (−) Todo escala junto. (−) Un error grave tumba todo el proceso (mitigado con 2 réplicas).

**Lo que aprendes.** La unidad de modularidad (módulo) no tiene por qué ser la unidad de despliegue (servicio). Microservicios es una respuesta a problemas de organización y de escala que aquí no existen.

**Requerimientos.** RNF-COM-02, RNF-MAN-01, restricción "no compliques de más".

---

## ADR-02 · Python 3.13 con FastAPI asíncrono

**Contexto.** El equipo prefiere Python; el pronóstico será en Python. El sistema debe sostener 2 000 conexiones abiertas (eventos en vivo) y 400 a 800 peticiones por segundo, casi todas de espera (base de datos, Redis, pasarela), no de cálculo.

**Decisión.** Python 3.13, FastAPI sobre Uvicorn con `uvloop`, todo el camino de datos asíncrono (`asyncpg`, cliente asíncrono de Redis, `httpx`). Varios procesos por contenedor para usar varios núcleos.

**Alternativas descartadas.**

- *Django (síncrono) con Gunicorn.* Cada conexión abierta de eventos en vivo ocuparía un proceso o un hilo: 2 000 conexiones = 2 000 hilos. El modelo asíncrono mantiene miles de conexiones inactivas en un solo hilo.
- *Go o Java.* Rendirían más por núcleo, pero el equipo no los domina, habría dos lenguajes (el pronóstico seguiría en Python) y la evidencia previa (4 000 peticiones/s con 1 núcleo en un demo mínimo) dice que Python alcanza.

**Consecuencias.** (+) Un lenguaje para servidor, simulador y ciencia de datos. (+) Contrato OpenAPI generado, que usa la IA verificadora. (−) Por el bloqueo global del intérprete, un proceso usa un núcleo: por eso hay 4 procesos. (−) Una sola llamada bloqueante dentro de una corrutina detiene **todas** las peticiones de ese proceso: el pronóstico corre en un hilo aparte y está prohibido el acceso síncrono a la base.

**Lo que aprendes.** Diferencia entre concurrencia (muchas tareas en espera) y paralelismo (varios núcleos calculando); bucle de eventos; por qué la E/S asíncrona escala en conexiones.

**Requerimientos.** RNF-REN-01, RNF-REN-07.

---

## ADR-03 · PostgreSQL como única fuente de verdad

**Contexto.** Los dos requisitos más duros (no vender dos veces, no cobrar sin entregar) son de **integridad**. Hay también datos efímeros (fila, cachés).

**Decisión.** PostgreSQL 17 guarda todo lo que no se puede perder y es quien impone la integridad con transacciones, restricciones, índices únicos parciales y una restricción de exclusión. Acceso con SQLAlchemy 2 asíncrono; las consultas críticas se escriben en SQL explícito para controlar bloqueos y planes.

**Alternativas descartadas.**

- *Guardar los apartados en Redis (`SET NX` con vencimiento) y el resto en PostgreSQL.* Es un patrón conocido y muy rápido, pero crea **dos fuentes de verdad** para el mismo asiento: hay que coordinar "apartado en Redis" con "vendido en PostgreSQL", y si Redis se reinicia se pierden los apartados. A 8 apartados por segundo, PostgreSQL sobra.
- *Una base documental (MongoDB).* El dominio es relacional (función ↔ sala ↔ asiento ↔ entrada ↔ compra) y lo que más se necesita son transacciones y restricciones entre tablas.
- *SQLite.* No soporta bien muchos escritores concurrentes ni `SKIP LOCKED`.

**Consecuencias.** (+) Un solo lugar donde mirar para saber la verdad; los invariantes se comprueban con SQL. (+) Las garantías no dependen de que el código esté bien. (−) PostgreSQL es un punto único de falla (aceptado en laboratorio; el respaldo cubre la recuperación).

**Lo que aprendes.** Usar la base de datos como guardián de invariantes, no solo como almacén: restricciones `CHECK`, índices únicos **parciales** (`WHERE estado = 'activo'`), restricción de **exclusión** con rangos de tiempo, niveles de aislamiento.

**Requerimientos.** RNF-FIA-01, RNF-FIA-02, RNF-REN-05, RN-02.

---

## ADR-04 · Concurrencia de asientos: bloqueo de fila sin espera

**Contexto.** 1 000 peticiones simultáneas por la misma butaca; debe ganar exactamente una y las demás deben recibir respuesta rápida.

**Decisión.** Dentro de una transacción: `SELECT … WHERE estado = 'libre' ORDER BY asiento_id FOR UPDATE SKIP LOCKED`; si devuelve menos filas de las pedidas, se rechaza todo; si no, `UPDATE … SET estado = 'apartado'`. Como última defensa, un índice único parcial impide dos entradas vivas para el mismo asiento.

**Alternativas descartadas.**

- *Control optimista (columna de versión; el que llega tarde falla al confirmar).* Funciona, pero con mucha contención desperdicia trabajo: 999 transacciones avanzan, calculan precios y fallan al final.
- *`FOR UPDATE` sin `SKIP LOCKED`.* Las 999 peticiones hacen cola detrás de la primera esperando un bloqueo que, cuando llega, solo sirve para descubrir que el asiento ya no está libre. La cola consume conexiones y dispara los tiempos de respuesta.
- *Nivel de aislamiento `SERIALIZABLE`.* Correcto, pero obliga a reintentar transacciones abortadas y es más difícil de razonar que un bloqueo explícito.
- *Bloqueo distribuido en Redis.* Añade un sistema más que puede fallar entre el bloqueo y la escritura; ver ADR-03.

**Consecuencias.** (+) Respuesta inmediata al perdedor. (+) Sin interbloqueos (orden fijo y sin esperas). (−) Un rechazo ocasional "de más": si quien tenía el bloqueo termina revirtiendo, el otro fue rechazado aunque el asiento quedó libre. Se acepta: el cliente lo ve libre otra vez en 2 s.

**Lo que aprendes.** Bloqueo pesimista y optimista; qué es un interbloqueo y cómo se evita con orden de adquisición; `SKIP LOCKED`; por qué "comprobar y luego actualizar" sin bloqueo es una condición de carrera.

**Requerimientos.** RNF-FIA-01, RF-CLI-05, RF-TAQ-01.

---

## ADR-05 · Bandeja de salida transaccional y `worker` propio

**Contexto.** Al completar una compra hay que emitir un comprobante, mandar un correo y avisar por la aplicación. Si el servidor confirma la compra y muere antes de mandar el correo, el correo se pierde; si manda el correo y luego la transacción falla, se envió un correo de una compra que no existe.

**Decisión.** El cambio de estado y el evento ("compra completada") se guardan **en la misma transacción** (tabla `outbox_evento`). Un proceso aparte (`worker`) lee esa tabla y ejecuta a los suscriptores, con reintentos. Entrega **al menos una vez**; los suscriptores son idempotentes. El mismo `worker` ejecuta los trabajos periódicos con bucles `asyncio`.

**Alternativas descartadas.**

- *Celery con RabbitMQ o Redis como cola.* Publicar en la cola no es parte de la transacción de la base: vuelve el problema de las dos escrituras. Además añade un servicio que operar y que los planes gratuitos no dan.
- *Hacer todo dentro de la petición.* La compra tardaría lo que tarden el proveedor de comprobantes y el correo, y fallaría si ellos fallan.

**Consecuencias.** (+) Ningún evento se pierde ni se inventa. (+) Sin infraestructura extra: la cola es una tabla. (−) Retraso de hasta 1 s en lo asíncrono. (−) Un evento puede entregarse dos veces: todo suscriptor debe tolerarlo.

**Lo que aprendes.** El problema de la **doble escritura**; patrón de bandeja de salida (*transactional outbox*); "al menos una vez + idempotencia = efecto de una sola vez"; por qué no existe "exactamente una vez" en la entrega.

**Requerimientos.** RF-CLI-10, 13, 14; RNF-FIA-02.

---

## ADR-06 · Redis solo para estado efímero

**Contexto.** La fila necesita operaciones atómicas muy frecuentes sobre una cola ordenada; hay que repartir eventos en vivo entre dos procesos `api`; los límites de peticiones son contadores de vida corta.

**Decisión.** Redis 7 para: la fila (conjuntos ordenados y scripts Lua), Pub/Sub de eventos en vivo, límites de peticiones, cortacircuitos y cachés. **Regla:** nada en Redis es la única copia de algo que importe. Sin persistencia.

**Alternativas descartadas.**

- *Todo en PostgreSQL (`LISTEN/NOTIFY` y la fila en tablas).* Posible, pero 20 000 llegadas por minuto con sondeo convertirían a la base, que es el recurso más valioso, en el cuello de botella de algo que no necesita durabilidad.
- *Memoria del proceso.* Imposible con dos réplicas: cada una vería una fila distinta.

**Consecuencias.** (+) La fila no compite con las ventas por la base de datos. (+) Si Redis muere, no se pierde ninguna venta. (−) Si Redis muere durante una preventa, la fila se reinicia (injusto para quien esperaba) y la admisión se detiene (falla cerrada). Es el riesgo residual más visible del diseño.

**Lo que aprendes.** Clasificar los datos por lo que cuesta perderlos; scripts Lua como secciones críticas; falla abierta frente a falla cerrada.

**Requerimientos.** RF-CLI-06, RNF-REN-06, RNF-SEG-09.

---

## ADR-07 · Tiempo real con Server-Sent Events

**Contexto.** El mapa, el avance de la compra y el aforo deben actualizarse solos. La información fluye **del servidor al cliente**; lo que el cliente envía (apartar, pagar) ya son peticiones HTTP normales.

**Decisión.** Server-Sent Events (SSE): una respuesta HTTP que no termina y por la que el servidor escribe eventos de texto. Se tratan como **avisos de mejor esfuerzo** con una regla de corrección: cada cambio lleva la `version` del asiento y el cliente pide la instantánea al conectar, al reconectar y cada 30 s.

**Alternativas descartadas.**

- *WebSocket.* Es bidireccional, y aquí no hace falta. A cambio exige un protocolo propio de mensajes, reconexión manual, y pasa peor por proxies y funciones de borde.
- *Sondeo corto (preguntar cada 2 s).* 2 000 clientes × 0,5 peticiones/s = 1 000 peticiones/s solo para el mapa: más que toda la carga de negocio.

**Consecuencias.** (+) Es HTTP: mismas cookies, mismo proxy, reconexión automática del navegador. (+) Fácil de probar con cualquier cliente HTTP. (−) Un sentido solamente. (−) Requiere HTTP/2 o limitar a una conexión por pestaña (HTTP/1.1 permite 6 por origen): por eso hay un solo punto de conexión con varios canales.

**Lo que aprendes.** Sondeo, sondeo largo, SSE y WebSocket; reparto de mensajes (*fan-out*); contrapresión; por qué un canal en vivo no debe ser la fuente de verdad.

**Requerimientos.** RF-CLI-03, RNF-REN-03, RNF-REN-07, RF-SUP-01.

---

## ADR-08 · Nginx como proxy con micro-caché

**Contexto.** 20 000 personas en la fila consultan el mismo dato cada 6 s (≈ 3 300 peticiones/s). La cartelera es igual para todos. Hace falta TLS, límite por origen y reparto entre réplicas.

**Decisión.** Nginx delante de todo: TLS, cabeceras de seguridad, límite de 10 peticiones/s por origen, reparto entre réplicas con detección pasiva de fallas, y **micro-caché** (caché de 1 a 30 s) de las respuestas que el servidor marca como públicas.

**Alternativas descartadas.**

- *Caddy.* Más simple para TLS, pero la caché de respuestas requiere un complemento externo.
- *Sin caché en el proxy (caché en Redis desde la aplicación).* Cada petición seguiría llegando a Python; con caché en el proxy, 3 300 peticiones/s se atienden casi sin costo y el servidor recibe **una** por segundo.

**Consecuencias.** (+) El sondeo de la fila deja de ser un problema de capacidad. (+) El mismo `Cache-Control` sirve al navegador, al proxy y a un CDN. (−) Los datos públicos pueden tener hasta 30 s de antigüedad (por eso el precio definitivo se fija al apartar). (−) Una respuesta marcada pública por error se serviría a todos: la regla "público no depende de la sesión" es crítica.

**Lo que aprendes.** `Cache-Control`, caché compartida y privada, validación, `stale-while-revalidate`; el efecto "manada" y cómo `proxy_cache_lock` deja pasar una sola petición a recalcular.

**Requerimientos.** RNF-REN-06, RNF-OPE-06, RNF-SEG-03, RNF-SEG-09.

---

## ADR-09 · Compra consistente: intención, idempotencia y conciliación

**Contexto.** Cobrar ocurre en otro sistema (la pasarela). No existe una transacción que abarque "cobrar allá" y "registrar aquí". Entre ambos pasos, el proceso puede morir, la red puede cortarse y la respuesta puede no llegar (P-03: 120 reclamos al mes).

**Decisión.** Cuatro piezas que trabajan juntas:

1. **Intención antes de actuar:** se confirma en la base un `intento_pago` `en_proceso` *antes* de llamar a la pasarela.
2. **Idempotencia de extremo a extremo:** el cliente manda una clave; el servidor manda a la pasarela siempre la misma clave para ese intento; índices únicos impiden un segundo intento.
3. **Tres caminos, una función:** el resultado llega por la respuesta, por el aviso firmado o por la conciliación; los tres llaman a `procesar_resultado_pago`, que no hace nada si el intento ya está resuelto.
4. **Compensación:** si tras cobrar no se pueden emitir las entradas, se reembolsa automáticamente (una saga con su paso compensatorio).

Alrededor: tiempos límite, reintentos acotados con la misma clave y un cortacircuitos.

**Alternativas descartadas.**

- *Confirmación en dos fases (2PC).* Las pasarelas no la ofrecen; y bloquea recursos si el coordinador cae.
- *Confiar solo en el aviso de la pasarela.* Los avisos se pierden, se repiten y se pueden falsificar.
- *Emitir la entrada primero y cobrar después.* Convierte "cobro sin entrada" en "entrada sin cobro": peor para el negocio.

**Consecuencias.** (+) Cualquier falla en cualquier punto termina en `completada` o `reembolsada`. (+) Probable de forma automática con puntos de falla. (−) Más estados y más código que el camino feliz. (−) El cliente a veces verá "confirmando tu pago" durante unos segundos o minutos.

**Lo que aprendes.** Por qué no hay transacciones distribuidas "gratis"; sagas y compensación (Garcia-Molina y Salem, 1987); idempotencia; conciliación como red de seguridad; patrones de estabilidad (Nygard, 2018).

**Requerimientos.** RF-CLI-08, RF-SIS-01 a 03, RNF-FIA-02, RNF-FIA-06, RN-23, RN-24.

---

## ADR-10 · QR firmado con Ed25519 y validación con manifiesto

**Contexto.** La entrada debe poder verificarse sin internet (P-06), no debe poder fabricarse y debe servir una sola vez. Los lectores son celulares del personal: dispositivos poco confiables.

**Decisión.** El QR lleva los datos de la entrada y una firma digital **Ed25519**. El servidor firma con la llave privada; los lectores solo tienen la **pública**. El uso único lo da el estado: en línea, la base de datos; sin conexión, el manifiesto descargado y el registro local del lector, con detección de conflictos al sincronizar.

**Alternativas descartadas.**

- *HMAC (clave simétrica compartida con los lectores).* Más simple y con firma más corta, pero quien robe un lector obtiene la clave y puede **fabricar** entradas. Con firma asimétrica, robar un lector solo permite verificar.
- *QR con solo un identificador y consulta al servidor.* No funciona sin internet.
- *JWT estándar.* Sería lo mismo con una cabecera más larga; se usa el mismo esquema (carga + firma) con un prefijo fijo para que el QR sea más pequeño.

**Consecuencias.** (+) Verificación sin red en milisegundos. (+) La llave que firma nunca sale del servidor. (+) El campo `kid` permite cambiar de llave sin invalidar entradas. (−) La firma **no** impide reutilizar una captura: eso lo resuelve el estado, y con dos puertas sin conexión solo se detecta después. (−) El QR tiene ~300 caracteres: hay que mostrarlo grande.

**Lo que aprendes.** Criptografía simétrica y asimétrica; qué garantiza una firma (autenticidad e integridad) y qué no (vigencia, unicidad); gestión de llaves; el ataque de repetición.

**Requerimientos.** RF-CLI-09, RF-ING-01, RF-ADM-06.

---

## ADR-11 · Cifrado en la aplicación e índice ciego

**Contexto.** DNI, RUC, teléfono y domicilio deben guardarse cifrados (RNF-SEG-05), y a veces hay que buscar por ellos.

**Decisión.** Cifrado autenticado **AES-256-GCM** en la aplicación, con un nonce aleatorio por valor, un byte de versión de llave y el nombre de la columna como dato asociado. Para buscar sin descifrar, una columna paralela con `HMAC-SHA-256` del valor normalizado (índice ciego).

**Alternativas descartadas.**

- *Cifrado del disco o de la base completa.* Protege si roban el disco, no si alguien obtiene una consulta SQL o un respaldo lógico.
- *`pgcrypto` dentro de la base.* La llave viajaría en cada consulta y aparecería en los registros de PostgreSQL.
- *Cifrado determinista (mismo texto → mismo cifrado) para poder buscar.* Revela qué filas tienen el mismo valor.

**Consecuencias.** (+) Un volcado de la base no revela los documentos. (+) El dato asociado impide copiar un valor cifrado a otra columna. (−) No se puede ordenar ni buscar por prefijo. (−) Perder la llave es perder los datos; rotarla exige recifrar (por eso el byte de versión).

**Lo que aprendes.** Cifrado autenticado; por qué el nonce no se repite; diferencia entre cifrar, resumir (hash) y autenticar (HMAC); dónde debe vivir una llave.

**Requerimientos.** RNF-SEG-05, RNF-LEG-01.

---

## ADR-12 · Acceso sin contraseña para clientes; contraseña y TOTP para personal

**Contexto.** P-08: contraseñas débiles o robadas. RF-CLI-17 pide acceso sin contraseña con respaldo por correo; RF-ADM-02 exige segundo factor al personal.

**Decisión.**

- **Clientes:** código de un solo uso por correo (siempre disponible) y, opcionalmente, llave de acceso (*passkey*, WebAuthn).
- **Personal:** contraseña con Argon2id **más** TOTP obligatorio.
- **Sesiones:** token opaco aleatorio en una cookie `HttpOnly`; en el servidor se guarda su hash, lo que permite listarlas y revocarlas al instante.

**Alternativas descartadas.**

- *JWT como sesión (sin estado en el servidor).* No se puede revocar antes de que venza sin mantener una lista negra, que es justamente estado en el servidor. RF-CLI-19 pide cerrar sesiones por dispositivo.
- *Enlace mágico en lugar de código.* Falla si el correo se abre en otro dispositivo y entrena a las personas a pulsar enlaces de correos.
- *Solo llaves de acceso.* Aún no todos los dispositivos ni todas las personas las usan; hace falta el respaldo.
- *SMS como segundo factor.* Cuesta dinero y es vulnerable al cambio fraudulento de chip.

**Consecuencias.** (+) No hay contraseñas de clientes que robar. (+) Revocación inmediata. (−) El acceso del cliente depende de su correo: quien controla el correo controla la cuenta. (−) Cada petición consulta la sesión (mitigado con caché de 60 s).

**Lo que aprendes.** Factores de autenticación; WebAuthn y por qué resiste la suplantación; funciones de derivación costosas en memoria; sesión con estado frente a token autocontenido; CSRF.

**Requerimientos.** RF-CLI-17, 19; RF-ADM-02; RNF-SEG-02.

---

## ADR-13 · Una sola aplicación web instalable (PWA)

**Contexto.** Hace falta una aplicación "instalable en el celular" (RNF-USA-01), entradas visibles sin conexión, un lector de puerta que funcione sin red, taquilla y gestión. No hay presupuesto para tiendas de aplicaciones.

**Decisión.** Una aplicación web progresiva en React y TypeScript (Vite, Workbox), con cuatro áreas que se cargan bajo demanda según el rol. El lector de puerta es un área de la misma aplicación: usa la cámara del navegador e IndexedDB.

**Alternativas descartadas.**

- *Aplicaciones nativas (Android e iOS).* Dos bases de código más, publicación en tiendas (con costo) y revisión; nada de lo requerido lo exige.
- *Cuatro aplicaciones web separadas.* Cuatro configuraciones de construcción y despliegue para compartir el 60 % del código (cliente de API, mapa de asientos, autenticación).
- *Páginas generadas en el servidor.* Sin service worker ni estado local, no hay modo sin conexión.

**Consecuencias.** (+) Una base de código, un despliegue. (+) Instalación sin tienda. (−) En iOS la instalación es manual y algunas capacidades llegan más tarde. (−) El service worker es fácil de configurar mal: por eso la regla "la API de compra nunca se cachea ni se reintenta".

**Lo que aprendes.** Service workers y estrategias de caché; almacenamiento en el navegador; diseño "primero sin conexión"; división del código.

**Requerimientos.** RNF-USA-01, RF-CLI-12, RF-ING-01, RNF-COM-01.

---

## ADR-14 · Pronóstico con árboles potenciados y validación temporal

**Contexto.** Hay que pronosticar ocupación por función y dulcería por sede, con datos **sintéticos**, y demostrar que el modelo supera a un promedio simple (RNF-DAT-01).

**Decisión.** Regresión con árboles potenciados por gradiente (`HistGradientBoostingRegressor` de scikit-learn) sobre variables de calendario, sala, película y precio. Línea base: promedio de las 4 semanas previas. Evaluación con **validación de origen móvil** (entrenar solo con el pasado de lo que se evalúa) y MAPE más WAPE.

**Alternativas descartadas.**

- *Modelos clásicos de series de tiempo (ARIMA, suavizamiento exponencial) por función.* Cada función es casi única (otra película, otra sala): no hay una serie larga por función. El problema es más de regresión con variables explicativas que de extrapolar una serie.
- *Redes neuronales.* Con ~150 000 filas tabulares, los árboles potenciados rinden igual o mejor, entrenan en segundos y caben en 512 MB.
- *Validación cruzada aleatoria.* Mezcla futuro y pasado: el modelo "ve" la semana que debe predecir y el error sale irrealmente bajo (fuga de datos).

**Consecuencias.** (+) Entrena en la propia PC en segundos. (+) El criterio de aceptación es honesto: si no supera a la línea base, el panel lo dice. (−) Con datos sintéticos, el modelo solo "redescubre" la fórmula con que se generaron: demuestra el **método**, no el valor de negocio. (−) Las películas nuevas dependen de una popularidad estimada a mano.

**Lo que aprendes.** Línea base; fuga de datos; validación temporal; por qué el MAPE engaña cerca de cero y qué aporta el WAPE.

**Requerimientos.** RF-OPE-04, RNF-DAT-01.

---

## ADR-15 · Fila con número de orden, cubeta de fichas y sondeo

**Contexto.** 20 000 llegadas en un minuto, nunca más de 2 000 comprando, ritmo configurable ± 10 %, orden justo, aviso de agotado en ≤ 10 s, y planes gratuitos.

**Decisión.**

- Cada persona recibe un **número de orden** (contador atómico). Quienes llegaron antes de abrir se numeran al azar al abrir (RN-40).
- El `worker` admite cada segundo según una **cubeta de fichas** (ritmo) y el **cupo** libre, y publica un solo número: `admitidos_hasta`.
- Quien espera consulta cada 6 s un **estado compartido** (igual para todos, cacheado 1 s en el proxy) y calcula su posición: `ordinal − admitidos_hasta`.
- La admisión está **siempre activa**; sin congestión es instantánea e invisible.

**Alternativas descartadas.**

- *Una conexión en vivo por persona en espera.* 20 000 conexiones abiertas no caben en un contenedor gratuito y obligan a repartir 20 000 mensajes en cada actualización.
- *Consultar "mi posición" al servidor (un `ZRANK` por petición).* 3 300 consultas personalizadas por segundo no se pueden cachear.
- *Sin fila: limitar peticiones y devolver error.* Es exactamente P-01: gana el que recarga más rápido y todos ven errores.

**Consecuencias.** (+) El costo de 20 000 personas esperando es una petición por segundo al servidor. (+) Cambiar el ritmo es cambiar un número. (−) La posición mostrada es una cota superior (quien abandona no se descuenta). (−) Hasta 7 s de retraso en enterarse de la admisión.

**Lo que aprendes.** Control de admisión y contrapresión; cubeta de fichas; ley de Little (2 000 = 500/min × 4 min); cómo convertir un dato personalizado en uno compartido y cacheable.

**Requerimientos.** RF-CLI-06, RF-GER-10, RNF-ESP-01 a 05, RNF-REN-06.

---

## ADR-16 · Observabilidad con OpenTelemetry

**Contexto.** RNF-OPE-01 pide trazas, métricas y registros del 100 % de las compras, y alertas; con planes gratuitos.

**Decisión.** OpenTelemetry como estándar único de instrumentación, exportando por OTLP a Grafana (local: una imagen con todo; nube: plan gratuito). Registros JSON con el identificador de traza. SLO con presupuesto de errores.

**Alternativas descartadas.**

- *Solo registros.* No responden "¿cuánto tardó cada paso de esta compra?" ni permiten alertar por percentiles.
- *Un producto propietario (agente de un proveedor).* Ata el código a un proveedor; con OTLP se cambia de destino con una variable de entorno.

**Consecuencias.** (+) Una compra se sigue de punta a punta, incluido el `worker`. (+) Las mismas métricas sirven para las pruebas de carga y para las alertas. (−) La instrumentación consume CPU y memoria: se muestrea al 10 % lo que no es compra, y se apaga el visualizador durante las pruebas de carga más pesadas.

**Lo que aprendes.** Las tres señales; percentiles frente a promedios; SLI, SLO y presupuesto de errores (Beyer et al., 2016); cardinalidad de etiquetas.

**Requerimientos.** RNF-OPE-01, RNF-OPE-03.

---

## ADR-17 · Estrategia y herramientas de prueba

**Contexto.** Quien verifica es otra IA sin acceso al código. Los fallos más graves (doble venta, cobro huérfano) solo aparecen con concurrencia real y con fallas.

**Decisión.**

- Pirámide: unitarias del dominio puro; integración contra PostgreSQL y Redis **reales** (testcontainers); aceptación por HTTP; pocas de extremo a extremo.
- Pruebas basadas en **propiedades** y de **mutación** para precios.
- Carga: un **generador propio en Python** (cada usuario es una corrutina con su turno, su pase y su conexión SSE) para carga sostenida, llegada masiva, caída y estrés; **k6** para la prueba de mismo asiento.
- Fallas: puntos de falla con nombre en el servidor + modos de falla del simulador + apagar contenedores.
- Verificación final siempre con **invariantes en SQL** y cuadre de dinero.

**Alternativas descartadas.**

- *Dobles de prueba de la base de datos (o SQLite en memoria).* Pasarían pruebas que en PostgreSQL fallan: bloqueos, `SKIP LOCKED`, restricciones de exclusión.
- *Solo k6.* No maneja SSE sin extensiones de terceros y cada usuario virtual ocupa entre 1 y 5 MB: 20 000 usuarios pedirían más memoria de la que tiene la PC (A04 §3.4).
- *Solo pruebas de extremo a extremo.* Lentas y frágiles; no dicen dónde está el fallo.

**Consecuencias.** (+) "Funciona" significa "los invariantes se cumplen después de romperlo", no "el camino feliz pasa". (−) Dos herramientas de carga, y el generador propio hay que escribirlo y probarlo. (−) El generador comparte PC con el sistema: los números son conservadores y deben interpretarse.

**Lo que aprendes.** Pirámide de pruebas; pruebas de propiedades (enunciar lo que siempre debe cumplirse); mutación (probar las pruebas); ingeniería del caos; diferencia entre verificar un resultado y verificar un invariante.

**Requerimientos.** RNF-MAN-01 a 03, RNF-FIA-05, sección 10 de los requerimientos.

---

## ADR-18 · Laboratorio en la PC; demo en nube gratuita

**Contexto.** Todo debe funcionar con planes gratuitos; las metas de carga son de laboratorio. Los planes gratuitos ofrecen 0,1 CPU, 512 MB y servicios que se duermen.

**Decisión.** Dos destinos con propósitos distintos: **la PC** (Docker Compose, 2 réplicas) es donde se miden rendimiento y fiabilidad; **la nube gratuita** (Cloudflare Pages + Render + Neon + Grafana Cloud) demuestra despliegue continuo, HTTPS real, CDN y la aplicación instalada en un celular. La misma imagen corre en ambos.

**Alternativas descartadas.**

- *Medir el rendimiento en la nube gratuita.* 0,1 CPU no representa el diseño; se mediría al proveedor.
- *Una máquina virtual gratuita grande (por ejemplo, las de arquitectura ARM de algunos proveedores).* Daría un entorno parecido a la PC, pero exige tarjeta de crédito, la disponibilidad no está garantizada y no enseña servicios administrados. Queda como opción en A10.
- *Kubernetes.* Demasiada operación para dos contenedores.

**Consecuencias.** (+) Costo cero y sin tarjeta. (+) Se aprende a separar "qué prueba cada entorno". (−) En la nube, `api` y `worker` comparten proceso y el primer acceso tarda ~1 min. (−) La disponibilidad mensual real no se puede medir: se mide durante las pruebas (S-39).

**Lo que aprendes.** Entornos y paridad entre ellos; integración y despliegue continuos; límites de los planes gratuitos; infraestructura declarada.

**Requerimientos.** Restricción de costo; RNF-OPE-02, RNF-OPE-06.

---

## ADR-19 · Dinero en céntimos y precios como versiones inmutables

**Contexto.** RF-GER-03 exige precios con exactamente 2 decimales y dentro de límites; RF-GER-06 pide vigencia programada y vuelta atrás; RN-16, precio fijo desde el apartado; RF-FIN-04, auditoría de cambios.

**Decisión.** El dinero es un entero de céntimos en la base y en memoria (texto con 2 decimales solo en la API). Los precios base y las reglas se agrupan en **versiones**: un borrador se edita; al publicarse queda **inmutable** con sus fechas. La versión vigente se calcula por fecha. Volver atrás es publicar una copia.

**Alternativas descartadas.**

- *Números de coma flotante.* `0.1 + 0.2 ≠ 0.3`: los totales no cuadrarían con la suma de las partes.
- *Editar las reglas "en vivo" y guardar un historial aparte.* No se podría responder "¿con qué reglas se calculó este precio?" ni simular antes de publicar, y un error se aplicaría al instante.

**Consecuencias.** (+) Todo precio cobrado apunta a la versión y a las reglas que lo produjeron. (+) Simular, programar y deshacer salen del mismo mecanismo. (−) Cambiar un solo precio exige crear una versión.

**Lo que aprendes.** Representación exacta del dinero; inmutabilidad y versionado como forma de auditoría; validar en el borde (formato) y en el núcleo (reglas).

**Requerimientos.** RF-GER-03, 05, 06, 07; RN-14, RN-16.

---

## ADR-20 · Nombres del dominio en español

**Contexto.** Los requerimientos, las reglas de negocio y el glosario están en español. Tres lectores distintos (dos IA y un estudiante) deben usar los mismos nombres.

**Decisión.** Los nombres del dominio van en español sin tildes ni ñ (`funcion`, `apartado`, `entrada`, `nino`) en código, tablas, API y eventos. Las palabras propias de las librerías quedan como son.

**Alternativa descartada.** *Todo en inglés.* Es la convención más común, pero obliga a traducir cada término del glosario (¿"apartado" es *hold* o *reservation*?) y a mantener esa traducción idéntica en 30 documentos y en dos IA; cada traducción distinta es un defecto.

**Consecuencias.** (+) El requerimiento, la tabla, la ruta y la prueba usan la misma palabra. (−) Mezcla visual de español e inglés en el código. (−) Menos familiar para quien venga de proyectos en inglés.

**Lo que aprendes.** Lenguaje ubicuo (Evans, 2003): el vocabulario del negocio y el del código deben ser el mismo.

**Requerimientos.** Regla 2 del encargo (nombres consistentes); trazabilidad.
