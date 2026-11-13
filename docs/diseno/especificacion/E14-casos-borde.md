# E14 · Casos borde

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora, estudiante
> Cumple el punto 3 de la sección 14.2 de los requerimientos. Cada caso dice **qué pasa exactamente**; la IA verificadora debe convertir cada uno en al menos una prueba ([V02](../verificacion/V02-criterios-de-aceptacion.md) indica cuál criterio lo cubre).

## 1. Los ocho casos que exigen los requerimientos

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| **CB-01** | Dos clientes eligen el mismo asiento a la vez (o 1 000 a la vez) | Apartar es una transacción que bloquea la fila del asiento con `FOR UPDATE SKIP LOCKED`. La primera transacción lo obtiene; las demás lo ven bloqueado o ya `apartado` y responden `ASIENTO_NO_DISPONIBLE` de inmediato, sin esperar. Gana exactamente una. Defensas adicionales: `UPDATE … WHERE estado = 'libre'` y el índice único `entrada_viva_uq` | E09 §4.1, E06 §5, §8 | RNF-FIA-01, RN-09 |
| **CB-02** | El servidor cae después de cobrar y antes de registrar el cobro | La intención quedó guardada antes de llamar a la pasarela (`intento_pago` `en_proceso`). El resultado llega por otro camino: el aviso firmado de la pasarela (que reintenta) o el trabajo `conciliar_pagos`, que consulta a la pasarela por la clave de idempotencia. Ambos llaman a la misma función idempotente: la compra pasa a `cobrada` y luego a `completada`, o a `reembolsando` → `reembolsada` si los asientos ya no están. Máximo 5 min | E09 §5.2, §5.5, §5.7 | RF-CLI-08, RNF-FIA-02, 06 |
| **CB-03** | La pasarela no responde | (a) Tiempo límite de 10 s con hasta 2 reintentos **con la misma clave** (no duplica el cargo). (b) Si sigue sin respuesta: `202` "confirmando tu pago"; la conciliación lo resuelve. (c) Tras 5 fallas seguidas se abre el cortacircuitos: los siguientes pagos reciben `PASARELA_NO_DISPONIBLE` al instante, con mensaje claro, y **el apartado se conserva**. (d) A los 30 s se prueba una llamada | E09 §5.4 | RF-SIS-03 |
| **CB-04** | La misma entrada aparece en dos puertas sin internet | Cada lector verifica la firma y su manifiesto; ninguno puede saber lo que pasó en la otra puerta, así que **ambos aceptan** (RN-39). Al sincronizar, el servidor registra la primera como ingreso normal y la segunda con `conflicto = 'duplicada'` apuntando a la primera. Ambas cuentan en el aforo (entraron dos personas). El supervisor ve el conflicto. En la **misma** puerta, el registro local rechaza la segunda lectura | E09 §10.2, §10.3 | RF-ING-01, 02, RN-39 |
| **CB-05** | Las reglas de precio combinadas bajan de cero (o a cero) | Imposible por construcción: cada `ajuste_pct` debe ser > −100; el factor combinado no baja de `1 − tope` (50 %); el resultado no baja del piso (≥ S/ 0,50); y al publicar se verifica que el piso con el mayor descuento de tipo de entrada, ya redondeado, sea > 0. Si aun así un cálculo diera ≤ 0, el motor lanza `PRECIO_INVALIDO` y **no se vende** ese asiento | E09 §2.3, §2.5 | RF-GER-03, 04, RN-14 |
| **CB-06** | Se cancela una función con reventas publicadas | Las ofertas `publicada` pasan a `retirada` (motivo `funcion_cancelada`). La entrada `en_reventa` recorre `en_reventa → vigente → anulada` y su dueño (el vendedor) recibe la opción de reembolso o cambio. Si un comprador estaba pagando esa oferta, al aprobarse su pago la emisión encuentra la oferta no disponible y se le reembolsa el total | E09 §8, §11.3 | RF-OPE-02, RN-29, RN-33 |
| **CB-07** | El apartado vence mientras se procesa el pago | Si el cobro se envió antes del vencimiento, la liberación se congela hasta `pago_gracia_seg` (120 s) después del vencimiento. Si el resultado llega dentro de la gracia y es aprobado: compra `completada`. Si la gracia se agota: los asientos se liberan, la compra sigue `iniciada` hasta conocer el resultado; si resulta aprobado → `cobrada` → `reembolsando` → `reembolsada`; si resulta rechazado → `expirada`. El cliente no puede extender nada. No se puede **iniciar** un pago con el apartado vencido (`APARTADO_VENCIDO`) | E09 §4.3, §5.1 a §5.3, S-11 | RN-12, RN-23 |
| **CB-08** | Un cajero quiere vender en taquilla el asiento que alguien está pagando en la web | Web y taquilla usan la misma tabla y la misma operación de apartar. El cajero ve el asiento `apartado` en su mapa (en ≤ 2 s) y, si lo intenta, recibe `ASIENTO_NO_DISPONIBLE`. No existe ninguna función para forzarlo. Si el pago web falla o vence, el asiento vuelve a `libre` y cualquiera puede tomarlo | E09 §4.1 | RF-TAQ-01, RNF-FIA-01 |

