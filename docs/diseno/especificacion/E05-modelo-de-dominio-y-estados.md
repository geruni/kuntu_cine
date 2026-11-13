# E05 · Modelo de dominio y estados

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora, estudiante
> Cumple el punto 5 de la sección 14.2 de los requerimientos. Diagramas en UML 2.5.1 con su código PlantUML.

## 1. Diagrama de clases del dominio

```plantuml
@startuml dominio
hide empty methods
skinparam classAttributeIconSize 0

class Sede {
  codigo
  nombre
  zona_precio
}
class Sala {
  numero
  tipo
  capacidad
}
class Asiento {
  fila
  numero
  tipo
  clase_precio
}
class Pelicula {
  titulo
  duracion_min
  clasificacion
}
class Funcion {
  inicia_en
  termina_en
  formato
  idioma
  estado
}
class Preventa {
  inicia_en
  ritmo_admision_por_min
  max_asientos_por_cuenta
  estado
}
class AsientoFuncion {
  estado
  version
}
class Apartado {
  vence_en
  estado
  canal
}
class ApartadoAsiento {
  precios_por_tipo
}
class Cuenta {
  correo
  nombre
  tipo
  estado
}
class Personal {
  rol
}
class Compra {
  codigo
  canal
  origen
  total_centimos
  estado
}
class CompraItem {
  tipo_entrada
  precio_centimos
}
class IntentoPago {
  medio
  monto_centimos
  clave_idempotencia
  estado
}
class Reembolso {
  motivo
  monto_centimos
  estado
}
class Entrada {
  tipo_entrada
  precio_centimos
  es_cortesia
  estado
}
class Validacion {
  tipo
  modo
  resultado
  conflicto
}
class Dispositivo {
  nombre
}
class OfertaReventa {
  precio_centimos
  comision_centimos
  estado
}
class Comprobante {
  tipo
  serie
  numero
  total_centimos
  estado
}
class TipoEntrada {
  codigo
  descuento_pct
  requiere_documento
}
class VersionPrecios {
  numero
  vigente_desde
  vigente_hasta
  estado
}
class PrecioBase {
  formato
  clase_precio
  monto_centimos
  piso_centimos
  techo_centimos
}
class ReglaPrecio {
  ajuste_pct
  condiciones
  prioridad
}
class TurnoCaja {
  fondo_inicial_centimos
  estado
}
class Cortesia {
  motivo
  cantidad
  estado
}
class SolicitudAprobacion {
  tipo
  estado
}
class OpcionCancelacion {
  vence_en
  estado
}
class Reclamo {
  numero
  tipo
  estado
}

Sede "1" *-- "1..*" Sala
Sala "1" *-- "1..*" Asiento
Pelicula "1" -- "0..*" Funcion
Sala "1" -- "0..*" Funcion
Preventa "0..1" -- "1..*" Funcion
Pelicula "1" -- "0..*" Preventa
Funcion "1" *-- "1..*" AsientoFuncion
Asiento "1" -- "0..*" AsientoFuncion
Funcion "1" -- "0..*" Apartado
Apartado "1" *-- "1..10" ApartadoAsiento
ApartadoAsiento "0..*" -- "1" Asiento
AsientoFuncion "0..*" -- "0..1" Apartado : apartado por
AsientoFuncion "0..1" -- "0..1" Entrada : vendido a
Cuenta "0..1" -- "0..*" Apartado
Cuenta <|-- Personal
Personal "0..*" -- "0..1" Sede : opera en
Cuenta "0..1" -- "0..*" Compra
Compra "0..1" -- "0..1" Apartado : nace de
Compra "1" *-- "1..10" CompraItem
Compra "1" -- "0..*" IntentoPago
IntentoPago "1" -- "0..*" Reembolso
Compra "0..1" -- "0..*" Entrada
CompraItem "0..*" -- "1" TipoEntrada
Entrada "0..*" -- "1" Funcion
Entrada "0..*" -- "1" Asiento
Entrada "0..1" -- "0..1" Entrada : reemplaza a
Entrada "1" -- "0..*" Validacion
Dispositivo "1" -- "0..*" Validacion
Entrada "1" -- "0..*" OfertaReventa
OfertaReventa "0..1" -- "0..1" Compra : vendida en
Compra "1" -- "0..*" Comprobante
Reembolso "0..1" -- "0..1" Comprobante : nota de crédito
VersionPrecios "1" *-- "1..*" PrecioBase
VersionPrecios "1" *-- "0..*" ReglaPrecio
PrecioBase "0..*" -- "1" Sede
Apartado "0..*" -- "1" VersionPrecios : precio congelado con
TurnoCaja "0..1" -- "0..*" Compra
Personal "1" -- "0..*" TurnoCaja
Cortesia "0..1" -- "1..*" Entrada
Cortesia "0..*" -- "1..*" Funcion
SolicitudAprobacion "0..1" -- "0..1" Cortesia
SolicitudAprobacion "0..1" -- "0..1" VersionPrecios
Compra "1" -- "0..*" OpcionCancelacion
Cuenta "0..1" -- "0..*" Reclamo
@enduml
```

