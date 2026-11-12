# A09 · Preguntas de comprobación

> **Tipo:** explicación · **Lector:** estudiante
> Cumple el punto 15 de la sección 14.2 de los requerimientos: **10 preguntas de casos borde con su respuesta esperada**, para verificar que entendiste el diseño. Tapa la respuesta, contesta en voz alta (como en una defensa) y compara. Si tu respuesta difiere, lee la referencia.

## Las 10 preguntas

### 1. Mil personas pulsan "Apartar" sobre la misma butaca en el mismo instante. ¿Cuántas la obtienen, qué reciben las demás y qué pasaría si el código de apartar tuviera un error?

**Respuesta esperada.** Exactamente una. Apartar es una transacción que hace `SELECT … FOR UPDATE SKIP LOCKED` sobre la fila del asiento: PostgreSQL entrega el bloqueo a una sola transacción; las demás, gracias a `SKIP LOCKED`, no esperan: la fila "no aparece" (o ya no está `libre`) y responden `409 ASIENTO_NO_DISPONIBLE` de inmediato. Si el código tuviera un error y dos compras llegaran a emitir entradas, el índice único parcial `entrada_viva_uq` rechazaría la segunda: el invariante vive en la base, no solo en el código.
**Referencia:** E09 §4.1; E15 §6; A03 §1.

### 2. La pasarela aprueba el cargo y, un milisegundo después, el servidor se apaga. El cliente ve un error. ¿Qué ocurre con su dinero?

**Respuesta esperada.** Antes de llamar a la pasarela quedó guardado un `intento_pago` en `en_proceso` (la intención). El resultado llega por otro camino: el aviso firmado de la pasarela (que reintenta) o el trabajo de conciliación, que cada minuto pregunta a la pasarela por los intentos pendientes usando la clave de idempotencia. Cualquiera de los dos ejecuta la misma función idempotente: la compra pasa a `cobrada` y luego a `completada` con sus entradas. Si para entonces los asientos ya se liberaron, pasa a `reembolsando` y se devuelve todo automáticamente. Máximo 5 minutos. Si el cliente reintenta, usa la misma clave y no se cobra de nuevo.
**Referencia:** E09 §5; E15 §2; A03 §2.

### 3. El cliente envía el pago cuando a su apartado le quedan 5 segundos. La pasarela tarda 40 segundos en responder "aprobado". ¿Pierde los asientos?

**Respuesta esperada.** No. Como el cobro se envió antes del vencimiento, el trabajo que libera apartados lo salta mientras haya un intento `en_proceso`, hasta 120 s después del vencimiento (`pago_gracia_seg`). La aprobación llega dentro de la gracia y la compra se completa. Si la pasarela tardara más de 120 s, los asientos se liberarían, la compra seguiría `iniciada` hasta conocer el resultado y, al llegar la aprobación, terminaría `reembolsada`. El cliente no puede extender el apartado por su cuenta (RN-12): la gracia solo protege un pago ya en vuelo. Tampoco se puede **iniciar** un pago con el apartado vencido.
**Referencia:** E14 CB-07; E09 §4.3; S-11.

### 4. Se cae internet en una sede. Una persona entra por la puerta A con su QR y le reenvía una captura a un amigo, que entra por la puerta B. ¿Qué hace cada lector y qué queda registrado?

**Respuesta esperada.** Ambos lectores verifican la firma con la llave pública local, encuentran la entrada `vigente` en su manifiesto y no la tienen en su registro local: **ambos aceptan**, porque ninguno puede saber lo que pasó en la otra puerta (RN-39). Al volver la red, cada uno sincroniza: el servidor registra la primera como ingreso normal (la entrada pasa a `usada`) y la segunda con `conflicto = 'duplicada'`, apuntando a la primera. El aforo sube 2, porque entraron dos personas. El supervisor ve el conflicto. Si el amigo hubiera ido a la **misma** puerta A, el registro local lo habría rechazado. No se puede evitar sin comunicación; solo detectar.
**Referencia:** E09 §10; E15 §4; A03 §5.

### 5. Gerencia configura tres reglas de descuento de −40 % cada una, que aplican a la misma función. ¿Cuánto cuesta una entrada de S/ 18? ¿Puede el precio llegar a cero?