## 2. Asientos y apartados

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-09 | El cliente pide 3 asientos y 1 ya no está libre | Todo o nada: no se aparta ninguno; la respuesta lista cuál falló | E09 §4.1 | RF-CLI-05 |
| CB-10 | Dos selecciones se solapan en distinto orden (A pide F-1 y F-2; B pide F-2 y F-1) | Los bloqueos se toman en orden de `asiento_id`; con `SKIP LOCKED` nadie espera a nadie: no hay interbloqueo. Puede ganar uno o ninguno, nunca ambos | E09 §4.1 | RNF-FIA-01 |
| CB-11 | El cliente con un apartado activo intenta otro en la misma función | `APARTADO_ACTIVO_EXISTENTE` (índice único parcial). Debe cancelar el primero. En **otra** función sí puede | E06 §5 | RN-12 |
| CB-12 | El `worker` está caído y hay apartados vencidos | Los asientos siguen `apartado` hasta que el `worker` vuelve (reinicio automático) y los libera en su primer ciclo. No hay doble venta; hay asientos retenidos de más por un tiempo. No se puede pagar un apartado vencido | E09 §4.3, §5.1 | RF-CLI-05, RNF-FIA-07 |
| CB-13 | La selección deja un asiento aislado y **no existe** otro bloque libre donde quepa el grupo | Se permite (excepción de RN-11, S-13) | E09 §3.1 | RN-11 |
| CB-14 | Alguien intenta comprar un espacio de silla de ruedas con tarifa adulto, o la butaca de acompañante sola | `ASIENTO_RESTRINGIDO` | E09 §3, S-14 | RN-08 |
| CB-15 | El cliente manipula la petición para enviar un precio o un estado | Los modelos de entrada no tienen esos campos; un campo desconocido produce `VALIDACION` | E10 §9 | RF-GER-07 |
| CB-16 | El precio cambia entre que el cliente ve la función y aparta | Vale el precio calculado **al apartar**; la respuesta del apartado lo muestra antes de pagar. Desde ahí queda fijo | E09 §2.7 | RN-16, RF-GER-07 |
| CB-17 | Entra en vigencia una versión nueva de precios mientras hay apartados activos | Los apartados existentes conservan su precio (`apartado_asiento`); los nuevos usan la versión nueva | E09 §2.7 | RN-16 |
| CB-18 | Un evento en vivo se pierde o llega desordenado | Cada cambio lleva la `version` del asiento; el cliente ignora versiones viejas, pide la instantánea al reconectar y cada 30 s. Si muestra libre un asiento que no lo está, el servidor responde `ASIENTO_NO_DISPONIBLE` | E08 §3.3 | RNF-REN-03 |
| CB-19 | La web cierra la venta justo al inicio; la taquilla a los 20 min | La condición se evalúa con el reloj del servidor al apartar: web `ahora < inicia_en`; taquilla `ahora ≤ inicia_en + 20 min`. Un apartado creado antes del cierre puede pagarse hasta que venza | E05 §2.4 | RN-06 |

