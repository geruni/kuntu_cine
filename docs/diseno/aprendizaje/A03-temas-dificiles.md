# A03 · Los temas difíciles, explicados

> **Tipo:** explicación · **Lector:** estudiante
> Ocho problemas que hacen difícil este caso. Para cada uno: el problema, por qué las soluciones ingenuas fallan, la solución elegida, lo que aún puede salir mal y un experimento para verlo con tus propios ojos. Lo que se construye está en [E09](../especificacion/E09-reglas-y-algoritmos.md); aquí está la teoría.

## 1. Concurrencia de asientos

### El problema

Dos personas ven libre la butaca F-12 y pulsan "Apartar" en el mismo milisegundo. El código ingenuo hace:

```
1. leer: ¿F-12 está libre?      → sí   (las dos peticiones leen "sí")
2. escribir: F-12 = apartado     → las dos escriben
```

Entre el paso 1 y el 2 hay una ventana. Se llama **condición de carrera** del tipo "comprobar y luego actuar". No se arregla con un `if` más: las dos peticiones corren en procesos distintos y ninguna ve lo que hace la otra hasta que confirma.

### Por qué fallan los intentos habituales

| Intento | Por qué no basta |
|---|---|
| "Verifico otra vez antes de guardar" | La ventana se hace más chica, no desaparece |
| Un candado en memoria (`threading.Lock`) | Hay 4 procesos en 2 contenedores: cada uno tiene su propio candado |
| Subir el nivel de aislamiento a `REPEATABLE READ` | Evita lecturas inconsistentes, pero dos transacciones pueden leer "libre" y ambas intentar escribir; una abortará con error de serialización y hay que programar el reintento |
| Confiar en que "es muy improbable" | Con 1 000 peticiones simultáneas por la butaca más deseada de un estreno, es seguro |

### La solución, en tres capas

1. **Bloqueo de fila.** `SELECT … FOR UPDATE` hace que PostgreSQL entregue la fila a una sola transacción; las demás no pueden bloquearla hasta que la primera termine.
2. **Sin espera.** Con `SKIP LOCKED`, la segunda transacción no hace cola: la fila bloqueada "no aparece" en su resultado. Pidió 1 asiento y recibió 0 filas → responde "no disponible" al instante.
3. **Última defensa en el esquema.** Aunque el código tuviera un error, el índice único parcial `entrada_viva_uq` hace que la base **rechace** la segunda entrada viva para el mismo asiento. El invariante no depende de que el programador no se equivoque.

El orden fijo (`ORDER BY asiento_id`) importa cuando se piden varios asientos: si A bloquea F-1 y espera F-2 mientras B bloquea F-2 y espera F-1, hay **interbloqueo**. Con `SKIP LOCKED` nadie espera, así que no puede ocurrir; el orden es un cinturón adicional.

### Pesimista u optimista

- **Pesimista** (lo elegido): "voy a chocar, así que tomo el candado antes". Bueno cuando hay mucha disputa por pocos recursos, como una preventa.
- **Optimista**: "no voy a chocar; si choqué, me entero al guardar" (`UPDATE … WHERE version = 7`). Bueno cuando los choques son raros, como editar el perfil.

El diseño usa los dos: pesimista para apartar; optimista (el `UPDATE … WHERE estado = <origen>`) para las transiciones de estado, donde casi nunca hay disputa.

### Lo que todavía puede pasar

- Un rechazo "de más" (quien tenía el bloqueo revierte). Inofensivo.
- Dos selecciones simultáneas en la misma fila pueden dejar un asiento aislado (RN-11 se comprueba sin bloquear a los vecinos). Se acepta: es una regla comercial.

### Experimento

Escribe la versión ingenua (leer, esperar 50 ms, escribir) y lánzale 50 peticiones a la vez: verás varias "ganadoras". Cambia a `FOR UPDATE` sin `SKIP LOCKED` y mide el p99: verás la cola. Añade `SKIP LOCKED`: una ganadora y p99 bajo. Es la prueba 4.3 de V01 en pequeño.

**Para profundizar:** Kleppmann (2017), cap. 7; documentación de PostgreSQL, "Explicit Locking".

## 2. Consistencia de la compra con pagos

### El problema

