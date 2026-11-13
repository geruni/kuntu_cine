# V02 · Criterios de aceptación

> **Tipo:** especificación normativa · **Lectores:** IA verificadora (principal), IA implementadora
> Un requerimiento con alcance C está **terminado** cuando todos sus criterios pasan. Cada criterio es comprobable sin ver el código.

## Cómo leer

- **ID:** `CA-<requerimiento>-<n>`. Las pruebas lo citan en su nombre.
- **Criterio:** *Dado* (situación) → *Cuando* (acción) → *Entonces* (resultado observable). Rutas en E07; datos en V03 §3; códigos en E02 §11.
- **Tipo:** `API` (prueba de aceptación por HTTP) · `E2E` (navegador) · `Carga` (V01 §4) · `Seg` (V01 §6) · `Manual` (procedimiento con evidencia) · `Doc` (existe el entregable).
- **Cubre:** casos borde de E14 e invariantes de E05 §4.
- "Cliente con pase" = sesión de cliente + pase del ámbito (por la fila o con `POST /api/prueba/pases`).

## 1. Cliente

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-CLI-01-1 | Dado el escenario `base` → cuando `GET /funciones?sede_id=LOL&fecha=<día D>&formato=3D` → entonces todas las funciones devueltas son de LOL, de ese día y 3D, y está `fn_3d` | API | |
| CA-RF-CLI-01-2 | Cuando `GET /peliculas?q=gaurdianes del titikaka` (con errores) → entonces el primer resultado es `titicaca`. Y `q=avdes` encuentra `andes` | API | |
| CA-RF-CLI-01-3 | Cuando se filtra por `hora_desde=19:00&hora_hasta=23:59` → entonces ninguna función devuelta inicia antes de las 19:00 (hora de Lima) | API | |
| CA-RF-CLI-02-1 | Cuando `GET /peliculas/{andes}` → entonces trae la ficha (título, sinopsis, duración, clasificación) y solo funciones con venta web abierta, cada una con `precio_desde` y `disponibilidad` | API | |
| CA-RF-CLI-03-1 | Dados dos clientes con pase viendo el mapa de `fn_normal` por SSE → cuando A aparta `F-7` → entonces B recibe `asientos.cambiados` con `F-7` en `apartado` en ≤ 2 s; al completar la compra, `vendido`; al bloquearlo operaciones, `bloqueado` | API | RNF-REN-03 |
| CA-RF-CLI-03-2 | Cuando un cliente se conecta al canal → entonces recibe primero `resincronizar`; un cambio con `version` menor a la local no altera el mapa (aplicación web) | E2E | CB-18 |
| CA-RF-CLI-04-1 | Dada `fn_normal` vacía → cuando pide sugerencia de 4 con preferencia `centro` → entonces devuelve 4 asientos `libre` contiguos del segmento central, en una fila entre F y H, y `POST /apartados` con ellos responde `201` | API | |
| CA-RF-CLI-04-2 | Cuando la preferencia es `pasillo` → entonces un extremo del bloque es borde de segmento. Cuando `presupuesto` < total → `motivo: PRESUPUESTO_INSUFICIENTE`. Nunca sugiere asientos `silla_ruedas`, `acompanante`, no libres, ni un bloque que deje un asiento aislado | API | |
| CA-RF-CLI-05-1 | Cuando un cliente con pase aparta 2 asientos → entonces `201`, `vence_en − creado_en = 480 s`, y el mapa los muestra `apartado` | API | |
| CA-RF-CLI-05-2 | Dado un apartado → cuando el reloj avanza 481 s y corre `expirar_apartados` → entonces los asientos están `libre`, el apartado no está activo y, si había compra `iniciada`, queda `expirada` | API | RN-12 |
| CA-RF-CLI-05-3 | Cuando el cliente hace `DELETE /apartados/{id}` → entonces los asientos quedan `libre` de inmediato | API | |
| CA-RF-CLI-05-4 | Dado un apartado → cuando se intenta extenderlo (repetir `POST /apartados` con los mismos asientos) → entonces `APARTADO_ACTIVO_EXISTENTE` y `vence_en` no cambia | API | CB-11 |
| CA-RF-CLI-05-5 | Cuando pide 3 asientos y 1 no está libre → entonces `ASIENTO_NO_DISPONIBLE` con ese asiento en `datos` y **ninguno** queda apartado | API | CB-09 |
| CA-RF-CLI-06-1 | Dada `fn_preventa` (ritmo 60/min) y 30 clientes que piden turno uno tras otro → entonces sus ordinales son crecientes en orden de llegada y `posicion` baja con el tiempo | API | RN-40 |
| CA-RF-CLI-06-2 | Dada `fn_preventa_futura` y 200 clientes que piden turno antes de abrir → entonces todos reciben `antes_de_apertura`; al abrir, reciben ordinales 1 a 200 en un orden distinto al de llegada (no idéntico; \|ρ\| < 0,3). Un cliente que pide turno 1 s después de `abre_en` (sin forzar ningún trabajo) recibe un ordinal mayor que 200: no entra al sorteo | API | CB-32, RN-40 |
| CA-RF-CLI-06-3 | Cuando un cliente repite `POST …/turnos` (o desde otra sesión de la misma cuenta) → entonces recibe el mismo `ordinal` | API | CB-33, RN-41 |
| CA-RF-CLI-06-4 | Dado un cliente admitido → cuando pasan 601 s sin apartar → entonces mapa y apartar responden `PASE_REQUERIDO`, y un nuevo `POST …/turnos` le da un ordinal mayor que todos los entregados | API | CB-34 |
| CA-RF-CLI-06-5 | En la aplicación web, la pantalla de fila muestra posición y espera estimada, y pasa sola al mapa al ser admitido | E2E | |
| CA-RF-CLI-07-1 | Dada una compra `iniciada` → cuando paga con Yape (código `123456`) → entonces `200` con `estado: completada`. Lo mismo con tarjeta `4111…1111` | API | |
| CA-RF-CLI-07-2 | Dada una compra de más de S/ 2 000 → cuando paga con Yape → `MONTO_EXCEDE_LIMITE`; con tarjeta se completa | API | CB-27, RN-22 |
| CA-RF-CLI-08-1 | Matriz F01 a F21 de V01 §4.4: en cada fila el estado final es el indicado y el cuadre de dinero es correcto | API | CB-02, INV-05, INV-09 |
| CA-RF-CLI-08-2 | Dada una compra `reembolsando` → entonces el cliente recibe la notificación y, al completarse el reembolso, la compra está `reembolsada` con un reembolso por el total y una nota de crédito | API | INV-08 |
| CA-RF-CLI-09-1 | Dada una entrada `vigente` → entonces su `token_qr` cumple el formato de E09 §9.1 y su firma verifica con la llave de `GET /entradas/llaves-publicas` | API | |
| CA-RF-CLI-09-2 | Cuando se presenta un token con la carga alterada, o firmado con otra llave → la validación responde `rechazada` con `FIRMA_INVALIDA` | Seg | |
| CA-RF-CLI-09-3 | Dada una entrada ya validada → cuando se valida otra vez → `rechazada` con `ENTRADA_YA_USADA` | API | CB-41 |
| CA-RF-CLI-10-1 | Dada una compra `completada` con boleta → entonces en ≤ 30 s existe un comprobante `boleta` `emitido`, serie `B001`, con `total = base_imponible + igv` y `base = total / 1,18` redondeado; y el simulador lo tiene registrado | API | |
| CA-RF-CLI-10-2 | Con factura (RUC válido) → comprobante `factura` serie `F001` con el RUC y la razón social | API | |
| CA-RF-CLI-10-3 | Dado un reembolso `completado` → entonces existe una `nota_credito` (`BC01` o `FC01`) que afecta al comprobante de la compra, por el monto reembolsado | API | |
| CA-RF-CLI-11-1 | Dado un cliente con 2 compras → `GET /yo/entradas` lista sus entradas (no las de otros) y `GET /yo/compras` su historial | API | |
| CA-RF-CLI-12-1 | Dado un cliente que abrió "Mis entradas" con red → cuando pasa a modo sin conexión y recarga la aplicación → entonces ve sus entradas y el QR se dibuja; el QR leído es igual al `token_qr` | E2E | CB-50 |
| CA-RF-CLI-13-1 | Dada una compra `completada` → entonces en ≤ 30 s Mailpit tiene un correo a la cuenta con las entradas, y otro con el comprobante en PDF | API | |
| CA-RF-CLI-14-1 | Entonces `GET /yo/notificaciones` contiene un aviso por cada situación de E08 §2 que le corresponde (compra completada, función cancelada, reventa vendida) y llega `notificacion.nueva` por SSE | API | |
| CA-RF-CLI-15-1 | Dada una entrada `adulto` `vigente` pagada a 18,00 → cuando la publica a 18,00 → `201` con `comision: 1.80`, `neto: 16.20`; la entrada queda `en_reventa` y su `token_qr` es `null` | API | RN-32, INV-13 |
| CA-RF-CLI-15-2 | Cuando otro cliente compra la oferta y paga → entonces la oferta está `vendida`; la entrada original, `anulada`; el comprador tiene una entrada nueva `vigente` del mismo asiento; hay un reembolso de 16,20 al pago del vendedor; cuando ese reembolso se completa, la compra del vendedor **sigue `completada`** (no pasa a `reembolsada`) | API | RN-34, INV-01, 7.3 |
| CA-RF-CLI-15-3 | Cuando se valida la entrada original → `ENTRADA_EN_REVENTA` mientras está publicada y `ENTRADA_ANULADA` tras la venta; la nueva es `aceptada` | API | CB-53 |
| CA-RF-CLI-15-4 | `NO_REVENDIBLE` al publicar: una tarifa `nino`; una cortesía; a 18,50 (más de lo pagado); una entrada de `fn_empezada`; una quinta oferta en la misma función | API | CB-55, RN-31 |
| CA-RF-CLI-15-5 | Dos clientes hacen `POST /reventas/{id}/compras` a la vez → uno `201`, el otro `OFERTA_NO_DISPONIBLE`. Con reserva vigente, el vendedor no puede retirar | API | CB-51, CB-52 |
| CA-RF-CLI-15-6 | Dada una oferta publicada → cuando la función inicia y corre `expirar_ofertas_reventa` → oferta `expirada`, entrada `vigente` | API | CB-54, RN-33 |
| CA-RF-CLI-16-1 | Dada una compra de `fn_normal` → cuando la cancela → entonces sus entradas quedan `anulada`, los asientos `libre`, hay un reembolso por el 100 % al mismo medio y, al completarse, la compra está `reembolsada` | API | RN-27, RN-30 |
| CA-RF-CLI-16-2 | Dada una compra de `fn_pronto` (faltan 90 min) → `FUERA_DE_PLAZO`. En el límite: a exactamente 120 min se acepta; a 119 min 59 s, no | API | CB-29, RN-28 |
| CA-RF-CLI-17-1 | Dado un correo sin cuenta → cuando pide código, lo verifica y envía `POST /cuentas` → entonces tiene sesión, sin haber definido contraseña | API | |
| CA-RF-CLI-17-2 | Dado un correo con cuenta → código correcto → sesión. Código incorrecto → `CODIGO_INVALIDO`. Código vencido (11 min) o ya usado → `CODIGO_INVALIDO` | API | CB-67 |
| CA-RF-CLI-17-3 | `POST /autenticacion/codigos` responde `202` con el mismo cuerpo exista o no la cuenta | Seg | CB-67 |
| CA-RF-CLI-17-4 | En Chromium con autenticador virtual: registrar una llave de acceso y volver a entrar con ella, sin código | E2E | |
| CA-RF-CLI-19-1 | Dado un cliente con 2 sesiones → `GET /yo/sesiones` lista 2 con una marcada `actual` → cuando cierra la otra → esa cookie recibe `NO_AUTENTICADO` en ≤ 1 s | API | |
| CA-RF-CLI-20-1 | Cuando retira el consentimiento de marketing → `GET /yo/consentimientos` lo refleja y el de términos y privacidad no cambia | API | |
| CA-RF-CLI-20-2 | `GET /yo/datos` devuelve un JSON con su cuenta, consentimientos, compras, entradas y reclamos, y nada de otros clientes | API | |
| CA-RF-CLI-20-3 | Dado un cliente sin entradas vigentes → cuando borra su cuenta → entonces sus sesiones dejan de servir; por SQL, `cuenta` no tiene correo ni nombre; sus comprobantes siguen existiendo; puede registrarse otra vez con el mismo correo como cuenta nueva | API | CB-69, RN-45 |
| CA-RF-CLI-20-4 | Con una entrada `vigente` de una función futura → `CUENTA_CON_ENTRADAS_VIGENTES` | API | CB-69 |
| CA-RF-CLI-21-1 | `POST /cuentas` sin aceptar términos o privacidad, o sin declarar mayoría de edad → `VALIDACION`. Al aceptar, queda un `consentimiento` con la versión vigente | API | RN-43 |
| CA-RF-CLI-22-1 | Cuando presenta un reclamo → `201` con `numero` `LR-<año>-NNNNNN`, `vence_en` a 15 días hábiles, y un correo de constancia. `GET /reclamos/{numero}?codigo_seguimiento=` muestra `registrado` | API | |
| CA-RF-CLI-22-2 | Cuando el supervisor responde → el estado es `respondido`, el cliente ve la respuesta y recibe un correo. Con un código de seguimiento incorrecto → `NO_ENCONTRADO` | API | |
| CA-RF-CLI-26-1 | Dado un apartado de 3 asientos → cuando crea la compra con `adulto`, `nino`, `adulto_mayor` → entonces el total es la suma de `precios_por_tipo` del apartado (18,00 + 12,50 + 12,50 en `fn_normal`) | API | S-09 |
| CA-RF-CLI-26-2 | Boleta por más de S/ 700 sin DNI → `DOCUMENTO_REQUERIDO`. Factura con RUC de 10 dígitos o dígito verificador inválido → `VALIDACION`. Asiento `silla_ruedas` con tipo `adulto` → `ASIENTO_RESTRINGIDO` | API | CB-27, CB-14 |