## 3. Pagos, reembolsos y conciliación

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-20 | El cliente pulsa "Pagar" dos veces, recarga la página o su red reintenta | La misma `Idempotency-Key` devuelve el mismo resultado; el índice único `(compra_id, clave_idempotencia)` impide un segundo intento, y la pasarela recibe siempre la misma clave (`intento_pago.id`) | E09 §5.1, E03 §7.5 | RF-SIS-01, RN-24 |
| CB-21 | Dos pestañas pagan la misma compra con claves distintas a la vez | El índice único parcial permite un solo intento `en_proceso` por compra: la segunda recibe `ESTADO_INVALIDO` | E06 §7 | RN-24 |
| CB-22 | El aviso de la pasarela llega antes que la respuesta, llega repetido, o no llega | Antes: lo procesa el aviso y la respuesta encuentra el intento ya resuelto (no hace nada). Repetido: `webhook_pasarela` lo descarta por `evento_id`. Nunca: lo resuelve la respuesta o la conciliación | E09 §5.2, §5.5, §5.7 | RF-SIS-02, RNF-FIA-06 |
| CB-23 | Llega un aviso falso, alterado o antiguo | Firma HMAC inválida o marca de tiempo fuera de ± 300 s → `401 FIRMA_INVALIDA`; no cambia nada; se cuenta en una métrica con alerta | E08 §5.3 | RF-SIS-02 |
| CB-24 | La pasarela tiene un cargo aprobado que el sistema no conoce | La conciliación lo detecta (cada minuto para los últimos 15 min y en la conciliación diaria), crea una diferencia `pago_sin_compra`, avisa a finanzas y **reembolsa automáticamente el monto total** (no hay compra a la que entregarle entradas). Al completarse el reembolso, la diferencia queda `resuelta` | E09 §5.7.1 | RF-FIN-01, RNF-FIA-06 |
| CB-25 | El reembolso falla en la pasarela, o el servidor cae a mitad del reembolso | El reembolso es una entidad con reintentos y espera exponencial; lleva clave de idempotencia (no se devuelve dos veces). Si el proceso cayó con el reembolso `en_proceso`, se consulta a la pasarela por la clave. Tras 10 fallas: `requiere_revision` y aviso a finanzas | E09 §5.8 | RF-CLI-08 |
| CB-26 | Pago rechazado tres veces seguidas | La compra pasa a `fallida`, se liberan los asientos y la cuenta queda con los pagos bloqueados 30 min (regla R2) | E09 §5.2, §13 | RF-ADM-04, S-10 |
| CB-27 | Boleta por más de S/ 700 sin DNI; factura con RUC inválido; Yape por más de S/ 2 000 | `DOCUMENTO_REQUERIDO`; `VALIDACION`; `MONTO_EXCEDE_LIMITE` (se ofrece pagar con tarjeta) | E07 §6 | RN-22, RN-25 |
| CB-28 | El proveedor de comprobantes está caído cuando se completa la compra | La compra **no** espera al comprobante: queda `completada` con sus entradas. El comprobante se reintenta por la bandeja de salida hasta emitirse | E09 §17.1 | RF-CLI-10 |
| CB-29 | El cliente cancela a exactamente 2 h de la función; o cuando una entrada ya se usó o está en reventa | En el límite exacto se acepta (`ahora ≤ inicia_en − 120 min`); un segundo después, `FUERA_DE_PLAZO`. Con una entrada `en_reventa`: `ESTADO_INVALIDO` (debe retirar la oferta). Solo se reembolsan las entradas `vigente` | E09 §7 | RN-27, RN-28 |
| CB-30 | Reembolso de una compra pagada en efectivo | Queda `pendiente_en_taquilla`; un cajero con turno abierto lo paga y se registra como salida de caja | E09 §5.8 | RN-27 |
| CB-31 | En taquilla, el pago con Yape o tarjeta queda sin respuesta | Igual que en la web: `202`; el cajero ve "confirmando"; no entrega entradas hasta que la compra esté `completada` | E09 §5.1 | RF-TAQ-02 |

