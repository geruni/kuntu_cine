# E13 · Casos de uso

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora, estudiante
> Cumple el punto 4 de la sección 14.2 de los requerimientos: diagrama, especificación completa (formato de Cockburn) de los casos de mayor riesgo y catálogo del resto.

## 1. Diagrama de casos de uso

```plantuml
@startuml casos_de_uso
left to right direction
actor Cliente
actor Cajero
actor "Personal de ingreso" as Puerta
actor "Supervisor de sede" as Sup
actor Operaciones as Ope
actor "Gerencia comercial" as Ger
actor Finanzas as Fin
actor "Admin TI" as Adm
actor "Pasarela de pagos" as Pas <<sistema>>
actor "Proveedor de comprobantes" as Comp <<sistema>>
actor Reloj as Rel <<tiempo>>

rectangle "Plataforma Kuntur Cines" {
  usecase "CU-01 Comprar entradas por la web" as CU01
  usecase "CU-02 Esperar turno en la fila" as CU02
  usecase "CU-03 Validar el ingreso" as CU03
  usecase "CU-04 Revender una entrada" as CU04
  usecase "CU-05 Cancelar o reprogramar una función" as CU05
  usecase "CU-06 Vender en taquilla" as CU06
  usecase "CU-07 Publicar precios" as CU07
  usecase "CU-08 Apartar asientos" as CU08
  usecase "CU-09 Pagar" as CU09
  usecase "CU-10 Emitir comprobante" as CU10
  usecase "CU-11 Conciliar pagos" as CU11
  usecase "CU-12 Cancelar una compra" as CU12
  usecase "CU-13 Ver aforo en vivo" as CU13
  usecase "CU-14 Emitir cortesías" as CU14
  usecase "CU-15 Aprobar una solicitud" as CU15
  usecase "CU-16 Gestionar personal y roles" as CU16
  usecase "CU-17 Presentar un reclamo" as CU17
  usecase "CU-18 Ejercer derechos sobre sus datos" as CU18
}

Cliente --> CU01
Cliente --> CU04
Cliente --> CU12
Cliente --> CU17
Cliente --> CU18
CU01 ..> CU02 : <<include>>
CU01 ..> CU08 : <<include>>
CU01 ..> CU09 : <<include>>
CU06 ..> CU08 : <<include>>
CU06 ..> CU09 : <<include>>
CU09 ..> CU10 : <<include>>
CU04 ..> CU09 : <<include>>
CU15 ..> CU07 : <<extend>>\n(cambio > 30 %)
CU15 ..> CU14 : <<extend>>\n(más de 20)
Cajero --> CU06
Puerta --> CU03
Sup --> CU03
Sup --> CU13
Sup --> CU14
Ope --> CU05
Ger --> CU07
Ger --> CU14
Ger --> CU15
Fin --> CU11
Adm --> CU16
CU09 --> Pas
CU11 --> Pas
CU10 --> Comp
Rel --> CU11
@enduml
```

## 2. Casos de mayor riesgo (formato completo)

### CU-01 Comprar entradas por la web

| Campo | Contenido |
|---|---|
| **Alcance** | Plataforma Kuntur Cines |
| **Nivel** | Objetivo del usuario |
| **Actor principal** | Cliente |
| **Interesados e intereses** | **Cliente:** comprar fácil, no perder su asiento, no pagar sin recibir entrada. **Finanzas:** un cobro por compra, comprobante en regla. **Gerencia:** precio correcto según las reglas. **TI:** que un pico no tumbe el sistema. **Pasarela:** recibir cada cargo una sola vez |
| **Precondiciones** | El cliente tiene sesión iniciada. La función admite venta web (E05 §2.4) |
| **Garantías mínimas** | Ningún asiento queda vendido a dos personas. Si hubo cobro, la compra termina en `completada` (con entradas) o en `reembolsada`. Todo queda trazado |
| **Garantías de éxito** | La compra queda `completada`; los asientos, `vendido`; las entradas, `vigente` con su QR; se emite el comprobante; el cliente recibe aviso y correo |
| **Disparador** | El cliente elige una función |

**Escenario principal**