## 2. Taquilla

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-TAQ-01-1 | Dado un cajero con turno abierto → su `GET /funciones/{id}/mapa` y sus precios son iguales a los que ve un cliente web en el mismo instante | API | |
| CA-RF-TAQ-01-2 | Dado un asiento apartado por un cliente web → cuando el cajero lo aparta → `ASIENTO_NO_DISPONIBLE`. Y al revés | API | CB-08 |
| CA-RF-TAQ-01-3 | El cajero recibe `ASIENTO_AISLADO` y `LIMITE_ASIENTOS` en las mismas situaciones que la web | API | |
| CA-RF-TAQ-01-4 | Dada `fn_empezada` (inició hace 10 min) → la web recibe `VENTA_CERRADA`; el cajero aparta y vende. Dada `fn_tardia` (hace 30 min) → el cajero recibe `VENTA_CERRADA` | API | CB-19, RN-06 |
| CA-RF-TAQ-02-1 | Cuando el cajero cobra en efectivo con `monto_recibido: "50.00"` un total de 36,00 → `completada` con `vuelto: "14.00"` y un movimiento de caja `venta` en efectivo | API | |
| CA-RF-TAQ-02-2 | Un cliente web que envía `medio: "efectivo"` → `VALIDACION`. Efectivo con `monto_recibido` menor al total → `VALIDACION` | API | RN-22 |
| CA-RF-TAQ-03-1 | Tras la venta, el cajero obtiene las entradas con su `token_qr`, y `GET /taquilla/compras?codigo=` las recupera | API | |
| CA-RF-TAQ-04-1 | Sin turno abierto → `TURNO_CAJA_REQUERIDO` al apartar. Con dos turnos: el segundo `POST /taquilla/turnos` → `ESTADO_INVALIDO` | API | |
| CA-RF-TAQ-04-2 | Dado un turno con fondo 200,00, ventas en efectivo 54,00, Yape 36,00 y un reembolso en efectivo de 18,00 → `efectivo_esperado = 236,00` y `ventas.yape = 36,00` | API | RN-46 |
| CA-RF-TAQ-04-3 | Cierre con `efectivo_contado: "230.00"` sin motivo → `VALIDACION`; con motivo → `cerrado`, `diferencia: "-6.00"`, notificación a finanzas y registro en auditoría | API | CB-65 |
| CA-RF-TAQ-06-1 | El cajero completa una venta sin ninguna cuenta de cliente; la compra tiene `cuenta_id` nulo y la entrada es válida en puerta | API | RN-26 |