Cobrar ocurre en la pasarela; registrar la venta ocurre en tu base. Son dos sistemas y **no hay una transacción que abarque los dos**. Mira todo lo que puede pasar entre "pedí el cobro" y "lo anoté":

```
servidor ──(cobra S/ 37.50)──▶ pasarela
servidor ◀──(aprobado)──────── pasarela
   ✗ aquí muere el proceso, o se corta la red, o vence el tiempo de espera
```

Desde el servidor, "no recibí respuesta" puede significar tres cosas indistinguibles: la petición no llegó, llegó y se rechazó, o llegó y **se cobró**. Es el problema de los dos generales: con una red que pierde mensajes, ninguna cantidad de confirmaciones da certeza.

### Las cuatro piezas de la solución

**(a) Anotar la intención antes de actuar.** Antes de llamar a la pasarela se confirma en la base un `intento_pago` en estado `en_proceso`. Si el proceso muere, queda una nota: "estaba cobrando esto, con esta clave". Sin esa nota, un cobro huérfano sería invisible.

**(b) Idempotencia.** Una operación es idempotente si hacerla dos veces deja el mismo resultado que hacerla una. Se consigue con una **clave**: el cliente genera una (`Idempotency-Key`), y el servidor envía a la pasarela siempre la misma clave para ese intento. Si llega un reintento, la pasarela responde "ya lo hice, este es el resultado" en vez de cobrar otra vez. La idempotencia convierte "no sé si llegó" en "lo mando de nuevo sin miedo".

**(c) Tres caminos, una sola función.** El resultado del cobro puede saberse por la respuesta HTTP, por el aviso que la pasarela manda después (*webhook*) o preguntándole (conciliación). Los tres llaman a `procesar_resultado_pago`, que empieza con "¿este intento sigue `en_proceso`? Si no, no hago nada". Da igual cuál llegue primero, si llegan dos o si uno no llega nunca.

**(d) Compensación.** Si se cobró pero ya no se puede entregar (los asientos se liberaron, la función se canceló), no se "deshace" el cobro: se hace una operación nueva que lo compensa, el **reembolso**. Una secuencia de pasos locales, cada uno con su compensación, es una **saga**.

### Por qué la compra tiene un estado `cobrada`

Podría parecer un estado inútil (dura milisegundos). Existe para que sea **imposible perder la información** "ya tengo el dinero": es un hecho durable del que otro proceso puede partir. La conciliación busca compras `cobrada` con más de 30 s y las termina.

### "Exactamente una vez" no existe; lo que existe es esto

```
entrega al menos una vez  +  receptor idempotente  =  efecto de una sola vez
```

Aplica a todo el diseño: avisos de la pasarela (se deduplican por identificador), eventos de la bandeja de salida (cada suscriptor usa una clave única), sincronización del lector (cada validación trae su identificador).

### La bandeja de salida

Problema hermano: al completar la compra hay que guardar en la base **y** mandar un correo. Si haces las dos cosas por separado, cualquiera puede fallar sola. La solución es escribir el "tengo que mandar un correo" **en la misma transacción** que la compra, y que otro proceso lo lea y lo ejecute. La transacción de la base garantiza que o existen las dos cosas o ninguna.

### Lo que todavía puede pasar

- El cliente ve "confirmando tu pago" unos segundos (o minutos, si la pasarela está caída).
- Un cargo que la pasarela registra y el sistema nunca pidió (error del proveedor): lo detecta la conciliación diaria y lo resuelve una persona.

### Experimento

Activa el punto de falla `despues_de_cobrar: matar`, paga, y mira la tabla `intento_pago` (queda `en_proceso`) y el simulador (el cargo existe). Espera el aviso o ejecuta `conciliar_pagos` y observa cómo la compra termina sola. Luego desactiva la conciliación y los avisos: tendrás un cobro huérfano, exactamente el problema P-03.

**Para profundizar:** Garcia-Molina y Salem (1987); Helland (2007); Richardson (2018), caps. 3 y 4; Kleppmann (2017), caps. 8 y 11.

## 3. Fila virtual

### El problema

En la última preventa llegaron todos a la vez y la web estuvo 40 minutos caída (P-01). Un servidor saturado no atiende "más lento a todos": deja de atender. Las colas internas crecen, los tiempos de espera vencen, los clientes reintentan y la carga **aumenta** justo cuando el sistema está peor. Es un colapso por congestión.