1. El cliente elige la función.
2. El sistema le asigna un turno en el ámbito de la función y lo admite (CU-02).
3. El sistema muestra el mapa con el estado de cada asiento y los precios, y lo mantiene actualizado en vivo.
4. El cliente elige sus asientos y pide apartarlos.
5. El sistema verifica las reglas de selección, aparta todos los asientos por 8 min, fija sus precios y muestra el contador.
6. El cliente elige el tipo de cada entrada y el comprobante.
7. El sistema crea la compra con el total.
8. El cliente elige el medio de pago e ingresa sus datos; la pasarela entrega un token.
9. El sistema registra el intento de pago y pide el cargo a la pasarela.
10. La pasarela aprueba el cargo.
11. El sistema registra el cobro, emite las entradas, marca los asientos como vendidos y completa la compra.
12. El sistema muestra las entradas con su QR, emite el comprobante y envía el correo.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 2a | Hay más gente que cupo | El cliente espera en la fila (CU-02) y continúa en 3 al ser admitido |
| 4a | El cliente pide una sugerencia | El sistema propone asientos según su preferencia; el cliente los acepta o elige otros |
| 5a | Algún asiento ya no está libre | No se aparta ninguno (`ASIENTO_NO_DISPONIBLE`); el mapa se actualiza; vuelve a 4 |
| 5b | La selección deja un asiento aislado y hay alternativa | `ASIENTO_AISLADO`; vuelve a 4 |
| 5c | Supera un límite de asientos o ya tiene un apartado en la función | `LIMITE_ASIENTOS` o `APARTADO_ACTIVO_EXISTENTE`; vuelve a 4 |
| 5d | Su pase venció | `PASE_REQUERIDO`; vuelve a 2 |
| 6a | Elige factura | El sistema pide RUC y razón social y los valida |
| 6b | Boleta por más de S/ 700 | El sistema pide el DNI |
| 6–9 | El apartado vence antes de pagar | Los asientos se liberan; la compra queda `expirada`; no hay cobro. Fin |
| 6–8 | El cliente cancela | Se liberan los asientos; la compra queda `expirada`. Fin |
| 9a | La pasarela está caída (cortacircuitos abierto) | `PASARELA_NO_DISPONIBLE` con mensaje claro; el apartado sigue; vuelve a 8 |
| 9b | El cliente reenvía el pago (doble pulsación, recarga) | La misma clave de idempotencia devuelve el mismo resultado; no hay segundo cargo |
| 10a | La pasarela rechaza el cargo y es reintentable | El sistema informa el motivo y los intentos restantes; vuelve a 8 |
| 10b | Rechazo definitivo o tercer rechazo | La compra queda `fallida`; se liberan los asientos. Fin |
| 10c | La pasarela no responde a tiempo | El sistema responde "confirmando tu pago". El resultado llega por el aviso o por la conciliación (≤ 5 min) y el caso continúa en 11 o en 10a/10b |
| 11a | El servidor cae después del cobro | Al reiniciar, el aviso de la pasarela o la conciliación retoman el paso 11 |
| 11b | No se pueden emitir las entradas (los asientos se liberaron al agotarse la gracia; la función se canceló) | La compra pasa a `reembolsando`, se reembolsa el total y termina en `reembolsada`; el cliente es avisado |
| 12a | El proveedor de comprobantes no responde | La compra ya está `completada`; el comprobante se emite cuando el proveedor vuelve |

| Campo | Contenido |
|---|---|
| **Requisitos especiales** | Apartar: p95 < 300 ms. Confirmar: p95 < 1 s sin contar la pasarela. Cambio de asiento visible a otros en ≤ 2 s. ≤ 5 pasos. WCAG 2.1 AA |
| **Tecnología y variaciones de datos** | Pago con Yape (celular + código) o tarjeta, siempre tokenizado en la pasarela |
| **Frecuencia** | Hasta 500 compras por minuto en una preventa |
| **Requerimientos** | RF-CLI-03 a 10, 26 · RF-SIS-01 a 03 · RNF-FIA-01, 02, 06 · RN-09 a RN-16, RN-22 a RN-26 |
| **Especificación** | E09 §3 a §5 · E07 §4 a §6 · E15 §1, §2 |

### CU-02 Esperar turno en la fila