## 3. Control de ingreso y supervisor

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-ING-01-1 | Dada una entrada `vigente` de `fn_ingreso` → validación en línea → `aceptada`; la entrada queda `usada` | API | |
| CA-RF-ING-01-2 | Rechazos en línea: usada → `ENTRADA_YA_USADA`; anulada → `ENTRADA_ANULADA`; en reventa → `ENTRADA_EN_REVENTA`; de `fn_m18` leída con solo `fn_ingreso` activa → `OTRA_FUNCION`; de `fn_cusco` → `OTRA_SEDE`; de `fn_normal` (faltan días) → `FUERA_DE_HORARIO` | API | CB-46 |
| CA-RF-ING-01-3 | En el navegador, sin red: el lector acepta una entrada vigente del manifiesto, rechaza una segunda lectura de la misma, rechaza una anulada del manifiesto y rechaza un QR con firma inválida; cada decisión en ≤ 1 s | E2E | CB-41, RNF-REN-04 |
| CA-RF-ING-01-4 | Sin red: una entrada emitida después de la descarga del manifiesto es aceptada; una entrada que no está en el manifiesto y cuya emisión es anterior es rechazada con `ENTRADA_DESCONOCIDA` | E2E | CB-42 |
| CA-RF-ING-02-1 | Dadas 3 validaciones aceptadas sin conexión → cuando se sincronizan → las 3 `registrada`; las entradas quedan `usada`; el aforo sube 3 | API | |
| CA-RF-ING-02-2 | Cuando se reenvía la misma sincronización → las 3 `ya_registrada`; el aforo no cambia | API | CB-45 |
| CA-RF-ING-02-3 | Dos lectores sincronizan un ingreso de la **misma** entrada → la primera `conflicto: ninguno`; la segunda `conflicto: duplicada`; el aforo sube 2 | API | CB-04, RN-39, S-31 |
| CA-RF-ING-02-4 | Un lector sincroniza un ingreso de una entrada que se anuló después de su manifiesto → `registrada` con `conflicto: entrada_no_vigente` | API | CB-43 |
| CA-RF-ING-04-1 | Dada una entrada `usada` → `salida` aceptada: aforo −1 → `reingreso` aceptado: aforo +1 → segundo `reingreso` → `SIN_SALIDA_REGISTRADA` | API | CB-47, RN-37 |
| CA-RF-ING-04-2 | `salida` de una entrada que no ingresó → `ENTRADA_NO_INGRESADA` | API | CB-47 |
| CA-RF-ING-05-1 | Entrada `adulto_mayor` → la respuesta trae `verificar.documento: true` y su texto. Entrada de `fn_m18` → `verificar.edad_18: true`. Entrada `adulto` en película `APT` → ambos `false` | API | RN-07, RN-17 |
| CA-RF-ING-05-2 | El lector muestra la franja de verificación y no permite seguir sin tocarla | E2E | CB-48 |
| CA-RF-SUP-01-1 | Dado el supervisor de LOL suscrito a `aforo:<LOL>` → cuando se validan 3 ingresos → recibe 3 `aforo.actualizado` y `GET /sedes/{LOL}/aforo` muestra `dentro: 3` | API | RN-38, INV-16 |
| CA-RF-SUP-01-2 | Dada una función de sala Prime (60) → al ingreso 54 (90 %) → llega `aforo.alerta` y una notificación al supervisor; el ingreso 55 no genera otra alerta | API | RN-38 |
| CA-RF-SUP-01-3 | El supervisor de CUS pide el aforo de LOL → `SIN_PERMISO` | Seg | CB-72, RN-47 |
| CA-RF-SUP-02-1 | Dado un lector que envió un latido con `pendientes: 14` → `GET /sedes/{id}/lectores` lo muestra y `conteo_completo` es `false`. Tras sincronizar y un latido con 0 → `true`. Sin latido por 61 s → `en_linea: false` y `conteo_completo: false` | API | CB-49 |