### La idea: control de admisión

Un sistema tiene una capacidad. La única forma de protegerla es **no dejar entrar más trabajo del que puede terminar**. La fila mueve la espera de dentro del sistema (donde consume memoria, conexiones y bloqueos) hacia fuera (donde solo consume paciencia).

**Cuánta gente cabe: la ley de Little.** En régimen estable, `L = λ × W`: personas dentro = llegadas por unidad de tiempo × tiempo que cada una permanece. Si una compra dura 4 min y se admiten 500 por minuto, hay 2 000 comprando a la vez. Por eso el cupo (2 000) y el ritmo (500/min) no son dos números independientes: junto con la duración, cada par determina el tercero.

**Cómo se cumple el ritmo: cubeta de fichas.** Cada segundo caen `ritmo/60` fichas en una cubeta; admitir a una persona gasta una ficha. La cubeta tiene tope (10 s de ritmo) para que, tras una pausa, no entre una ráfaga gigante. Es el mismo algoritmo que limita peticiones por segundo.

**Dos límites, no uno.** El ritmo limita cuántos entran por minuto; el cupo limita cuántos están dentro. Si la gente tarda más de lo previsto en comprar, el ritmo solo no bastaría: se acumularían. El cupo lo impide.

### La pregunta clave: ¿cómo sabe cada persona su posición sin saturar al servidor?

Lo ingenuo: cada persona pregunta "¿cuál es **mi** posición?" cada pocos segundos. Son 20 000 respuestas distintas: imposibles de cachear.

El truco: separar lo que es **propio** de lo que es **común**.

- Propio y fijo: tu número de orden (te lo dan una vez).
- Común y cambiante: hasta qué número se ha admitido (`admitidos_hasta`).

Tu posición es `ordinal − admitidos_hasta`: una resta que hace tu celular. El servidor solo publica **un** número, igual para todos, que el proxy puede guardar un segundo y entregar a 20 000 personas sin molestar al servidor. Convertir un dato personalizado en uno compartido es una de las técnicas de escalabilidad más útiles que existen.

### Justicia

- **Después de abrir:** orden estricto de llegada (un contador atómico).
- **Antes de abrir:** orden al azar (RN-40). Si el orden fuera el de llegada, ganaría quien tiene el mejor programa para recargar la página a las 9:59:59. El sorteo quita el incentivo.
- **Un turno por cuenta** y pase atado a la cuenta: abrir diez pestañas no da diez turnos.

### Cuando falla el propio guardián

Si Redis (donde vive la fila) no responde, hay dos opciones: dejar pasar a todos (**falla abierta**) o a nadie (**falla cerrada**). En una preventa se elige cerrada: dejar pasar a todos es volver al colapso y además saltarse la fila. Fuera de preventa se elige abierta: PostgreSQL sigue impidiendo la doble venta y no vale la pena detener la venta normal.

### Lo que todavía puede pasar

- Si Redis se reinicia, se pierde el orden: todos piden turno otra vez.
- La posición es una cota superior: quien abandona no se descuenta, así que la espera real suele ser menor que la mostrada.

### Experimento

En la prueba 4.2 de V01, grafica `kc_fila_activos`: debe subir en línea recta (500 por minuto), llegar a 2 000 y quedarse ahí. Luego quita el cupo y sube el ritmo a 5 000: verás crecer los tiempos de respuesta hasta el colapso.

**Para profundizar:** Little (1961); Harchol-Balter (2013), caps. 1 a 3; Beyer et al. (2016), cap. 22 (fallas en cascada).

## 4. Tiempo real

### El problema

Cuando alguien aparta F-12, los demás deben verlo en ≤ 2 s. El servidor necesita **empujar** información al navegador, y HTTP nació para que el navegador **pida**.

### Las cuatro técnicas

| Técnica | Cómo funciona | Cuándo conviene |
|---|---|---|
| Sondeo | El cliente pregunta cada N segundos | Datos compartidos y cacheables (la fila) |
| Sondeo largo | El cliente pregunta y el servidor demora la respuesta hasta tener algo | Compatibilidad con redes antiguas |
| **Server-Sent Events** | Una respuesta HTTP que no termina; el servidor escribe eventos de texto | Del servidor al cliente (mapa, aforo, avance de la compra) |
| WebSocket | Conexión bidireccional con protocolo propio | Ambos lados envían mucho (juegos, edición colaborativa) |