| Campo | Contenido |
|---|---|
| **Alcance / Nivel** | Plataforma Kuntur Cines / Subfunción |
| **Actor principal** | Cliente |
| **Interesados e intereses** | **Cliente:** orden justo, saber cuánto falta. **Gerencia:** que la preventa no se caiga y que nadie se salte la fila. **TI:** nunca más de 2 000 personas comprando a la vez |
| **Precondiciones** | Sesión iniciada. El ámbito existe (`general` o una preventa) |
| **Garantías mínimas** | Nadie ve el mapa ni aparta en una preventa sin pase. El orden entre quienes llegaron después de la apertura es el de llegada. Nunca hay más activos que el cupo |
| **Garantías de éxito** | El cliente recibe un pase de 10 min para elegir asientos |
| **Disparador** | El cliente entra a comprar una función |

**Escenario principal**

1. El cliente pide un turno para el ámbito de la función.
2. El sistema le entrega un número de orden.
3. El cliente ve su posición y la espera estimada, que se actualizan cada pocos segundos.
4. El sistema admite turnos al ritmo configurado mientras haya cupo.
5. Al llegar su número, el sistema le otorga un pase de 10 min.
6. El cliente pasa al mapa de asientos.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 1a | La fila aún no abre | El cliente queda en la sala previa. Al abrir, todos los de la sala previa se ordenan al azar (RN-40) y continúa en 3 |
| 1b | No hay nadie esperando y hay cupo | Admisión inmediata: continúa en 5 sin ver la fila |
| 1c | El cliente ya tenía turno (recarga, otro dispositivo) | Recibe el mismo turno (RN-41) |
| 3a | Las entradas se agotan | El sistema cierra la fila y todos lo ven en ≤ 10 s. Fin |
| 4a | No quedan asientos libres pero hay apartados sin pagar | La admisión se pausa hasta que se liberen o se vendan |
| 4b | La gerencia cambia el ritmo | El nuevo ritmo aplica en ≤ 2 s sin detener nada |
| 5a | El pase vence sin apartar | El cliente vuelve al final de la fila (turno nuevo) |
| *a | El almacén de la fila no responde | En una preventa, el sistema pide reintentar en unos segundos (no deja pasar a nadie) |

| Campo | Contenido |
|---|---|
| **Requisitos especiales** | 20 000 llegadas en 1 min sin errores visibles. Ritmo ± 10 %. Posición actualizada cada ≤ 30 s |
| **Frecuencia** | En cada preventa; en modo invisible, en cada compra |
| **Requerimientos** | RF-CLI-06 · RF-GER-10 · RNF-ESP-01 a 05 · RNF-REN-06 · RN-40 a RN-42 |
| **Especificación** | E09 §6 · E07 §5 · E15 §3 |

### CU-03 Validar el ingreso

| Campo | Contenido |
|---|---|
| **Alcance / Nivel** | Plataforma Kuntur Cines / Objetivo del usuario |
| **Actor principal** | Personal de ingreso |
| **Interesados e intereses** | **Personal de puerta:** decidir en un segundo, con o sin red. **Cliente:** entrar sin demoras; que nadie use su entrada. **Supervisor:** aforo correcto. **Gerencia:** que no entren entradas falsas, revendidas o repetidas |
| **Precondiciones** | El personal inició sesión con segundo factor; el lector está registrado en la sede y eligió las funciones que controla; descargó el manifiesto y las llaves públicas al menos una vez |
| **Garantías mínimas** | Ninguna entrada con firma inválida es aceptada. Toda decisión queda registrada (de inmediato o al sincronizar). Ninguna validación sin conexión se pierde por reenviarla |
| **Garantías de éxito** | La entrada queda `usada`, el aforo sube en 1 y el lector indica si hay que verificar un documento |
| **Disparador** | El personal lee el QR de una entrada |

**Escenario principal (con red)**

1. El personal lee el QR.
2. El lector verifica la firma con su llave pública.
3. El lector envía la validación al servidor.
4. El servidor comprueba sede, función, horario y estado; marca la entrada como usada y actualiza el aforo.
5. El lector muestra "Adelante" con asiento y sala, y los avisos de verificación de documento.
6. El personal verifica el documento si corresponde y deja pasar.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 2a | Firma inválida o QR ilegible | Rechazo; queda registrado |
| 3a | No hay red o el servidor tarda más de 700 ms | El lector decide con su manifiesto y su registro local, acepta o rechaza, y guarda la validación como pendiente |
| 3a1 | La entrada no figura en el manifiesto pero se emitió después de la última descarga | Se acepta (RN-39) y se marca para revisión al sincronizar |
| 3a2 | El lector ya aceptó esa entrada, o ya ingresó ese asiento con otra entrada | Rechazo local |
| 4a | Entrada anulada, en reventa, vencida, ya usada, de otra función o fuera de horario | Rechazo con el motivo en palabras |
| 6a | La persona no presenta el documento de su tarifa reducida | No entra, o paga la diferencia en taquilla (RN-17) |
| — | Vuelve la red | El lector sincroniza los pendientes; el servidor los registra, actualiza el aforo y marca los conflictos (entrada aceptada en dos puertas, entrada que ya no estaba vigente) |
| — | Salida temporal | El personal lee el QR en modo "Salida": el aforo baja en 1 y la entrada admite un reingreso |
| — | Reingreso | El personal lee el QR en modo "Reingreso": se acepta solo si hay una salida registrada |