## 4. Gerencia: precios y preventas

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-GER-01-1 | Cuando gerencia publica una versión con Lima 2D regular a 20,00 → una consulta posterior de `fn_normal` muestra adulto 20,00 | API | |
| CA-RF-GER-02-1 | Los precios de la tabla de V03 §3.4 coinciden en `GET /funciones/{id}` para `fn_normal`, `fn_lunes`, `fn_sabado_noche`, `fn_3d`, `fn_prime` y `fn_cusco` | API | RN-13 |
| CA-RF-GER-02-2 | Dada `fn_sabado_noche` con ≥ 80 % de asientos apartados o vendidos → el adulto es 23,00 | API | |
| CA-RF-GER-02-3 | Dada una versión con piso 15,00 y la regla de lunes (−30 % sobre 18,00) → el adulto de `fn_lunes` es 15,00 (piso). Con techo 20,00 y un recargo de +50 % → 20,00 | API | RN-14 |
| CA-RF-GER-03-1 | `PUT` de una versión con: monto `"18.5"` o `"18.505"` → `VALIDACION`; monto 18,30 (no múltiplo de 0,50) → `PRECIO_INVALIDO`; piso 0,00 → `PRECIO_INVALIDO`; piso mayor que el monto → `PRECIO_INVALIDO` | API | |
| CA-RF-GER-03-2 | Una versión con piso 0,50 y un tipo de entrada con 80 % de descuento → `PRECIO_INVALIDO` (el peor caso da 0) | API | CB-05 |
| CA-RF-GER-03-3 | Una regla con `ajuste_pct` −100 o −150 → `PRECIO_INVALIDO` | API | CB-05 |
| CA-RF-GER-04-1 | Dada una versión con dos reglas aplicables de −30 % y −40 % y tope 50 % → el adulto es 9,00 (50 % de 18,00), no 7,50 | API | RN-14 |
| CA-RF-GER-04-2 | Con el tope cambiado a 30 % → el adulto es 12,50 (12,60 redondeado) | API | |
| CA-RF-GER-05-1 | `POST …/simulacion` de un borrador → devuelve, por función de la semana, precio actual y nuevo, reglas aplicadas, `tope_aplicado` y `limite_aplicado`, y **no** cambia los precios vigentes | API | |
| CA-RF-GER-06-1 | Dada una versión publicada con `vigente_desde` en 1 h → ahora rige la anterior; tras avanzar el reloj 1 h rige la nueva | API | |
| CA-RF-GER-06-2 | Cuando se crea un borrador con `basada_en_id` de la versión 1 y se publica → los precios vuelven a ser los de la versión 1; las versiones intermedias siguen consultables | API | |
| CA-RF-GER-07-1 | Dado un apartado con adulto 18,00 → cuando entra en vigencia una versión con 25,00 → la compra de ese apartado cobra 18,00; un apartado nuevo cobra 25,00 | API | CB-16, CB-17, RN-16 |
| CA-RF-GER-08-1 | Cuando `gerente1` publica un precio base de 18,00 a 24,00 (+33 %) → `202 REQUIERE_APROBACION`; el precio vigente no cambia; `gerente2` recibe notificación | API | RN-21 |
| CA-RF-GER-08-2 | `gerente1` intenta aprobarla → `AUTOAPROBACION_PROHIBIDA`. `gerente2` la aprueba → la versión rige desde su fecha; hay registros de auditoría de la solicitud y de la aprobación | API | CB-63, INV-15 |
| CA-RF-GER-08-3 | Un cambio de 18,00 a 23,00 (+27,8 %) se publica sin aprobación. Una regla nueva de −35 % exige aprobación; una de −25 % no | API | S-07 |
| CA-RF-GER-09-1 | Cuando el supervisor de LOL emite 2 cortesías de `fn_normal` con motivo y `destinatario_correo` → `201`; 2 entradas con `es_cortesia`, precio 0, válidas en puerta; registro en auditoría; en ≤ 30 s llega a Mailpit el correo `cortesia_emitida` con las 2 entradas | API | RN-20 |
| CA-RF-GER-09-2 | Sin motivo o con menos de 10 caracteres → `VALIDACION`. La octava cortesía de una sala de 150 (cupo 7) → `CUPO_CORTESIA_EXCEDIDO`. Un cajero → `SIN_PERMISO`. El supervisor de LOL sobre `fn_cusco` → `SIN_PERMISO` | API | CB-64, INV-14 |
| CA-RF-GER-09-3 | Una operación de 21 cortesías repartidas en 3 funciones → `202`; los asientos quedan `bloqueado`; al aprobar `gerente2` se emiten las 21 entradas; al rechazar vuelven a `libre` | API | S-25 |
| CA-RF-GER-09-4 | Una cortesía no se puede revender (`NO_REVENDIBLE`) y no tiene compra que cancelar | API | RN-20 |
| CA-RF-GER-10-1 | Cuando gerencia crea una preventa (inicio, ritmo, límites, funciones `programada`) → al llegar el inicio las funciones pasan a `en_preventa` y `GET /funciones/{id}` muestra `ambito_fila: preventa-<id>` y sus límites | API | RN-05 |
| CA-RF-GER-10-2 | En `fn_preventa` (máx. 6 por cuenta): comprar 4 y luego intentar 3 → `LIMITE_ASIENTOS` con `disponibles: 2` | API | CB-39, RN-10 |
| CA-RF-GER-12-1 | `GET /admin/panel` devuelve ventas por día, ocupación por sede y pronóstico frente a lo real, coherentes con las compras hechas en la prueba | API | |
| CA-RF-GER-15-1 | Cuando gerencia cambia `nino` a 40 % → un apartado nuevo en `fn_normal` da niño 11,00 (10,80 redondeado). Quitar el descuento 0 de `adulto` o desactivarlo → `VALIDACION` | API | |
| CA-RF-GER-15-2 | Cuando gerencia crea el tipo `estudiante` (abreviatura `ES`, −20 %, con `documento_texto`) → `201`; un apartado nuevo en `fn_normal` trae `estudiante: "14.50"` (14,40 redondeado) en `precios_por_tipo`; una entrada `estudiante` no es revendible (`NO_REVENDIBLE`) y en la puerta trae `verificar.documento: true`. Crear un tipo con descuento y sin `documento_texto`, con abreviatura `CO` o con un código repetido → `VALIDACION` | API | RN-17, RN-31 |
| CA-RF-GER-16-1 | Cuando gerencia cambia `apartado_duracion_seg` a 120 → el siguiente apartado vence en 120 s, sin reiniciar nada; el cambio queda en auditoría | API | |
| CA-RF-GER-16-2 | Un valor fuera de rango (por ejemplo, `max_asientos_por_compra: 0`) → `VALIDACION`. Un cajero → `SIN_PERMISO` | API | |