El diseño usa sondeo para la fila (20 000 personas, un dato común) y SSE para los admitidos (≤ 2 000 personas, datos por función).

### Tres problemas que aparecen al hacerlo de verdad

**Reparto entre procesos.** Hay 4 procesos `api`; el cliente A está conectado al proceso 1 y el cambio lo produce una petición atendida por el proceso 3. Hace falta un canal entre procesos: Redis Pub/Sub. Cada proceso escucha y reparte a **sus** conexiones.

**Amplificación.** Un cambio de asiento se envía a todos los que miran esa función. Con 60 cambios por segundo y 2 000 espectadores serían 120 000 mensajes por segundo. Solución: **agrupar** los cambios de una función cada 500 ms en un solo mensaje. Se cambia medio segundo de retraso por dos órdenes de magnitud menos de trabajo.

**Clientes lentos.** Si un celular con mala red no lee, sus mensajes se acumulan en la memoria del servidor. Solución: cola acotada por conexión; si se llena, se vacía y se le dice "resincronízate". Eso es **contrapresión**: el lento no puede perjudicar a los demás.

### La decisión que lo simplifica todo

Los eventos en vivo son **avisos, no la verdad**. Pueden perderse, repetirse o llegar desordenados, y el sistema sigue correcto porque:

1. cada cambio lleva la `version` del asiento y el cliente ignora versiones viejas (aplicar un evento es idempotente);
2. el cliente pide la instantánea completa al conectar, al reconectar y cada 30 s;
3. si el mapa muestra libre un asiento que no lo está, el servidor lo rechaza al apartar.

Compara con los eventos que **no** pueden perderse (correo de la compra, comprobante): esos van por la bandeja de salida. Elegir la garantía de entrega según lo que cuesta perder el mensaje es una decisión de diseño, no un detalle.

### Experimento

Abre el mapa en dos navegadores y aparta en uno. Luego mata `api-1` con el mapa abierto: el navegador reconecta solo y pide la instantánea. Por último, comenta la agrupación de 500 ms y repite la prueba de carga: mira la CPU.

**Para profundizar:** especificación de SSE (WHATWG); Kleppmann (2017), cap. 11.

## 5. Validación sin conexión

### El problema

Se cae internet en una sede con 180 personas en la puerta (P-06). El lector debe decidir **solo**. Es el teorema CAP en un caso de la vida real: con la red partida, hay que elegir entre **consistencia** (no dejar entrar a nadie porque no puedo verificar) y **disponibilidad** (dejar entrar con lo que sé). RN-39 elige disponibilidad. Fíjate que para apartar asientos se eligió lo contrario: el mismo sistema toma decisiones distintas según lo que cuesta equivocarse.

### Lo que el lector necesita saber, y de dónde lo saca

| Pregunta | Respuesta sin conexión |
|---|---|
| ¿Esta entrada la emitió Kuntur? | Firma digital verificada con la llave pública guardada |
| ¿Es para esta función, sala y hora? | Está dentro del QR (firmado) |
| ¿Fue anulada o revendida? | Manifiesto descargado mientras había red |
| ¿Ya se usó en **esta** puerta? | Registro local del lector |
| ¿Ya se usó en **otra** puerta? | **No se puede saber** |

La última fila no tiene solución sin comunicación. Ninguna técnica la resuelve: es una propiedad del problema. Lo único posible es **detectarlo después**.

### Sincronizar sin romper nada

Cuando vuelve la red, cada lector envía lo que decidió. El servidor debe cumplir tres cosas:

1. **No duplicar:** cada validación trae un identificador generado en el lector; reenviar no cambia nada.
2. **No rechazar lo ya ocurrido:** la persona ya entró. El servidor registra el hecho y marca el conflicto; no puede "deshacer" la realidad.
3. **Contar bien:** dos personas entraron con la misma entrada → el aforo sube 2, porque el aforo mide personas, no entradas.

### Relojes