| Campo | Contenido |
|---|---|
| **Requisitos especiales** | Respuesta en ≤ 1 s con o sin red. El lector funciona como aplicación instalada, sin red, con la sesión ya iniciada |
| **Frecuencia** | Hasta 180 validaciones en 30 min por sala |
| **Requerimientos** | RF-ING-01, 02, 04, 05 · RF-CLI-09 · RNF-REN-04 · RN-17, RN-36 a RN-39 |
| **Especificación** | E09 §9, §10 · E07 §8 · E15 §4 |

### CU-04 Revender una entrada

| Campo | Contenido |
|---|---|
| **Alcance / Nivel** | Plataforma Kuntur Cines / Objetivo del usuario |
| **Actores** | Cliente vendedor (principal), Cliente comprador |
| **Interesados e intereses** | **Vendedor:** recuperar parte de su dinero. **Comprador:** recibir una entrada que solo él pueda usar. **Gerencia:** sin sobreprecio; cobrar la comisión. **Finanzas:** comprobantes correctos |
| **Precondiciones** | La entrada es del vendedor, está `vigente`, es de tarifa adulto y no es cortesía; la función no ha iniciado |
| **Garantías mínimas** | En todo momento, a lo sumo una entrada sirve para ese asiento. El precio nunca supera lo pagado |
| **Garantías de éxito** | La entrada del vendedor queda `anulada`; el comprador tiene una entrada nueva `vigente`; el vendedor recibe el neto; hay boleta al comprador y nota de crédito al vendedor |
| **Disparador** | El vendedor publica su entrada |

**Escenario principal**

1. El vendedor elige una entrada y fija un precio no mayor al que pagó.
2. El sistema calcula comisión y neto, publica la oferta y deja la entrada `en_reventa` (su QR deja de mostrarse).
3. Un comprador elige la oferta.
4. El sistema reserva la oferta para ese comprador por 8 min y crea su compra.
5. El comprador paga (como en CU-01, pasos 8 a 10).
6. El sistema anula la entrada original, emite una entrada nueva al comprador, marca la oferta como vendida y ordena el pago del neto al vendedor.
7. El sistema avisa a ambos y emite los comprobantes.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 1a | La entrada no es revendible o el precio es mayor al pagado | `NO_REVENDIBLE` con el motivo |
| 1b | El vendedor ya tiene 4 ofertas activas en la función | `NO_REVENDIBLE` |
| 3a | Otro comprador reservó la oferta un instante antes | `OFERTA_NO_DISPONIBLE` |
| 5a | El comprador no paga a tiempo o su pago falla | La reserva se libera; la oferta sigue `publicada` |
| 6a | Al emitir, la oferta ya no está disponible (función cancelada) | Reembolso total al comprador |
| 2–3 | El vendedor retira la oferta (sin reserva vigente) | Oferta `retirada`; la entrada vuelve a `vigente` |
| 2–3 | La función inicia sin venta | Oferta `expirada`; la entrada vuelve a `vigente` |
| 6b | El vendedor pagó su compra en efectivo | El neto queda para cobrar en taquilla |

| Campo | Contenido |
|---|---|
| **Requerimientos** | RF-CLI-15 · RN-31 a RN-35 |
| **Especificación** | E09 §11 · E07 §9 · E15 §5 |

### CU-05 Cancelar o reprogramar una función