Lectura de las multiplicidades clave:

- Un `AsientoFuncion` está, a lo sumo, en **un** apartado y vendido a **una** entrada (RNF-FIA-01).
- Una `Compra` tiene de 1 a 10 ítems (RN-10) y cero o más intentos de pago, de los cuales **a lo sumo uno aprobado** (RN-24).
- Una `Compra` de taquilla puede no tener `Cuenta` (RN-26).
- Una `Entrada` nace de una compra **o** de una cortesía, nunca de ambas.

## 2. Estados de la sección 7 de los requerimientos

Las tablas de transición son **cerradas**: toda transición que no aparece está prohibida y debe responder `ESTADO_INVALIDO`. Cada transición se implementa como una función de `dominio.py` del módulo dueño y como un `UPDATE … WHERE estado = <origen>` (si no actualiza ninguna fila, la transición no ocurrió).

### 2.1 Asiento en una función (7.1) · dueño: `inventario`

```plantuml
@startuml estado_asiento
[*] --> libre
libre --> apartado : apartar [todos los pedidos libres]
apartado --> vendido : compra completada
apartado --> libre : apartado vence / cliente cancela / compra fallida
vendido --> libre : reembolso o cancelación (RN-30)
libre --> bloqueado : bloquear (operaciones)
bloqueado --> libre : desbloquear (operaciones)
@enduml
```

| De | A | Disparador | Condición | Efecto adicional |
|---|---|---|---|---|
| `libre` | `apartado` | `inventario.apartar` | Todos los asientos pedidos están `libre`; reglas RN-10, RN-11, RN-12, S-14; la función admite venta por ese canal | `version += 1`; evento en vivo `asientos.cambiados` |
| `apartado` | `vendido` | `inventario.marcar_vendidos` | El apartado es el dueño del asiento y la compra pasa a `completada` en la misma transacción | Guarda `entrada_id` |
| `apartado` | `libre` | Trabajo `expirar_apartados`, `DELETE /apartados/{id}`, compra `fallida` | — | `apartado.estado` pasa a `vencido`, `cancelado` o `fallido` |
| `vendido` | `libre` | Reembolso que anula la entrada (RN-30) | La función no ha empezado | Limpia `entrada_id` |
| `libre` | `bloqueado` | Operaciones (RF-OPE-03) o cortesía masiva pendiente (S-25) | — | Guarda `motivo_bloqueo` |
| `bloqueado` | `libre` | Operaciones, o resolución de la cortesía | — | — |