"¿Quién usó la entrada primero?" suena fácil hasta que recuerdas que cada celular tiene su reloj y pueden diferir en minutos. Los relojes físicos no sirven para ordenar eventos entre máquinas (Lamport, 1978). El diseño guarda en cada validación un **reloj lógico híbrido**: la hora del dispositivo corregida para que nunca retroceda y nunca quede detrás de una hora ya vista del servidor, más un contador para desempatar. En alcance C, el servidor da por primera a la que procesa primero; ordenar con el reloj híbrido es alcance D (A07 §2.3).

### Lo que todavía puede pasar

- Dos puertas sin red aceptan la misma entrada (se detecta, no se evita).
- Una entrada anulada después de la última descarga del manifiesto es aceptada (se detecta).
- Un lector con la hora mal puesta acepta fuera de la ventana de ingreso.

### Experimento

Con Playwright, pon el lector sin conexión y valida la misma entrada en dos contextos de navegador distintos. Vuelve a conectar y mira la tabla `validacion`: una con `conflicto = 'ninguno'` y otra con `'duplicada'`.

**Para profundizar:** Kleppmann (2017), caps. 5, 8 y 9; Lamport (1978); Kulkarni et al. (2014).

## 6. La entrada con QR

### Qué debe garantizar y qué herramienta da cada garantía

| Garantía | Herramienta | Por qué esa |
|---|---|---|
| No se puede fabricar una entrada | Firma digital | Solo quien tiene la llave privada puede producir una firma válida |
| No se puede alterar (cambiar la butaca) | La misma firma | Cubre todos los datos del QR |
| Se verifica sin internet | Llave **pública** en el lector | Verificar no requiere secretos |
| Robar un lector no permite fabricar | Criptografía **asimétrica** | El lector no tiene la llave que firma |
| Sirve una sola vez | **Estado**, no criptografía | Una firma válida sigue siendo válida después de usarla |

La última fila es el error conceptual más común: creer que "está firmado" significa "es válido ahora". La firma responde *quién lo dijo*; no responde *si sigue siendo cierto*.

### Simétrica o asimétrica

Con HMAC (simétrica), la misma clave firma y verifica: todo lector tendría el poder de fabricar entradas. Con Ed25519 (asimétrica), la llave privada firma y la pública solo verifica. Se usa HMAC donde las dos partes son de confianza y una sola verifica (los avisos de la pasarela) y firma digital donde quien verifica no debe poder firmar (los lectores).

### El ataque de repetición

Una captura de pantalla del QR es idéntica al original. Contra eso hay tres defensas, de menor a mayor costo:

1. marcar la entrada como usada (lo que hace el diseño, perfecto con red);
2. registro local en cada lector (cubre la misma puerta sin red);
3. un QR que cambia cada 30 s a partir de un secreto del dispositivo (variante avanzada, A07 §3): una captura deja de servir en segundos, pero exige que la aplicación esté abierta y complica la validación sin conexión.

### Por qué el QR lleva `kid`

El identificador de llave permite tener varias llaves a la vez: la nueva firma, las anteriores siguen verificando hasta que venzan las entradas que firmaron. Así se puede rotar la llave sin invalidar lo ya vendido (RF-ADM-06, alcance D, pero el formato ya está listo).

### Experimento

Decodifica la carga de un QR (es base64url), cambia el asiento, vuelve a codificarla con la firma original e intenta validarla: `FIRMA_INVALIDA`. Luego valida dos veces el original: la segunda dice `ENTRADA_YA_USADA`. Son dos mecanismos distintos para dos amenazas distintas.

**Para profundizar:** RFC 8032; Shostack (2014), cap. 3.

## 7. Precios dinámicos

### El problema

Las reglas se combinan. Una regla de −30 % y otra de −40 % no son peligrosas por separado; juntas dan −58 %. Con cinco reglas, nadie puede prever a mano todas las combinaciones. Y un error de configuración se convierte en dinero perdido en segundos.

### Diseño defensivo: tres cercas, una dentro de otra

```
precio = base × Π(1 + ajuste)        ← lo que piden las reglas
         acotado por el tope          ← cerca 1: el descuento total no pasa de 50 %
         acotado por piso y techo     ← cerca 2: límites absolutos por sede
         redondeado a S/ 0,50
         validado > 0                 ← cerca 3: si todo lo anterior fallara, no se vende
```