## 5. Operaciones

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-OPE-01-1 | Operaciones de LOL crea una película y una función en su sede → `201`; `termina_en = inicia_en + duración + 15 min`; existen sus `asiento_funcion` (tantos como asientos de la sala) | API | RN-01 |
| CA-RF-OPE-01-2 | Una función que empieza antes de que termine la limpieza de otra (menos de 20 min después del fin) → `FUNCION_SE_CRUZA`; a exactamente 20 min → `201` | API | CB-57, RN-02, INV-12 |
| CA-RF-OPE-01-3 | Función 3D en sala `regular` → `SALA_SIN_3D`. Operaciones de LOL sobre una sala de CUS → `SIN_PERMISO` | API | CB-58, RN-03 |
| CA-RF-OPE-01-4 | 20 peticiones simultáneas que crean funciones solapadas en la misma sala → exactamente 1 `201` | API | CB-57 |
| CA-RF-OPE-01-5 | Operaciones crea la sede `PIU` (provincia) → `201`; crear una función en una sala de `PIU` → `VALIDACION` mientras la versión vigente no tenga sus precios base; tras publicar una versión con ellos → `201`. Un código de sede repetido → `VALIDACION`. Un cajero → `SIN_PERMISO` | API | S-43 |
| CA-RF-OPE-02-1 | Dada `fn_normal` con 3 compras completadas, 1 oferta publicada y 1 apartado activo → cuando operaciones la cancela → entonces en ≤ 30 s: las entradas están `anulada`, la oferta `retirada`, el apartado liberado, hay 3 `opcion_cancelacion` `pendiente` con `vence_en` a 48 h y cada comprador tiene notificación y correo | API | CB-06, RN-29 |
| CA-RF-OPE-02-2 | El comprador elige `reembolso` → reembolso por el 100 % y compra `reembolsada`. Otro elige `cambio` a `fn_segunda` con sus asientos → entradas nuevas `vigente` sin cobro, con `funcion_id` de `fn_segunda`; la compra sigue `completada`. Después, ese comprador cancela (RN-27): el plazo se calcula con el inicio de `fn_segunda` (a más de 2 h → reembolso; a menos → `FUERA_DE_PLAZO`) | API | S-21, RN-27 |
| CA-RF-OPE-02-3 | El tercero no elige → tras 48 h y `resolver_opciones_cancelacion` → `reembolso_automatico` y reembolso creado | API | CB-60 |
| CA-RF-OPE-02-4 | Reprogramación → se crea una función nueva enlazada y la opción trae `funcion_sugerida_id`. Cancelar `fn_empezada` → `ESTADO_INVALIDO` | API | S-20 |
| CA-RF-OPE-02-5 | Con un punto de falla que interrumpe el proceso a la mitad → al reanudar, cada compra tiene exactamente 1 opción y 1 notificación | API | CB-61 |
| CA-RF-OPE-03-1 | Cuando operaciones bloquea 2 asientos `libre` con motivo → el mapa los muestra `bloqueado`, apartar responde `ASIENTO_NO_DISPONIBLE` y la sugerencia no los incluye. Al desbloquear vuelven a `libre`. Bloquear un asiento `vendido` → `ASIENTO_NO_DISPONIBLE` | API | RN-09 |
| CA-RF-OPE-04-1 | Tras `pronostico_semanal` → `GET /admin/pronosticos/funciones` devuelve una fila por función de la semana de cine siguiente con `ocupacion_esperada` en [0, 1], y `…/dulceria` por sede, producto y día | API | |

## 6. Finanzas

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-FIN-01-1 | Dado un cargo creado en el simulador que el sistema no conoce → tras `conciliar_pagos` existe una diferencia `pago_sin_compra`, finanzas recibe notificación y existe un reembolso `pago_sin_compra` por el monto total; tras `procesar_reembolsos`, el simulador muestra el cargo reembolsado por completo y la diferencia queda `resuelta` sin intervención humana. Repetir `conciliar_pagos` no crea otra diferencia ni otro reembolso | API | CB-24, RNF-FIA-06 |
| CA-RF-FIN-01-2 | Tras un día de compras sin fallas → `conciliacion_diaria` no crea diferencias | API | |
| CA-RF-FIN-02-1 | Finanzas crea un reembolso manual con `motivo_texto` → `201`; la entrada indicada queda `anulada`; hay registro de auditoría con el actor. Sin motivo → `VALIDACION`. Por un monto mayor al saldo → `VALIDACION` | API | INV-07 |
| CA-RF-FIN-03-1 | `GET /admin/reportes/ventas.csv` del rango de la prueba tiene una fila por compra completada, y los totales cuadran con la suma de las compras. Una celda que empieza con `=` sale con `'` delante | API | |
| CA-RF-FIN-04-1 | `GET /admin/auditoria` filtra por acción y entidad, y contiene los cambios de precio, cortesías y reembolsos hechos en la prueba, con actor y fecha. Un cajero → `SIN_PERMISO` | API | |