## 4. Fila y preventa

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-32 | Miles llegan antes de la hora de apertura | Quedan en la sala previa sin orden. Al abrir, se extraen al azar y reciben los primeros números. Llegar antes no da ventaja (ni llegar con un programa que recarga) | E09 §6.3 | RN-40 |
| CB-33 | El cliente recarga la página, abre otra pestaña u otro dispositivo | Un turno por cuenta: recibe siempre el mismo número | E09 §6.2 | RN-41 |
| CB-34 | El pase vence sin que el cliente aparte | Pierde el pase; al pedir turno recibe un número nuevo al final | E09 §6.2 | RN-41 |
| CB-35 | Alguien llama directamente al mapa o a apartar sin pase | `PASE_REQUERIDO`. El pase se verifica en el servidor en el mapa, al apartar, al comprar una reventa y al suscribirse a los eventos de la función | E09 §6.6 | RNF-ESP-05 |
| CB-36 | No quedan asientos libres pero hay apartados sin pagar | La admisión se pausa (`en_pausa`). Si se libera un asiento, se reanuda; si todo se vende, la fila pasa a `agotada` y todos lo ven en ≤ 10 s | E09 §6.5 | RN-42, RNF-ESP-04 |
| CB-37 | Redis no responde durante una preventa | Falla cerrada: las rutas de la fila y la verificación del pase responden `503` con `Retry-After`; la aplicación reintenta sola. Nadie entra sin pase. Las compras ya en curso con apartado siguen (el pago no depende de Redis) | E09 §6.6 | RNF-ESP-05, RNF-FIA-03 |
| CB-38 | La gerencia cambia el ritmo de admisión en plena preventa | El `worker` lee el ritmo en cada ciclo: aplica en ≤ 2 s, sin reiniciar nada | E09 §6.4 | RNF-ESP-02 |
| CB-39 | Un cliente compra 4 entradas en preventa y vuelve por 4 más (límite 6) | La segunda vez `LIMITE_ASIENTOS` con `disponibles = 2`. Cuentan sus entradas vivas y su apartado activo | E09 §3 | RN-10 |
| CB-40 | Llegan 20 000 personas en un minuto | Unirse es una operación corta en Redis; el estado de la fila se sirve desde la micro-caché de `proxy`; como mucho 2 000 pasan a comprar. Ante `429` o `503`, la aplicación reintenta con espera y sigue mostrando la sala de espera: nadie ve un error | E09 §6, E11 §2.2 | RNF-REN-06 |