Además, la cerca se revisa **al publicar**, no al vender: se calcula el peor caso posible (piso con el mayor descuento de tipo de entrada) y, si diera cero, la versión no se puede publicar. Es mejor impedir una configuración mala que detectarla en plena venta.

### Por qué las reglas se multiplican

`18,00 × 0,70 × 1,15` da lo mismo en cualquier orden: la multiplicación es conmutativa. Si los ajustes se sumaran o se aplicaran "uno sobre el resultado del otro con redondeos intermedios", el orden de las reglas cambiaría el precio y habría que explicarle a gerencia por qué. Redondear **una sola vez, al final**, es lo que hace el cálculo predecible.

### Probar lo que no se puede enumerar

No puedes escribir un ejemplo por cada combinación de reglas. Sí puedes enunciar lo que **siempre** debe cumplirse ("el precio nunca sale de piso y techo", "añadir un descuento nunca sube el precio") y dejar que una herramienta genere miles de casos buscando un contraejemplo: son las **pruebas basadas en propiedades**. Y para saber si tus pruebas sirven, las **pruebas de mutación** cambian tu código (un `<` por `<=`, un `+` por `−`) y miran si alguna prueba se da cuenta. Un mutante que sobrevive es un error que tus pruebas no detectarían.

### Dos controles que no son técnicos

- **Simular antes de publicar:** ver el efecto sobre las funciones reales de la semana.
- **Dos personas para cambios grandes:** quien propone no aprueba (separación de funciones). Protege contra el error y contra el fraude con el mismo mecanismo.

### Cuándo se fija el precio

Se calcula al consultar (puede cambiar con la ocupación) y se **congela al apartar**. Si no se congelara, el precio podría subir entre "elegí mis asientos" y "pagué"; legalmente y comercialmente inaceptable.

### Experimento

Ejecuta `mutmut` sobre `precios/dominio.py` con solo las pruebas de ejemplo: verás mutantes vivos en los bordes (`<` frente a `<=` en el tope). Añade las pruebas de propiedades y vuelve a correr.

**Para profundizar:** Claessen y Hughes (2000); Jia y Harman (2011); Talluri y van Ryzin (2004).

## 8. Pronóstico

### El problema

Predecir cuánta gente irá a cada función. Lo difícil no es entrenar un modelo; es **saber si sirve**.

### Tres trampas

**Sin línea base, ningún número significa nada.** "MAPE de 18 %" no dice si el modelo es bueno. Hay que compararlo con lo más simple que podría funcionar: el promedio de las últimas 4 semanas para la misma sede, día y franja. Si el modelo no le gana, no aporta.

**Fuga de datos.** Si repartes los datos al azar entre entrenamiento y prueba, el modelo entrena con el sábado 20 y se evalúa con el viernes 19: está "prediciendo" el pasado conociendo el futuro. El error sale bajísimo y es mentira. En series de tiempo la validación debe respetar el orden: entrenar con todo lo anterior a una fecha y evaluar con lo posterior, y repetir avanzando la fecha (origen móvil).

**La métrica puede engañar.** El MAPE divide por el valor real: en una función con 2 espectadores, equivocarse por 2 es un error del 100 %. Unas pocas funciones vacías dominan el promedio. Por eso se calcula sobre funciones con al menos 5 entradas y se acompaña del WAPE (error total sobre total real), que pondera por volumen.

### Una advertencia honesta

Los datos son sintéticos: los generó una fórmula. Un modelo flexible **redescubrirá esa fórmula** y ganará a la línea base casi por construcción. Esto demuestra que el método de evaluación está bien montado, no que el modelo sería útil en un cine real. Dilo así en tu informe: reconocer el límite de una evidencia vale más que exagerarla.

### Cómo se conecta con el resto

El pronóstico alimenta las reglas de precio (`ocupacion_esperada`) y el panel. Si la corrida falla, nada se rompe: las reglas que dependen de él simplemente no aplican. Un componente de IA que puede fallar sin tumbar la venta es un buen diseño.

### Experimento

Cambia la validación temporal por una partición aleatoria y compara el MAPE: baja. Ese "progreso" es exactamente la fuga de datos.

**Para profundizar:** Hyndman y Athanasopoulos (2021), caps. 5 y 7.