**Respuesta esperada.** Los factores se multiplican: 0,6³ = 0,216, es decir, −78 %. El tope de descuento (50 %) limita el factor a 0,5 → S/ 9,00. Luego se acota entre piso y techo (piso 9,00: no cambia) y se redondea a S/ 0,50. No puede llegar a cero: cada ajuste debe ser mayor que −100 %, el factor no baja del tope, el resultado no baja del piso (mínimo S/ 0,50) y, al publicar, se verificó que el piso con el mayor descuento por tipo de entrada, ya redondeado, sea mayor que cero. Si aun así un cálculo diera ≤ 0, el motor rechaza con `PRECIO_INVALIDO` y ese asiento no se vende.
**Referencia:** E09 §2.3, §2.5; E14 CB-05.

### 6. Operaciones cancela una función. Ana tiene una entrada publicada en reventa y Beto está pagando esa oferta en ese momento. ¿Qué le pasa a cada uno?

**Respuesta esperada.** La función queda `cancelada` de inmediato. En segundo plano: la oferta de Ana pasa a `retirada`; su entrada recorre `en_reventa → vigente → anulada`; Ana (que sigue siendo la dueña) recibe la opción de reembolso o cambio, con 48 h para elegir. El pago de Beto sigue su curso: si se aprueba, la emisión encuentra que la oferta ya no está `publicada` y la función está cancelada, así que su compra pasa a `reembolsando` y se le devuelve el total; si se rechaza, su compra termina `fallida` o `expirada`. Nadie queda con un cobro sin entrada ni reembolso.
**Referencia:** E09 §8, §11.3; E14 CB-06; E15 §7.

### 7. Un cajero quiere vender en taquilla la butaca que un cliente web está pagando. ¿Puede? ¿Y si el cliente web no termina de pagar?

**Respuesta esperada.** No puede. Web y taquilla usan el mismo inventario y la misma operación de apartar: el cajero ve la butaca `apartado` en su mapa (se actualiza en ≤ 2 s) y, si lo intenta, recibe `ASIENTO_NO_DISPONIBLE`. No existe ninguna función para forzarlo, ni siquiera para un supervisor. Si el cliente web no paga, a los 8 min el apartado vence, la butaca vuelve a `libre` (en ≤ 10 s) y el cajero puede venderla.
**Referencia:** E14 CB-08; E09 §4.

### 8. Durante una preventa, alguien descubre la dirección de la API del mapa y la llama directamente, sin pasar por la fila. ¿Qué obtiene? ¿Y si Redis se cae en ese momento?

**Respuesta esperada.** Obtiene `403 PASE_REQUERIDO`. El pase no es algo que el navegador "recuerda": es un registro en el servidor (Redis) atado a la cuenta, y se verifica en el mapa, la sugerencia, apartar, comprar una reventa y los eventos en vivo de la función. Si Redis se cae durante una preventa, el sistema **falla cerrado**: responde `503` con `Retry-After` y no deja pasar a nadie, porque dejar pasar a todos sería saltarse la fila y volver al colapso. Las compras que ya tenían apartado siguen (el pago no depende de Redis). Fuera de preventa, el ámbito `general` falla abierto.
**Referencia:** E09 §6.6; E14 CB-35, CB-37.

### 9. Llega al servidor un aviso de "cargo aprobado" perfectamente formado para una compra que está `iniciada`, pero lo envió un atacante. ¿Qué pasa? ¿Y si el atacante captura un aviso verdadero y lo reenvía al día siguiente?

**Respuesta esperada.** El aviso lleva una firma `HMAC-SHA-256` calculada con un secreto que solo conocen la pasarela y el servidor, sobre la marca de tiempo y el cuerpo exacto. El atacante no puede calcularla: el servidor responde `401 FIRMA_INVALIDA`, no cambia nada y sube una métrica con alerta. El aviso verdadero reenviado al día siguiente falla por la ventana de tiempo (más de 300 s); y si lo reenviara dentro de la ventana, se descarta porque su identificador ya está en `webhook_pasarela`. La firma se compara en tiempo constante. Además, aun con un aviso válido, lo que se cobra y se entrega sale de la base, no del contenido del aviso.
**Referencia:** E08 §5.3; E09 §5.5; A05 AM-03, AM-05.

### 10. Un gerente quiere bajar el precio base de S/ 18 a S/ 5 "por una promoción". Describe todo lo que el sistema hace para que eso no ocurra por error ni por fraude.