| Campo | Contenido |
|---|---|
| **Alcance / Nivel** | Plataforma Kuntur Cines / Objetivo del usuario |
| **Actor principal** | Operaciones |
| **Interesados e intereses** | **Compradores:** enterarse y recuperar su dinero o cambiar de función. **Finanzas:** reembolsos y notas de crédito correctos. **Operaciones:** un proceso que no dependa de avisar uno por uno |
| **Precondiciones** | La función está `programada`, `en_venta` o `en_preventa` y es de la sede del usuario |
| **Garantías mínimas** | Tras la cancelación no se vende ni se revende esa función. Ningún comprador queda sin reembolso ni cambio |
| **Garantías de éxito** | Cada comprador eligió reembolso o cambio, o fue reembolsado automáticamente a las 48 h |
| **Disparador** | Operaciones cancela (o reprograma) la función indicando el motivo |

**Escenario principal**

1. Operaciones indica la función y el motivo (y, si reprograma, la nueva fecha y sala).
2. El sistema marca la función como cancelada y lo registra en la auditoría (si reprograma, crea la función nueva).
3. En segundo plano y por lotes, el sistema: retira las ofertas de reventa; libera los apartados; anula las entradas; crea para cada compra una opción con plazo de 48 h; avisa a cada comprador.
4. El comprador elige **reembolso**.
5. El sistema reembolsa el total al mismo medio de pago y emite la nota de crédito.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 1a | La función ya inició o ya terminó | `ESTADO_INVALIDO` |
| 1b | La nueva fecha se cruza con otra función | `FUNCION_SE_CRUZA`; nada cambia |
| 3a | Hay un pago en curso para esa función | Cuando el pago se apruebe, la compra pasa directo a reembolso |
| 3b | El proceso se interrumpe a mitad | Al reanudarse continúa desde donde quedó (cada paso es idempotente) |
| 4a | El comprador elige **cambio** | Elige otra función de la misma película y sus asientos; recibe entradas nuevas sin costo |
| 4a1 | Los asientos elegidos ya no están libres | `ASIENTO_NO_DISPONIBLE`; elige otros o pide reembolso |
| 4b | El comprador no elige en 48 h | Reembolso automático |
| 5a | Pagó en efectivo | El reembolso queda para cobrar en taquilla |

| Campo | Contenido |
|---|---|
| **Requisitos especiales** | Proceso masivo: una función llena son hasta 180 entradas y ≈ 72 compras |
| **Requerimientos** | RF-OPE-02 · RN-29, RN-30 |
| **Especificación** | E09 §8 · E07 §12 |

### CU-06 Vender en taquilla

| Campo | Contenido |
|---|---|
| **Alcance / Nivel** | Plataforma Kuntur Cines / Objetivo del usuario |
| **Actor principal** | Cajero |
| **Interesados e intereses** | **Cajero:** vender rápido con la misma disponibilidad que la web. **Cliente:** entrada inmediata, pagar en efectivo si quiere. **Finanzas:** caja cuadrada |
| **Precondiciones** | El cajero inició sesión con segundo factor y tiene un turno de caja abierto |
| **Garantías mínimas** | Mismas reglas de asientos y precios que la web. Nunca se vende un asiento apartado o vendido por otro canal |
| **Garantías de éxito** | Compra `completada`, entradas impresas o mostradas, movimiento registrado en el turno |
| **Disparador** | Un cliente pide entradas en la ventanilla |

**Escenario principal**

1. El cajero elige la función y ve el mismo mapa en vivo que la web.
2. El cajero elige los asientos; el sistema los aparta con las mismas reglas.
3. El cajero indica el tipo de cada entrada y el comprobante.
4. El cajero cobra en efectivo e ingresa el monto recibido.
5. El sistema completa la compra, registra el ingreso en el turno y calcula el vuelto.
6. El cajero imprime las entradas o muestra su QR.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 1a | La función inició hace más de 20 min | `VENTA_CERRADA` |
| 2a | Un asiento está apartado por un cliente web que está pagando | El cajero lo ve como apartado y no puede venderlo; no existe forma de forzarlo |
| 4a | Paga con Yape o tarjeta | Igual que CU-01, pasos 8 a 11 |
| 4b | El cliente desiste | El cajero cancela el apartado; los asientos se liberan |
| 6a | El cliente quiere las entradas por correo | El cajero ingresa el correo de entrega |
| — | Cierre del turno | El cajero cuenta el efectivo; el sistema calcula la diferencia y exige un motivo si no es cero |

| Campo | Contenido |
|---|---|
| **Requerimientos** | RF-TAQ-01 a 04, 06 · RN-06, RN-22, RN-26, RN-46 |
| **Especificación** | E09 §4, §5, §17.2 · E07 §6, §11 |