## 5. Entradas, ingreso y aforo

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-41 | Una captura del QR se reenvía a otra persona | Con red: el primero entra; el segundo recibe "ya usada". Sin red en la misma puerta: lo rechaza el registro local. Sin red en dos puertas: CB-04 | E09 §10 | RF-CLI-09 |
| CB-42 | El lector no tiene red y la entrada se emitió después de su última descarga | La firma es válida y la emisión (`m`) es posterior al manifiesto: se acepta y se revisa al sincronizar | E09 §10.2 | RN-39 |
| CB-43 | La entrada fue anulada (reembolso o reventa) después de la última descarga del lector | El lector la acepta (no puede saberlo). Al sincronizar queda `conflicto = 'entrada_no_vigente'`. Mitigación: con red, el manifiesto se refresca cada 30 s | E09 §10.3 | RN-39 |
| CB-44 | El reloj del lector está desfasado | Sin red, la ventana de ingreso usa el reloj local (riesgo aceptado; el lector muestra su hora en pantalla y avisa si difiere más de 2 min de la del servidor cuando hay red). El servidor guarda su propia hora de recepción y el reloj lógico híbrido | E09 §10.2 | RF-ING-02 |
| CB-45 | La sincronización se corta a la mitad y se reenvía | Cada validación lleva un `id` generado por el lector: lo ya registrado responde `ya_registrada` y no cambia el aforo | E09 §10.3 | RF-ING-02 |
| CB-46 | Entrada de otra función, de otra sede o de otro día | `OTRA_FUNCION` (indica sala y hora correctas), `OTRA_SEDE`, `FUERA_DE_HORARIO` | E09 §10 | RF-ING-01 |
| CB-47 | Reingreso sin salida registrada; salida de alguien que no ingresó | `SIN_SALIDA_REGISTRADA`; `ENTRADA_NO_INGRESADA` | E09 §10.1 | RF-ING-04, RN-37 |
| CB-48 | Tarifa reducida sin documento en la puerta | El lector exige confirmar la verificación. Sin documento: no entra, o paga la diferencia en taquilla (regularización: la entrada pasa a tarifa adulto) | E07 §6, E12 §8 | RN-17, RF-ING-05 |
| CB-49 | Un lector tiene validaciones sin sincronizar | El supervisor ve `conteo_completo = false` y qué lector falta | E09 §10.4 | RF-SUP-02 |
| CB-50 | El cliente no tiene internet en la puerta | La entrada y su `token_qr` están guardados en su dispositivo; el QR se dibuja sin red | E12 §7 | RF-CLI-12 |

## 6. Reventa

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-51 | Dos compradores eligen la misma oferta a la vez | La reserva es un `UPDATE` condicional: uno la obtiene; el otro recibe `OFERTA_NO_DISPONIBLE` | E09 §11.2 | RN-34 |
| CB-52 | El vendedor retira la oferta mientras un comprador la está pagando | Con reserva vigente no se puede retirar (`OFERTA_NO_DISPONIBLE`) | E09 §11.4 | RN-33 |
| CB-53 | El vendedor intenta entrar con su QR mientras la oferta está publicada, o después de venderla | Publicada: `ENTRADA_EN_REVENTA`. Vendida: `ENTRADA_ANULADA`. Solo sirve la entrada nueva del comprador | E09 §10, §11 | RN-33, RN-34 |
| CB-54 | La función inicia con la oferta aún publicada | La oferta pasa a `expirada` y la entrada vuelve a `vigente`: el vendedor puede ingresar | E09 §11.4 | RN-33 |
| CB-55 | Intentan revender una cortesía, una tarifa reducida o por más de lo pagado | `NO_REVENDIBLE` con el motivo | E09 §11.1 | RN-20, RN-31, RN-32 |
| CB-56 | El vendedor pagó su compra original en efectivo | Su neto queda `pendiente_en_taquilla` | E09 §11.3 | RN-34 |

## 7. Catálogo, cancelaciones y reglas de negocio

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-57 | Se crea una función que se cruza con otra o con su limpieza; o dos operadores crean a la vez funciones que se solapan | La restricción de exclusión `funcion_sin_cruce` lo impide en la base aunque las dos peticiones pasen la validación del servicio: una recibe `FUNCION_SE_CRUZA` | E06 §3 | RN-02 |
| CB-58 | Función 3D en una sala sin equipo 3D | `SALA_SIN_3D` (servicio y disparador) | E06 §3 | RN-03 |
| CB-59 | Se cancela una función con pagos en curso | Cuando el pago se aprueba, la emisión ve la función `cancelada` y la compra pasa a `reembolsando` | E09 §5.3, §8 | RF-OPE-02 |
| CB-60 | El comprador no elige en 48 h; o elige cambio y los asientos ya no están | Reembolso automático; `ASIENTO_NO_DISPONIBLE` y puede elegir otros o reembolso | E09 §8 | RN-29 |
| CB-61 | El proceso de cancelación masiva se interrumpe a la mitad | El evento `funcion.cancelada` se vuelve a entregar; cada paso es idempotente (`opcion_cancelacion` única por compra y función; reembolsos con clave) | E09 §8, E03 §7.2 | RF-OPE-02 |
| CB-62 | Una función cruza la medianoche; la regla de precio es "sábado" | El día y la hora de una regla se evalúan sobre `inicia_en` en hora de Lima. Una función que inicia el sábado a las 23:00 es de sábado | E09 §2.2 | RF-GER-02 |