Casos que **no** cambian el estado: en una reventa vendida el asiento sigue `vendido` y solo cambia `entrada_id` (`inventario.reasignar_entrada`). En cortesías y cambios de función el asiento recorre `libre → apartado → vendido` dentro de una sola transacción con un apartado técnico (`apartado.canal = 'interno'`).

### 2.2 Entrada (7.2) · dueño: `entradas`

```plantuml
@startuml estado_entrada
[*] --> vigente : emitida
vigente --> usada : validada en puerta
vigente --> en_reventa : oferta publicada
en_reventa --> vigente : oferta retirada / función inicia sin venta
en_reventa --> anulada : oferta vendida
vigente --> anulada : reembolso / cancelación de la función
vigente --> vencida : la función terminó sin ingreso
usada --> [*]
anulada --> [*]
vencida --> [*]
@enduml
```

| De | A | Disparador | Condición |
|---|---|---|---|
| — | `vigente` | Compra `completada`, cortesía emitida, reventa vendida (entrada del comprador), cambio de función | — |
| `vigente` | `usada` | Validación de tipo `ingreso` aceptada | Ventana de ingreso abierta (RN-36) |
| `vigente` | `en_reventa` | `POST /reventas` | RN-31: tipo `adulto`, no cortesía, función no iniciada |
| `en_reventa` | `vigente` | Oferta `retirada` o `expirada` | — |
| `en_reventa` | `anulada` | Oferta `vendida` | Motivo `revendida` |
| `vigente` | `anulada` | Reembolso (RN-30) o cancelación de la función | Motivo `reembolso` o `funcion_cancelada` |
| `vigente` | `vencida` | Trabajo `vencer_entradas` | `funcion.termina_en ≤ ahora` |

Si se cancela una función con una entrada `en_reventa`, la entrada recorre `en_reventa → vigente → anulada` en la misma transacción (CB-06). Una salida temporal y un reingreso **no** cambian el estado (`usada`); solo cambian `entrada.fuera`.

### 2.3 Compra (7.3) · dueño: `compras`

```plantuml
@startuml estado_compra
[*] --> iniciada
iniciada --> cobrada : pago aprobado
cobrada --> completada : entradas emitidas
iniciada --> fallida : pago rechazado (definitivo)
iniciada --> expirada : vence el apartado sin pago
cobrada --> reembolsando : no se pueden emitir las entradas
reembolsando --> reembolsada : reembolso confirmado
completada --> reembolsada : cancelación del cliente o del cine,\nreembolso confirmado
completada --> [*]
fallida --> [*]
expirada --> [*]
reembolsada --> [*]
@enduml
```

| De | A | Disparador | Condición |
|---|---|---|---|
| — | `iniciada` | `POST /compras` o `POST /reventas/{id}/compras` | Apartado `activo` (o reserva de oferta) |
| `iniciada` | `cobrada` | `compras.procesar_resultado_pago` con intento `aprobado` (llega por respuesta, aviso o conciliación) | — |
| `cobrada` | `completada` | Paso de emisión, en una transacción | El apartado sigue `activo` y todos sus asientos siguen `apartado` por él (o la oferta sigue `publicada` y reservada por esta compra) |
| `cobrada` | `reembolsando` | Paso de emisión | La condición anterior no se cumple (asientos liberados, función cancelada, oferta retirada) |
| `iniciada` | `fallida` | Rechazo no reintentable, o rechazo número `pago_max_intentos` (S-10) | — |
| `iniciada` | `expirada` | Trabajo `expirar_apartados`, o el cliente cancela el apartado | **Ningún** intento de pago `en_proceso` |
| `reembolsando` | `reembolsada` | Evento `reembolso.completado` | El reembolso cubre el total cobrado |
| `completada` | `reembolsada` | Evento `reembolso.completado` de motivo `cancelacion_cliente`, `cancelacion_funcion` o `manual_reclamo` (**nunca** `pago_a_vendedor_reventa`) | Todas las entradas de la compra quedaron `anulada` por reembolso o por cancelación de la función (tabla de E09 §5.8). Una compra de origen `regularizacion` no tiene entradas propias: basta con que el reembolso cubra el total |