## 7. Administración y seguridad

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RF-ADM-01-1 | Matriz de permisos de V01 §6: cada ruta × cada rol × (sede propia, ajena) responde según E10 §4 | Seg | CB-72 |
| CA-RF-ADM-01-2 | Cuando `admin_ti` cambia el rol de un cajero a `personal_ingreso` → su sesión abierta recibe `NO_AUTENTICADO`; al volver a entrar ya no puede vender | API | CB-66 |
| CA-RF-ADM-01-3 | Crear un `cajero` sin sede → `VALIDACION`. Un `gerencia_comercial` no puede gestionar personal | API | |
| CA-RF-ADM-02-1 | Personal con contraseña correcta y sin TOTP → toda ruta protegida responde `MFA_REQUERIDO`. Con TOTP correcto → acceso. Con TOTP incorrecto → `CODIGO_INVALIDO` | Seg | |
| CA-RF-ADM-02-2 | Un código TOTP ya usado no sirve una segunda vez. Tras `restablecimiento-mfa`, debe enrolar de nuevo | Seg | |
| CA-RF-ADM-03-1 | Tras varias acciones auditadas → `GET /admin/auditoria/verificacion` da `integra: true` | API | INV-17 |
| CA-RF-ADM-03-2 | Cuando un administrador de la base altera `datos` de un registro, o borra uno intermedio → `integra: false` con el `seq` correcto. El usuario de la aplicación no puede hacer `UPDATE` ni `DELETE` (error de permisos) | Seg | CB-68 |
| CA-RF-ADM-04-1 | 5 códigos incorrectos → el sexto intento (aun correcto) → `CUENTA_BLOQUEADA`; tras 15 min, el correcto funciona | Seg | CB-67 |
| CA-RF-ADM-04-2 | 3 pagos rechazados en 30 min → `PAGOS_BLOQUEADOS` por 30 min | API | CB-26 |
| CA-RF-ADM-04-3 | 6 compras completadas en 1 h por una cuenta → existe una `alerta_antifraude` de regla `velocidad_compras` y `admin_ti` recibe notificación | API | |
| CA-RF-SIS-01-1 | 10 `POST …/pagos` simultáneos con la misma `Idempotency-Key` → el simulador registra exactamente 1 cargo; cada respuesta es `200` o `202` con la misma compra, o `409 IDEMPOTENCIA_EN_CURSO`; al final la compra está `completada` una sola vez | API | CB-20, INV-04 |
| CA-RF-SIS-01-2 | La misma clave con otro `token` → `IDEMPOTENCIA_CONFLICTO`. Dos claves distintas a la vez → 1 cargo y un `ESTADO_INVALIDO` | API | CB-21 |
| CA-RF-SIS-01-3 | Repetir un pago ya `completada` con su clave → la misma respuesta `200`, sin nuevo cargo | API | RN-24 |
| CA-RF-SIS-02-1 | Un aviso con firma calculada con otro secreto, o con `t` de hace 10 min → `401 FIRMA_INVALIDA`; la compra no cambia; sube `kc_avisos_firma_invalida_total` | Seg | CB-23 |
| CA-RF-SIS-02-2 | Un aviso válido reenviado 3 veces → `200` las 3; un solo efecto | API | CB-22 |
| CA-RF-SIS-03-1 | Con el simulador en `caida` → 5 pagos fallidos; el sexto responde `503 PASARELA_NO_DISPONIBLE` con `Retry-After` en < 100 ms y **sin** llegar al simulador; el apartado sigue `activo` | API | CB-03 |
| CA-RF-SIS-03-2 | Al restablecer el simulador y pasar 30 s → el siguiente pago se procesa (semiabierto → cerrado) | API | CB-03 |
| CA-RF-SIS-03-3 | Con el simulador en `error_500` una sola vez → el pago se completa por reintento y el simulador registra 1 cargo | API | |
| CA-RF-SIS-03-4 | La aplicación web muestra el mensaje de E12 §6 para `PASARELA_NO_DISPONIBLE`, con la hora hasta la que sigue el apartado | E2E | |

## 8. Rendimiento, sala de espera y fiabilidad

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RNF-REN-01-1 | Prueba 4.1 de V01: 2 000 usuarios, 500 compras/min, 15 min, errores < 1 % | Carga | |
| CA-RNF-REN-02-1 | Prueba 4.1: percentiles por ruta dentro de los umbrales | Carga | |
| CA-RNF-REN-03-1 | Prueba 4.1: p99 de propagación de un cambio de asiento ≤ 2 s | Carga | |
| CA-RNF-REN-04-1 | 500 validaciones en línea seguidas: p99 ≤ 1 s. En el lector sin red: cada decisión ≤ 1 s (medido en la prueba de extremo a extremo) | Carga, E2E | |
| CA-RNF-REN-05-1 | Existen en `docs/evidencias/planes/` los `EXPLAIN (ANALYZE, BUFFERS)` de Q1 a Q5 con el escenario `carga`; cada una < 50 ms y usando el índice de E06 §13 | Doc | |
| CA-RNF-REN-06-1 | Prueba 4.2: 20 000 llegadas en 1 min, 0 errores visibles, nunca más de 2 000 activos | Carga | CB-40 |
| CA-RNF-REN-07-1 | Prueba 4.1: ≥ 2 000 conexiones SSE simultáneas sostenidas durante 15 min | Carga | |
| CA-RNF-REN-08-1 | Existe el informe de estrés con punto de quiebre, margen y primer componente saturado | Doc | |
| CA-RNF-ESP-01-1 | En una función sin preventa y sin congestión → `POST /filas/general/turnos` responde `admitido` de inmediato. Con el cupo general lleno (parámetro reducido a 5 en la prueba) → el sexto cliente queda `en_espera` | API | S-16 |
| CA-RNF-ESP-02-1 | Prueba 4.2: admisiones por minuto dentro de ± 10 % del ritmo; cambio de ritmo efectivo en ≤ 2 s | Carga | CB-38 |
| CA-RNF-ESP-02-2 | En `fn_preventa` (60/min) con 200 en espera: en 60 s se admiten entre 54 y 66. Tras `PUT …/ritmo` a 120: entre 108 y 132 en el minuto siguiente | API | |
| CA-RNF-ESP-03-1 | `GET /filas/{ambito}/estado` cambia `admitidos_hasta` y `generado_en` al menos cada 2 s mientras se admite gente; `sondeo_seg` ≤ 30 | API | |
| CA-RNF-ESP-04-1 | Dada una preventa de una sola función de 60 asientos → cuando se vende el último → `GET …/estado` devuelve `agotada` en ≤ 3 s (y con el sondeo de 7 s, todo cliente lo ve en ≤ 10 s); `POST …/turnos` → `FILA_AGOTADA` | API | CB-36, RN-42 |
| CA-RNF-ESP-04-2 | Con 0 libres y apartados sin pagar → `en_pausa: true` y nadie es admitido; al vencer un apartado → `en_pausa: false` | API | CB-36 |
| CA-RNF-ESP-05-1 | Cliente con sesión y **sin** pase en `fn_preventa`: `GET …/mapa`, `POST /apartados`, `POST …/sugerencias`, SSE `funcion:<id>` y comprar una reventa de esa función → `PASE_REQUERIDO` | Seg | CB-35 |
| CA-RNF-ESP-05-2 | Con Redis en pausa → las rutas de fila y el mapa de `fn_preventa` responden `503` con `Retry-After`; nadie obtiene el mapa | API | CB-37 |
| CA-RNF-FIA-01-1 | Prueba 4.3: 1 000 peticiones por la misma butaca → exactamente 1 `201` | Carga | CB-01, INV-01 |
| CA-RNF-FIA-01-2 | Selecciones solapadas en distinto orden, 200 simultáneas → nunca dos apartados con un asiento en común; ningún interbloqueo en el registro de PostgreSQL | API | CB-10 |
| CA-RNF-FIA-01-3 | Tras **toda** prueba de carga y caos → INV-01 a INV-03 sin filas | Carga | |
| CA-RNF-FIA-02-1 | Prueba 4.4 completa: 0 cobros sin entrada ni reembolso (cuadre de dinero) | API | CB-02, CB-07 |
| CA-RNF-FIA-02-2 | Apartado que vence durante un pago lento (tarjeta `…0119`, reloj + 500 s, `expirar_apartados`): los asientos **no** se liberan dentro de la gracia; la compra termina `completada`. Con reloj + 700 s: asientos `libre`, compra `iniciada`; al llegar la aprobación → `reembolsada` | API | CB-07, S-11 |
| CA-RNF-FIA-03-1 | Prueba 4.2: ≥ 99,9 % de peticiones sin `5xx` durante la ventana; el exceso de demanda espera en la fila | Carga | |
| CA-RNF-FIA-03-2 | Sonda sintética cada 10 s durante todas las pruebas de carga: disponibilidad acumulada ≥ 99,5 % | Carga | S-39 |
| CA-RNF-FIA-04-1 | Simulacro de E11 §7 documentado: recuperación < 60 min, pérdida ≤ 15 min | Manual | |
| CA-RNF-FIA-05-1 | Prueba 4.5 y V01 §5: tras apagar componentes bajo carga, invariantes y cuadre de dinero correctos | Carga | |
| CA-RNF-FIA-06-1 | Fila F09 de V01 §4.4 **sin** forzar el trabajo: estado final en ≤ 5 min | API | INV-05 |
| CA-RNF-FIA-07-1 | Prueba 4.5: con `api-2` apagada se cumplen REN-01 y FIA-01; ninguna compra confirmada se pierde | Carga | CB-70 |