### CU-07 Publicar precios

| Campo | Contenido |
|---|---|
| **Alcance / Nivel** | Plataforma Kuntur Cines / Objetivo del usuario |
| **Actor principal** | Gerencia comercial |
| **Interesados e intereses** | **Gerencia:** llenar salas entre semana sin regalar el sábado. **Finanzas:** que ningún error de configuración produzca precios absurdos. **Cliente:** el precio que ve es el que paga |
| **Precondiciones** | Sesión con segundo factor y permiso `precio.administrar` |
| **Garantías mínimas** | Nunca rige una versión con un precio ≤ 0, fuera de piso y techo, o con decimales inválidos. Un cambio grande nunca rige sin un segundo gerente. Todo queda en la auditoría |
| **Garantías de éxito** | La versión queda `aprobada` con su vigencia; los precios nuevos se aplican desde esa fecha a las consultas y a los apartados nuevos |
| **Disparador** | La gerencia quiere cambiar precios base o reglas |

**Escenario principal**

1. La gerencia crea un borrador a partir de la versión vigente.
2. La gerencia edita precios base, pisos, techos y reglas.
3. El sistema valida el borrador.
4. La gerencia simula el efecto sobre las funciones de la semana.
5. El sistema muestra el precio actual y el nuevo por función, las reglas aplicadas y si el cambio exige aprobación.
6. La gerencia publica indicando desde cuándo rige.
7. El sistema aprueba la versión y la registra en la auditoría.

**Extensiones**

| Paso | Condición | Qué ocurre |
|---|---|---|
| 3a | Algún valor viola las reglas de E09 §2.5 | `PRECIO_INVALIDO` con la lista de errores; el borrador no se guarda |
| 5a | La simulación encuentra un precio inválido en alguna función | Lo lista; no se podrá publicar |
| 6a | El cambio supera el 30 % | La versión queda pendiente; se avisa a los demás gerentes (CU-15) |
| 6a1 | Otro gerente la aprueba | Continúa en 7 |
| 6a2 | Otro gerente la rechaza | La versión queda `rechazada`; se puede editar y volver a publicar |
| 6a3 | El mismo gerente intenta aprobarla | `AUTOAPROBACION_PROHIBIDA` |
| — | Volver a una versión anterior | Crea un borrador copiando esa versión y sigue desde 3 |

| Campo | Contenido |
|---|---|
| **Requerimientos** | RF-GER-01 a 08 · RN-13 a RN-16, RN-21 |
| **Especificación** | E09 §2 · E07 §13 |

## 3. Catálogo del resto de casos de uso