Reglas derivadas (obligatorias):

1. **Una compra no sale de `iniciada` mientras tenga un intento `en_proceso`.** Si el apartado vence, los asientos se liberan al agotar la gracia (S-11), pero la compra espera a que la conciliación resuelva el intento: si resulta `rechazado` → `expirada`; si resulta `aprobado` → `cobrada` → `reembolsando` → `reembolsada`. Así ningún cobro queda fuera de la máquina de estados (RN-23).
2. `cobrada` es un estado **de paso**: el trabajo `conciliar_pagos` retoma toda compra que lleve más de 30 s en `cobrada`.
3. Los estados finales son `completada`, `reembolsada`, `fallida` y `expirada` (RN-23).

### 2.4 Función (7.4) · dueño: `catalogo`

```plantuml
@startuml estado_funcion
[*] --> programada
programada --> en_venta : llega venta_desde [sin preventa]
programada --> en_preventa : abre su preventa
en_venta --> en_curso : llega inicia_en
en_preventa --> en_curso : llega inicia_en
en_curso --> finalizada : llega termina_en
programada --> cancelada : operaciones cancela
en_venta --> cancelada : operaciones cancela
en_preventa --> cancelada : operaciones cancela
finalizada --> [*]
cancelada --> [*]
@enduml
```

| De | A | Disparador |
|---|---|---|
| `programada` | `en_venta` | Trabajo `actualizar_estados_funcion`: `venta_desde ≤ ahora` y `preventa_id IS NULL` |
| `programada` | `en_preventa` | Trabajo `admitir_fila` (cada 1 s, no `actualizar_estados_funcion`): tiene preventa y `preventa.inicia_en ≤ ahora` (E09 §6.3) |
| `en_venta`, `en_preventa` | `en_curso` | `inicia_en ≤ ahora` |
| `en_curso` | `finalizada` | `termina_en ≤ ahora`. El aforo vuelve a 0 al pasar `ocupa_sala_hasta` (RN-38) |
| `programada`, `en_venta`, `en_preventa` | `cancelada` | `POST /admin/funciones/{id}/cancelacion` o `/reprogramacion` (S-20). Publica `funcion.cancelada` |

Quién puede vender según estado y hora (RN-06):

| Canal | Estados | Ventana |
|---|---|---|
| Web y reventa | `en_venta`, `en_preventa` | `ahora < inicia_en` |
| Taquilla | `en_venta`, `en_preventa`, `en_curso` | `ahora ≤ inicia_en + taquilla_venta_hasta_min` |

### 2.5 Oferta de reventa (7.5) · dueño: `reventa`

```plantuml
@startuml estado_oferta
[*] --> publicada
publicada --> vendida : compra de reventa completada
publicada --> retirada : el vendedor la retira / función cancelada
publicada --> expirada : inicio de la función
vendida --> [*]
retirada --> [*]
expirada --> [*]
@enduml
```

| De | A | Disparador | Efecto sobre la entrada |
|---|---|---|---|
| — | `publicada` | `POST /reventas` | `vigente → en_reventa` |
| `publicada` | `vendida` | Finalizador de reventa al completar la compra del comprador | Original: `en_reventa → anulada`; se emite una entrada nueva `vigente` al comprador |
| `publicada` | `retirada` | `DELETE /reventas/{id}` (sin reserva vigente) o suscriptor de `funcion.cancelada` | `en_reventa → vigente` |
| `publicada` | `expirada` | Trabajo `expirar_ofertas_reventa` cuando `funcion.inicia_en ≤ ahora` | `en_reventa → vigente` |

Una oferta `publicada` puede estar **reservada** por una compra en curso (`reserva_compra_id`, `reserva_vence_en`): es un atributo, no un estado.

## 3. Estados auxiliares (no están en los requerimientos; son internos)