## 9. Seguridad

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RNF-SEG-01-1 | Existe el modelo de amenazas STRIDE de la compra, la entrada QR y el panel de administración (A05), y cada amenaza tiene un control y una prueba | Doc | |
| CA-RNF-SEG-02-1 | Existe la lista de verificación ASVS nivel 2 con el estado de cada requisito aplicable (T-054); DAST sin hallazgos altos | Doc, Seg | |
| CA-RNF-SEG-03-1 | `http://` redirige a `https://`. TLS 1.0 y 1.1 rechazados. Toda respuesta trae las cabeceras de E10 §8 | Seg | |
| CA-RNF-SEG-03-2 | La aplicación web funciona con la CSP activa sin violaciones en la consola (Playwright captura los informes de CSP) | E2E | |
| CA-RNF-SEG-04-1 | Tras compras con tarjeta y Yape: ninguna tabla, registro ni correo contiene el número de tarjeta, el CVV, el celular ni el código de Yape usados (búsqueda por SQL de solo lectura y en `docker compose logs`) | Seg | |
| CA-RNF-SEG-04-2 | Ninguna ruta de la API acepta campos de tarjeta (`numero`, `cvv`) → `VALIDACION` | Seg | |
| CA-RNF-SEG-05-1 | Tras registrar DNI y teléfono reconocibles: las columnas `*_cifrado` no contienen esos valores; el valor cifrado de un mismo DNI en dos filas es distinto | Seg | |
| CA-RNF-SEG-06-1 | `gitleaks` sobre todo el historial: 0 hallazgos. El servidor no arranca sin `KC_CLAVE_DATOS` | Seg | |
| CA-RNF-SEG-07-1 | El flujo `seguridad.yml` ejecuta SAST, SCA, DAST y escaneo de imágenes, y sus informes están en `docs/evidencias/seguridad/` | Doc | |
| CA-RNF-SEG-08-1 | Tras un recorrido completo con datos reconocibles (correo, nombre, DNI, teléfono) → los registros de `api`, `worker`, `proxy` y `simulador` no contienen esos valores, ni cookies de sesión, ni `token_qr`, ni códigos de acceso | Seg | |
| CA-RNF-SEG-09-1 | 30 peticiones en 1 s desde un origen → `429` con `Retry-After` desde la 21. `POST /autenticacion/codigos` 4 veces en 10 min para un correo → `LIMITE_DE_PETICIONES` | Seg | |
| CA-RNF-SEG-09-2 | 11 `POST /apartados` de una cuenta en 1 min → `LIMITE_DE_PETICIONES` | Seg | |

## 10. Usabilidad, compatibilidad, calidad, operación, legal y datos