**Respuesta esperada.** (1) Los precios no se editan en vivo: se crea un **borrador** de una versión. (2) Al guardar, se valida: S/ 5 es menor que el piso (S/ 9) → `PRECIO_INVALIDO`; tendría que bajar también el piso. (3) Puede **simular** el efecto sobre las funciones de la semana antes de publicar. (4) Al publicar, el cambio es de −72 % (> 30 %): la versión queda `pendiente_aprobacion` y no rige. (5) Solo **otro** gerente puede aprobarla: el mismo recibe `AUTOAPROBACION_PROHIBIDA`, y además hay una restricción en la base. (6) La solicitud, la aprobación o el rechazo quedan en la auditoría encadenada, que no se puede alterar sin que se note. (7) Los apartados ya hechos conservan su precio. Dos controles son técnicos (validación, piso) y dos organizativos (simulación, segundo gerente).
**Referencia:** E09 §2.5, §2.6; E13 CU-07; A03 §7.

## Cinco preguntas adicionales

### 11. ¿Por qué quienes llegan a la fila antes de la apertura se ordenan al azar y no por orden de llegada?

**Respuesta esperada.** Porque el orden de llegada antes de abrir premia a quien tiene un programa que recarga la página en el último milisegundo, no a quien tiene más ganas de ver la película. El sorteo elimina el incentivo de atacar el instante de apertura (y la avalancha de peticiones que eso produce). Después de abrir, el orden es estricto por llegada (RN-40).
**Referencia:** A03 §3; E09 §6.3.

### 12. El `worker` estuvo caído 10 minutos. Enumera qué dejó de ocurrir y qué siguió funcionando.

**Respuesta esperada.** Dejó de ocurrir: liberación de apartados vencidos, admisión de la fila, envío de correos y comprobantes, conciliación, reembolsos, avance de estados por tiempo. Siguió funcionando: apartar, pagar y recibir entradas (la emisión se hace en la petición), validar en puerta, ver la cartelera. Nada se perdió: los eventos estaban en la bandeja de salida y los trabajos son idempotentes; al volver, se pone al día. Efecto visible: asientos retenidos de más y nadie admitido por la fila durante esos minutos. Por eso hay una alerta `WorkerDetenido`.
**Referencia:** E14 CB-12; E03 §9; E11 §6.5.

### 13. Un cliente pide borrar su cuenta. ¿Qué se borra, qué se conserva y por qué no se puede si tiene una entrada para el sábado?

**Respuesta esperada.** Se borran correo, nombre, documento y teléfono de la cuenta, sus sesiones, llaves de acceso, códigos y notificaciones, y los datos del receptor en sus compras. Se conservan los comprobantes (obligación tributaria), los consentimientos (prueba), los reclamos (plazo legal) y las compras y entradas sin datos personales. Con una entrada vigente para una función futura se rechaza (`CUENTA_CON_ENTRADAS_VIGENTES`): borrar la cuenta lo dejaría sin forma de recuperar su entrada o su reembolso.
**Referencia:** E10 §7.2; A06 §1.

### 14. Si los eventos en vivo pueden perderse, ¿por qué el mapa de asientos no termina mostrando información falsa para siempre?

**Respuesta esperada.** Porque los eventos son avisos y la verdad es la instantánea: el cliente la pide al conectar, al reconectar y cada 30 s; cada cambio trae la `version` del asiento y se ignoran las versiones viejas; y si el servidor descarta mensajes de una conexión lenta, envía `resincronizar`. Y aunque el mapa estuviera desactualizado, el servidor rechaza cualquier intento sobre un asiento que no está libre.
**Referencia:** E08 §3.3; A03 §4.

### 15. La prueba de carga no pasa: apartar tiene p95 de 900 ms. Antes de tocar el código, ¿qué cuatro cosas revisas?

**Respuesta esperada.** (1) La CPU del generador de carga: si está al 100 %, se está midiendo al generador. (2) La tasa de aciertos de la micro-caché: si las lecturas públicas llegan a Python, se comen la CPU. (3) Si hay llamadas externas dentro de una transacción (grupo de conexiones agotado, esperas por bloqueo en `pg_stat_activity`). (4) La CPU por contenedor: si `api` está al 100 % y la base ociosa, el límite es Python y no la base. Solo después se optimiza, empezando por el recurso que realmente se agotó.
**Referencia:** A04 §5, §7.