| Entidad | Transiciones |
|---|---|
| Apartado | `activo → convertido` (compra completada) · `activo → vencido` (trabajo) · `activo → cancelado` (cliente o cajero) · `activo → fallido` (compra fallida) |
| Intento de pago | `en_proceso → aprobado` · `en_proceso → rechazado`. El efectivo nace `aprobado`. Nunca se marca `rechazado` por falta de respuesta: solo por rechazo explícito de la pasarela o porque la pasarela confirma que el cargo no existe |
| Reembolso | `pendiente → en_proceso → completado` · `en_proceso → pendiente` (falla reintentable) · `pendiente → pendiente_en_taquilla → completado` (efectivo) · `en_proceso → requiere_revision` (10 fallas; avisa a finanzas) |
| Preventa | `programada → abierta → agotada` · `abierta → cerrada` · `agotada → cerrada` |
| Versión de precios | `borrador → aprobada` (sin cambio grande) · `borrador → pendiente_aprobacion → aprobada` o `rechazada` · `rechazada → borrador` (al editarla) |
| Comprobante | `pendiente → emitido` · `pendiente → rechazado` (el proveedor lo rechaza; avisa a finanzas) |

## 4. Invariantes del dominio

Deben cumplirse siempre, con cualquier carga y con cualquier falla. Cada uno tiene una consulta SQL en [V03](../verificacion/V03-entorno-y-soporte-de-pruebas.md) §5 que debe devolver cero filas.

| ID | Invariante | Requerimiento |
|---|---|---|
| INV-01 | Por cada (función, asiento) hay a lo sumo una entrada en `vigente`, `en_reventa` o `usada` | RNF-FIA-01 |
| INV-02 | Un asiento está `vendido` si y solo si su `entrada_id` apunta a una entrada viva de ese asiento y función | RN-09 |
| INV-03 | Un asiento está `apartado` si y solo si su `apartado_id` apunta a un apartado `activo` de esa función | RN-12 |
| INV-04 | Una compra tiene a lo sumo un intento de pago `aprobado` | RN-24 |
| INV-05 | Todo intento `aprobado` hace más de 5 min pertenece a una compra `completada`, `reembolsando` o `reembolsada` | RNF-FIA-06 |
| INV-06 | Toda compra `completada` de origen `venta` tiene tantas entradas emitidas como ítems, y su total es la suma de los precios de los ítems | RN-23 |
| INV-07 | La suma de reembolsos no rechazados de un intento no supera el monto del intento | RN-27 |
| INV-08 | Toda compra `reembolsada` tiene reembolsos `completado` y ninguna entrada `vigente` ni `en_reventa` | RN-30 |
| INV-09 | Ninguna compra lleva más de 15 min en `iniciada`, `cobrada` o `reembolsando` (salvo reembolso `pendiente_en_taquilla` o `requiere_revision`) | RN-23 |
| INV-10 | Todo precio de ítem es mayor que 0 y múltiplo de 50 céntimos | RF-GER-03, RN-14 |
| INV-11 | A lo sumo un apartado `activo` por (función, cuenta) | RN-12 |
| INV-12 | Dos funciones no canceladas de la misma sala no se cruzan (incluida la limpieza) | RN-02 |
| INV-13 | Una oferta está `publicada` si y solo si su entrada está `en_reventa` | RN-33 |
| INV-14 | Las cortesías emitidas de una función no superan el cupo | RN-20 |
| INV-15 | En toda solicitud `aprobada`, el aprobador es distinto del solicitante | Sección 8 |
| INV-16 | `aforo_funcion.dentro = ingresos + reingresos − salidas` y nunca es negativo | RN-38 |
| INV-17 | La cadena de hash de `auditoria` es íntegra | RF-ADM-03 |
| INV-18 | Toda entrada `usada` tiene al menos una validación `ingreso` aceptada | RN-37 |