| ID | Criterio | Tipo | Cubre |
|---|---|---|---|
| CA-RNF-USA-01-1 | Lighthouse (o el criterio de instalación de Chromium) declara la aplicación instalable; tiene manifiesto, iconos y service worker | E2E | |
| CA-RNF-USA-01-2 | Con sesión iniciada y sin espera en la fila, una compra se completa pasando por exactamente 5 pantallas (E12 §2), en perfil de celular de 360 × 640 | E2E | |
| CA-RNF-USA-02-1 | Existe el registro de la prueba con ≥ 5 usuarios y SUS promedio ≥ 70 | Manual | |
| CA-RNF-USA-03-1 | `axe-core` en las 5 pantallas del flujo y en la fila: 0 violaciones serias o críticas | E2E | |
| CA-RNF-USA-03-2 | El flujo completo de compra se realiza solo con teclado, incluida la selección de asientos con flechas; cada asiento expone nombre accesible con fila, número, estado y precio | E2E | |
| CA-RNF-USA-04-1 | Existe el informe de evaluación heurística, anterior a la programación de las pantallas, con severidades y correcciones | Doc | |
| CA-RNF-USA-05-1 | Los montos se muestran como `S/ 18.50`; las horas, en hora de Lima aunque el navegador esté en otra zona horaria; todos los textos visibles están en español | E2E | |
| CA-RNF-COM-01-1 | El flujo de compra pasa en Chromium, Firefox y WebKit con perfil de celular | E2E | |
| CA-RNF-COM-02-1 | El servidor arranca y completa una compra con `KC_PASARELA=simulada`. Existe una prueba de contrato del puerto `PasarelaPagos` (misma batería de casos para cualquier adaptador). `import-linter` confirma que `compras` no importa ningún adaptador | Doc, API | |
| CA-RNF-MAN-01-1 | El informe de cobertura muestra ≥ 70 % en `compras`, `pagos`, `inventario` y `precios`; la integración continua falla por debajo | Doc | |
| CA-RNF-MAN-02-1 | Existen los tres niveles (unitarias, integración con base real, extremo a extremo) y corren en la integración continua | Doc | |
| CA-RNF-MAN-03-1 | Informe de `mutmut` sobre `precios/dominio.py` con puntaje ≥ 80 % | Doc | |
| CA-RNF-MAN-04-1 | Existe la matriz RNF ↔ ISO/IEC 25010 con métrica por requisito (G04 §2) | Doc | |
| CA-RNF-OPE-01-1 | Para una compra cualquiera, su `X-Traza-Id` permite encontrar en Grafana la traza completa (petición, consultas SQL, llamada a la pasarela, trabajo del `worker`) y sus registros | Manual | |
| CA-RNF-OPE-01-2 | Con el simulador provocando `500` en > 2 % de las peticiones durante 5 min → se dispara la alerta `ErroresAltos` | Manual | |
| CA-RNF-OPE-02-1 | Un cambio integrado en `main` con pruebas en verde queda desplegado en `demo` sin intervención manual; con una prueba en rojo, no se despliega | Manual | |
| CA-RNF-OPE-02-2 | En una PC limpia con Docker, `make preparar && make levantar` deja el sistema funcionando con datos semilla | Manual | |
| CA-RNF-OPE-03-1 | Existe el tablero de SLO con los cuatro objetivos de E11 §6.4 y su presupuesto de errores consumido | Doc | |
| CA-RNF-OPE-06-1 | `GET /cartelera` responde con `Cache-Control: public, max-age=30`; dos peticiones seguidas → la segunda no llega al servidor (cabecera de estado de caché de `proxy`). Los archivos de `/assets/` traen `immutable`. `GET /yo/entradas` trae `no-store` | API | |
| CA-RNF-LEG-01-1 | Registrarse solo exige correo y nombre (no DNI, teléfono ni fecha de nacimiento). Los consentimientos quedan registrados con versión y fecha. El borrado es efectivo (CA-RF-CLI-20-3) | API | RN-44 |
| CA-RNF-LEG-02-1 | Todo comprobante emitido tiene serie, número consecutivo sin huecos por serie, receptor cuando corresponde, base, IGV y total coherentes; no existe forma en la API de borrar un comprobante | API | |
| CA-RNF-LEG-02-2 | Una cortesía genera un comprobante con `es_gratuita: true` y total 0 | API | AV-04 |
| CA-RNF-LEG-03-1 | El formulario de reclamo exige los campos de E07 §10.1; el enlace al Libro de Reclamaciones está en el pie de toda pantalla del área `cliente`; un reclamo próximo a vencer genera aviso al supervisor | E2E, API | |
| CA-RNF-LEG-04-1 | `GET /documentos-legales/politica_cancelacion` existe y su contenido corresponde a RN-27 a RN-30; la pantalla de pago la enlaza | E2E | |
| CA-RNF-DAT-01-1 | Una corrida de pronóstico sobre el historial semilla reporta `supera_linea_base: true`, con MAPE del modelo menor que el de la línea base, medidos con validación temporal de 6 pliegues | API | |

## 11. Reglas de negocio no cubiertas arriba

| Regla | Criterio | Tipo |
|---|---|---|
| RN-04 | `fn_programada` no aparece en la cartelera ni admite apartados (`VENTA_CERRADA`); al llegar su `venta_desde` (reloj) pasa a `en_venta` | API |
| RN-08, S-14 | Butaca `acompanante` sin su par → `ASIENTO_RESTRINGIDO`; `silla_ruedas` + `acompanante` con tipos `discapacidad` y `adulto` → se completa | API |
| RN-11 | En `fn_normal`, con `F-8` vendido: apartar `F-5` y `F-6` (dejaría `F-7` solo entre la selección y un asiento ocupado) → `ASIENTO_AISLADO` con `F-7` en `datos`; apartar `F-6` y `F-7` (dejaría `F-5` solo junto al pasillo) → `ASIENTO_AISLADO`; apartar `F-5`, `F-6` y `F-7` → `201`. Excepción: en una función donde el único tramo libre es de 3 asientos, apartar 2 de ellos → `201` | API |
| RN-12 | Con un apartado activo en `fn_normal`, un apartado en `fn_segunda` responde `201` | API |
| RN-15 | El precio mostrado es el total que se cobra: el cargo en el simulador es igual a la suma de los precios de los ítems | API |
| RN-17 | Regularización en taquilla: para una entrada `nino` de 12,50 con adulto 18,00, `POST /taquilla/entradas/{id}/regularizacion` crea una compra `regularizacion` de 5,50; al pagarla en efectivo la entrada pasa a tipo `adulto` y deja de exigir documento (también en su `token_qr`), su `precio` sigue en 12,50, se emite una boleta de 5,50 y el turno muestra un movimiento `diferencia_tarifa` de 5,50. Regularizar una entrada `adulto`, una cortesía o una `usada` → `ESTADO_INVALIDO` | API |
| RN-18 | La ficha de una película `APT` trae `aviso_menores`; una `M14` no | API |
| RN-23 | Tras toda prueba, ninguna compra queda fuera de los estados finales por más de 15 min (INV-09) | API |
| RN-35 | En una reventa vendida existen: boleta al comprador por el precio y nota de crédito sobre el comprobante del vendedor por el neto | API |
| RN-36 | Validar a 31 min antes del inicio → `FUERA_DE_HORARIO`; a 30 min → `aceptada`; a 31 min después → `FUERA_DE_HORARIO` | API |
| 7.2 | Una entrada `vigente` no ingresada pasa a `vencida` cuando la función termina y corre `vencer_entradas` | API |
| 7.3 | Cada transición no listada en E05 §2.3 es rechazada: pagar una compra `expirada`, `fallida`, `completada` o `reembolsada` → `ESTADO_INVALIDO` | API |
| 7.4 | Con el reloj: `programada → en_venta → en_curso → finalizada` en los instantes correctos; cancelar una `finalizada` → `ESTADO_INVALIDO` | API |