## 8. Control interno, cuentas y seguridad

| ID | Situación | Cómo lo resuelve el diseño | Especificado en | Req. |
|---|---|---|---|---|
| CB-63 | Un gerente intenta aprobar su propia solicitud; dos gerentes resuelven la misma a la vez | `AUTOAPROBACION_PROHIBIDA` (servicio y restricción en la base). El segundo recibe `ESTADO_INVALIDO` (`UPDATE … WHERE estado = 'pendiente'`) | E10 §5 | RF-GER-08 |
| CB-64 | Cortesías que superan el cupo sumando varias operaciones; supervisor que pide cortesías de otra sede | `CUPO_CORTESIA_EXCEDIDO` (cuenta emitidas y pendientes); `SIN_PERMISO` | E09 §16 | RN-20, RN-47 |
| CB-65 | Cierre de caja con diferencia y sin motivo; cierre con un apartado activo | `VALIDACION`; `ESTADO_INVALIDO` | E09 §17.2 | RN-46 |
| CB-66 | Un usuario de personal cambia de rol o de sede con la sesión abierta | Sus sesiones se revocan en el mismo cambio; debe ingresar de nuevo | E10 §2.3 | RF-ADM-01 |
| CB-67 | Fuerza bruta del código de acceso; reutilización de un código; averiguar si un correo tiene cuenta | 5 intentos por código y bloqueo de 15 min; un solo uso; respuesta `202` idéntica exista o no la cuenta | E10 §2.1 | RF-ADM-04 |
| CB-68 | Alguien con acceso a la base modifica o borra un registro de auditoría | El usuario de la aplicación no puede (`UPDATE` y `DELETE` revocados y disparador). Si lo hace un administrador de la base, `verificar_cadena()` devuelve el primer registro alterado; borrar el final se detecta con el ancla diaria enviada por correo | E09 §12 | RF-ADM-03 |
| CB-69 | El cliente quiere borrar su cuenta teniendo entradas para una función futura | `CUENTA_CON_ENTRADAS_VIGENTES`. Sin entradas pendientes: se borran sus datos personales y se conservan los comprobantes | E10 §7.2 | RF-CLI-20, RN-45 |
| CB-70 | Cae una réplica `api` con peticiones y conexiones en vivo abiertas | `proxy` deja de enviarle tráfico; las peticiones en curso de esa réplica fallan y la aplicación las reintenta (las de pago, con la misma clave); las conexiones en vivo se reconectan a la otra réplica y piden la instantánea. No se pierde ninguna venta confirmada (`synchronous_commit = on`) | E08 §3.4, E11 §2 | RNF-FIA-07 |
| CB-71 | Un evento de la bandeja de salida se entrega dos veces | Cada suscriptor es idempotente (claves únicas en `notificacion`, `correo_saliente`, `comprobante`, `reembolso`) | E03 §7.2 | RNF-FIA-02 |
| CB-72 | Un usuario de una sede intenta operar sobre otra sede cambiando un identificador en la petición | La sede se toma del recurso en la base, no de la petición: `SIN_PERMISO` | E10 §3 | RF-ADM-01, RN-47 |