| ID | Caso de uso | Actor | Resumen | Requerimientos | Especificación |
|---|---|---|---|---|---|
| CU-08 | Apartar asientos | Cliente, Cajero | Incluido en CU-01 y CU-06 | RF-CLI-05, RN-09 a 12 | E09 §3, §4 |
| CU-09 | Pagar | Cliente, Cajero | Incluido en CU-01, CU-04 y CU-06 | RF-CLI-07, RF-SIS-01 a 03 | E09 §5 |
| CU-10 | Emitir comprobante | Sistema | Boleta, factura o nota de crédito tras una compra o un reembolso | RF-CLI-10, RN-25 | E09 §17.1 |
| CU-11 | Conciliar pagos | Reloj, Finanzas | Automática cada minuto y diaria; finanzas revisa y resuelve diferencias | RF-FIN-01, RNF-FIA-06 | E09 §5.7 |
| CU-12 | Cancelar una compra | Cliente | Hasta 2 h antes; reembolso total y nota de crédito | RF-CLI-16, RN-27, 28, 30 | E09 §7 |
| CU-13 | Ver aforo en vivo | Supervisor | Personas dentro por sala, alerta al 90 %, lectores con pendientes | RF-SUP-01, 02 | E09 §10.4 |
| CU-14 | Emitir cortesías | Supervisor, Gerencia | Con motivo y cupo; masivas con aprobación | RF-GER-09, RN-20 | E09 §16 |
| CU-15 | Aprobar una solicitud | Gerencia (otro gerente) | Aprueba o rechaza cambios de precio grandes y cortesías masivas | RF-GER-08, 09 | E09 §2.6, §16 |
| CU-16 | Gestionar personal y roles | Admin TI | Crear, cambiar rol y sede, desactivar, restablecer segundo factor | RF-ADM-01, 02 | E10 §2 a §4 |
| CU-17 | Presentar un reclamo | Cliente | Hoja de reclamación virtual, constancia por correo, seguimiento | RF-CLI-22 | E07 §10 |
| CU-18 | Ejercer derechos sobre sus datos | Cliente | Consentimientos, descarga de datos, borrado de cuenta | RF-CLI-20 | E10 §7 |
| CU-19 | Buscar funciones | Cliente | Por película, sede, fecha, horario y formato, tolerando errores | RF-CLI-01, 02 | E07 §4 |
| CU-20 | Pedir sugerencia de asientos | Cliente | Según centro o pasillo, cantidad y presupuesto | RF-CLI-04 | E09 §14 |
| CU-21 | Ver mis entradas (también sin conexión) | Cliente | Lista, QR e historial de compras | RF-CLI-11, 12 | E12 §7 |
| CU-22 | Registrarse e ingresar sin contraseña | Cliente | Código por correo o llave de acceso | RF-CLI-17, 21 | E10 §2.1 |
| CU-23 | Gestionar sesiones | Cliente, Personal | Ver y cerrar sesiones por dispositivo | RF-CLI-19 | E10 §2.3 |
| CU-24 | Recibir notificaciones | Cliente, Personal | Bandeja y correo | RF-CLI-13, 14 | E08 §2 |
| CU-25 | Elegir reembolso o cambio por función cancelada | Cliente | Extensión de CU-05 | RN-29 | E09 §8 |
| CU-26 | Abrir y cerrar caja | Cajero | Fondo inicial y arqueo | RF-TAQ-04, RN-46 | E09 §17.2 |
| CU-27 | Regularizar una tarifa reducida | Cajero | Cobra la diferencia cuando no se presenta el documento | RN-17 | E07 §6 |
| CU-28 | Pagar un reembolso en efectivo | Cajero | Entrega el dinero y lo registra en el turno | RN-27 | E07 §6 |
| CU-29 | Registrar salida y reingreso | Personal de ingreso | Extensión de CU-03 | RF-ING-04 | E09 §10 |
| CU-30 | Administrar el catálogo | Operaciones | Películas, salas, asientos, funciones | RF-OPE-01, RN-01 a 03 | E07 §12 |
| CU-31 | Bloquear asientos | Operaciones | Asientos dañados o reservados | RF-OPE-03 | E07 §12 |
| CU-32 | Consultar el pronóstico | Operaciones, Gerencia | Ocupación por función y dulcería por sede | RF-OPE-04 | E09 §15 |
| CU-33 | Definir tipos de entrada | Gerencia | Descuento y documento exigido | RF-GER-15 | E07 §13 |
| CU-34 | Configurar parámetros de negocio | Gerencia | Tiempos, plazos, comisión, límites | RF-GER-16 | E02 §10 |
| CU-35 | Configurar una preventa | Gerencia | Inicio, ritmo, límites; cambiar el ritmo en vivo | RF-GER-10 | E07 §5 |
| CU-36 | Ver el panel | Gerencia | Ocupación, ventas y pronóstico frente a lo real | RF-GER-12 | E07 §14 |
| CU-37 | Reembolsar manualmente | Finanzas | Por reclamo, con motivo y auditoría | RF-FIN-02 | E09 §5.8 |
| CU-38 | Exportar reportes | Finanzas | Ventas, reembolsos y cortesías en CSV | RF-FIN-03 | E07 §14 |
| CU-39 | Consultar y verificar la auditoría | Finanzas, Gerencia, Admin TI | Consulta y verificación de integridad | RF-FIN-04, RF-ADM-03 | E09 §12 |
| CU-40 | Revisar alertas antifraude | Admin TI, Finanzas | Lista de alertas por reglas | RF-ADM-04 | E09 §13 |
| CU-41 | Atender un reclamo | Supervisor, Finanzas | Responder dentro del plazo legal | RNF-LEG-03 | E07 §10 |
| CU-42 | Liberar apartados vencidos | Reloj | Cada 5 s | RF-CLI-05 | E09 §4.3 |
| CU-43 | Avanzar estados por tiempo | Reloj | Funciones, entradas, ofertas, opciones | 7.2, 7.4, 7.5 | E02 §9 |
| CU-44 | Generar el pronóstico semanal | Reloj | Lunes 03:00 | RF-OPE-04, RNF-DAT-01 | E09 §15.3 |
