# E09 · Reglas y algoritmos

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> Define **exactamente** cómo se calcula y en qué orden se hace cada cosa en los temas difíciles. La teoría y las alternativas están en [A03](../aprendizaje/A03-temas-dificiles.md).
> Notación: `T:` = una transacción de base de datos. `ahora` = `Reloj.ahora()`. Los parámetros en `código` son claves de E02 §10.

## 1. Dinero

1. En memoria y en la base, el dinero es un entero de céntimos. Los cálculos intermedios usan `decimal.Decimal`; **nunca `float`**.
2. `redondear_050(x)` = múltiplo de 50 céntimos más cercano a `x`, con empate hacia arriba (S-04): `int((x / 50).quantize(1, ROUND_HALF_UP)) * 50`.
3. `redondear_centimo(x)` = entero más cercano, empate hacia arriba.
4. IGV (S-08): `base = redondear_centimo(total / 1.18)`; `igv = total − base`.
5. Texto ↔ céntimos: `"18.50"` ↔ `1850`. Se rechaza (`VALIDACION`) todo texto que no cumpla `^\d{1,7}\.\d{2}$`.

## 2. Motor de precios (RN-13 a RN-16, RF-GER-01 a 08)

### 2.1 Entradas

| Dato | Origen |
|---|---|
| `funcion` (sede, formato, `inicia_en`) | `catalogo` |
| `clase_precio` del asiento | `asiento.clase_precio` |
| `ocupacion_actual` ∈ [0, 1] | `(vendidos + apartados) / (capacidad − bloqueados)` de la función, en este instante. Si `capacidad − bloqueados = 0`, vale 1 |
| `ocupacion_esperada` ∈ [0, 1] o `None` | Último `pronostico_funcion` de la función; `None` si no hay |
| Versión de precios | La vigente en `ahora` (E06 §4) |
| Tipos de entrada activos | `tipo_entrada` |

### 2.2 Cuándo aplica una regla

Una regla activa aplica si se cumplen **todas** sus condiciones no nulas (una condición `null` no restringe):

| Condición | Se cumple si |
|---|---|
| `dias_semana` | El día de `inicia_en` en hora de Lima (1 = lunes … 7 = domingo) está en la lista |
| `hora_desde`, `hora_hasta` (`"HH:MM"`) | `hora_desde ≤ hora de inicio < hora_hasta` (hora de Lima) |
| `ocupacion_actual_min`, `ocupacion_actual_max` | `min ≤ ocupacion_actual ≤ max` |
| `ocupacion_esperada_min`, `ocupacion_esperada_max` | Hay pronóstico **y** `min ≤ ocupacion_esperada ≤ max`. Sin pronóstico, la regla **no aplica** |
| `sede_ids`, `formatos`, `clases_precio` | El valor de la función o del asiento está en la lista |

### 2.3 Cálculo

```
calcular_precios(funcion, clase_precio, ocupacion_actual, ocupacion_esperada, version, tipos):
  pb = version.precio_base[funcion.sede_id, funcion.formato, clase_precio]     # si no existe → PRECIO_INVALIDO
  aplicables = reglas activas de la versión que aplican, ordenadas por (prioridad, id)
  factor = Π (1 + r.ajuste_pct / 100) para r en aplicables                     # RN-13, S-06
  factor_minimo = 1 − version.tope_descuento_pct / 100
  tope_aplicado = factor < factor_minimo
  si tope_aplicado: factor = factor_minimo                                     # RF-GER-04
  bruto = pb.monto_centimos × factor
  acotado = min(max(bruto, pb.piso_centimos), pb.techo_centimos)               # RN-14
  adulto = redondear_050(acotado)          # sigue dentro de [piso, techo]: ambos son múltiplos de 50
  para cada tipo t activo:
      precio[t] = redondear_050(adulto × (1 − t.descuento_pct / 100))          # S-05
      si precio[t] ≤ 0: lanzar PRECIO_INVALIDO                                 # RF-GER-03
  devolver precio, detalle
```

Ejemplo (Lima, 2D regular, base 18,00, piso 9,00, techo 30,00; reglas −30 % y −40 %; tope 50 %): factor = 0,7 × 0,6 = 0,42 → tope → 0,50 → bruto 9,00 → adulto **9,00** → niño (−30 %) 6,30 → **6,50**.

Propiedades que deben cumplirse para cualquier entrada válida (se prueban con pruebas basadas en propiedades y con mutación):

| ID | Propiedad |
|---|---|
| P1 | `piso ≤ adulto ≤ techo` |
| P2 | `adulto ≥ redondear_050(base × (1 − tope/100))` salvo que el piso sea mayor |
| P3 | Todo precio es > 0 y múltiplo de 50 céntimos |
| P4 | `precio[t] ≤ adulto` para todo tipo |
| P5 | Sin reglas aplicables, `adulto = base` |
| P6 | El resultado no depende del orden en que se guardaron las reglas |
| P7 | Añadir una regla de descuento nunca sube el precio; añadir un recargo nunca lo baja |

### 2.4 `detalle_precio` (se guarda en el apartado y en el ítem)

```json
{ "version_precios_id": "…", "base_centimos": 1800, "piso_centimos": 900, "techo_centimos": 3000,
  "reglas": [ { "id": "…", "nombre": "Lunes a miércoles", "ajuste_pct": "-30.00" } ],
  "factor": "0.50", "tope_aplicado": true, "limite_aplicado": null,
  "ocupacion_actual": "0.18", "ocupacion_esperada": "0.22", "adulto_centimos": 900 }
```

### 2.5 Validación al guardar y al publicar una versión (RF-GER-03)

Se rechaza con `PRECIO_INVALIDO` (lista completa en `datos.errores`) si:

1. Algún `monto`, `piso` o `techo` no es múltiplo de 0,50, o `piso < 0,50`, o no se cumple `piso ≤ monto ≤ techo`.
2. Falta el precio base de una combinación (sede, formato, clase) que existe en las salas: 2D-`regular` en toda sede con salas `regular` o `3d`; 3D-`regular` en toda sede con salas `3d`; 2D-`prime` en toda sede con salas `prime`.
3. Algún `ajuste_pct` está fuera de (−100, 200] o es 0.
4. Para algún precio base y algún tipo de entrada activo, `redondear_050(piso × (1 − descuento/100)) ≤ 0` (peor caso posible).
5. Alguna condición tiene formato inválido (día fuera de 1–7, `min > max`, ocupación fuera de [0, 1]).

Con estas validaciones, **ninguna combinación de reglas puede producir un precio ≤ 0** (CB-05): el factor nunca baja del tope, el resultado nunca baja del piso, y el piso con el mayor descuento se verificó al publicar.

### 2.6 Cuándo exige aprobación (RN-21, S-07)

Al publicar, se compara el borrador con la versión que estará vigente en `vigente_desde`. Es un **cambio grande** si:

- algún precio base cambia más de `cambio_precio_umbral_aprobacion_pct` en valor relativo: `|nuevo − anterior| / anterior × 100 > 30`; o
- el `ajuste_pct` de alguna regla cambia en más de 30 puntos. Las reglas se emparejan por `id` (al copiar una versión se conservan los `id`); una regla nueva se compara contra 0 y una eliminada, contra 0.

Con cambio grande: la versión pasa a `pendiente_aprobacion`, se crea la `solicitud_aprobacion` y la respuesta es `202 REQUIERE_APROBACION`. Al aprobarse (otro gerente): `aprobada` con sus fechas. Sin cambio grande: pasa directo a `aprobada`. Todo queda en `auditoria`.

### 2.7 Cuándo se calcula (RF-GER-07, RN-16)

- Al **consultar** una función o un mapa: se calcula en el momento (no se guarda).
- Al **apartar**: se calcula una vez por clase de precio presente en la selección y se guarda en `apartado_asiento`. Desde ahí el precio es fijo para ese apartado.
- Si el apartado vence y el cliente vuelve a elegir, se calcula de nuevo.

## 3. Reglas de selección de asientos (RN-10, RN-11, RN-12, S-14)

Se evalúan en `inventario.apartar`, en este orden; la primera que falla determina el error.

1. **Cantidad:** 1 ≤ n ≤ `max_asientos_por_compra` (o el de la preventa) → `LIMITE_ASIENTOS`.
2. **Límite por cuenta en preventa** (S-35): entradas vivas de la cuenta en funciones de la misma película con preventa + n ≤ `max_asientos_por_cuenta` → `LIMITE_ASIENTOS` (`datos.disponibles`).
3. **Asientos restringidos** (S-14): una `acompanante` exige que su `pareja_asiento_id` esté en la misma selección → `ASIENTO_RESTRINGIDO`.
4. **Disponibilidad** (§4) → `ASIENTO_NO_DISPONIBLE`.
5. **Asiento aislado** (RN-11) → `ASIENTO_AISLADO`.
6. **Un apartado activo por función** (RN-12) → `APARTADO_ACTIVO_EXISTENTE`.

### 3.1 Asiento aislado (RN-11, S-13)

Definiciones:

- **Segmento:** asientos de una misma fila con `columna` consecutiva. Un hueco en `columna` es un pasillo y separa segmentos.
- **Ocupado:** todo asiento que no está `libre`, más los de la selección actual.
- **Aislado por la selección:** asiento `libre` cuyos dos vecinos dentro del segmento están ocupados o no existen (borde), y al menos uno de esos vecinos pertenece a la selección actual.

```
aislados = [a para cada segmento tocado por la selección, para cada asiento a aislado por la selección]
si aislados está vacío: permitir
# Excepción "no existe otra combinación" (S-13):
para cada segmento con aislados:
    k = número de asientos de la selección en ese segmento
    existe_alternativa = hay en la función (estado previo a la selección) un tramo de asientos libres
                         contiguos de longitud L con L == k o L ≥ k + 2
    si existe_alternativa: rechazar con ASIENTO_AISLADO (datos.asientos_aislados)
permitir
```

La comprobación lee los vecinos sin bloquearlos: dos selecciones simultáneas en la misma fila pueden, en casos raros, dejar juntas un asiento aislado. Es aceptable: RN-11 es una regla comercial, no un invariante de seguridad.

## 4. Apartar, liberar y expirar (RF-CLI-05, RNF-FIA-01)

### 4.1 Apartar

```
compras.apartar(usuario, funcion_id, asiento_ids):
  funcion vendible por el canal (E05 §2.4)                          → VENTA_CERRADA
  web: fila.verificar_pase(ambito, cuenta)                          → PASE_REQUERIDO
       antifraude.verificar_limite('apartar', cuenta)               → LIMITE_DE_PETICIONES
  taquilla: caja.turno_abierto(cajero)                              → TURNO_CAJA_REQUERIDO
  reglas 1 a 3 de §3
  T:
    filas = SELECT asiento_id FROM asiento_funcion
            WHERE funcion_id = :f AND asiento_id = ANY(:ids) AND estado = 'libre'
            ORDER BY asiento_id FOR UPDATE SKIP LOCKED                      -- consulta Q2
    si len(filas) < len(ids): ROLLBACK → ASIENTO_NO_DISPONIBLE(los que faltan)
    regla 5 (asiento aislado)
    INSERT apartado (activo, vence_en = ahora + apartado_duracion_seg)
        -- si viola apartado_activo_*_uq → APARTADO_ACTIVO_EXISTENTE
    precios por clase_precio (§2.3) → INSERT apartado_asiento
    UPDATE asiento_funcion SET estado = 'apartado', apartado_id = :a, version = version + 1, actualizado_en = :ahora
        WHERE funcion_id = :f AND asiento_id = ANY(:ids) AND estado = 'libre'
        -- debe afectar exactamente len(ids) filas
    outbox apartado.creado
  COMMIT
  vivo.publicar('funcion:<f>', 'asientos.cambiados', cambios)
  web: fila.extender_cupo(ambito, cuenta, apartado.vence_en + pago_gracia_seg)
```

Por qué gana exactamente uno (RNF-FIA-01): el bloqueo de fila hace que dos transacciones no puedan tener a la vez el mismo asiento; `SKIP LOCKED` hace que la que llega segunda **no espere**: ve el asiento como no disponible y responde `409` de inmediato; el `UPDATE … WHERE estado = 'libre'` y el índice único `entrada_viva_uq` son defensas adicionales. `ORDER BY asiento_id` evita interbloqueos entre selecciones que se solapan.

Consecuencia aceptada: si la transacción que tenía el bloqueo termina revirtiendo, quien fue rechazado pudo haber obtenido el asiento. El cliente lo ve libre de nuevo en ≤ 2 s y puede reintentar.

Las reglas 5 (asiento aislado) y 6 (un apartado por función) se comprueban **después** de bloquear. Si rechazan a quien tenía el bloqueo, nadie obtiene esa butaca en esa ronda: es correcto (no hay doble venta), pero una prueba de "gana exactamente 1" debe usar una butaca y unos usuarios que no puedan activar esas reglas (V01 §4.3).

### 4.2 Liberar

`inventario.liberar_apartado(apartado_id, motivo)`: `T:` apartado `activo → cancelado | vencido | fallido`; `UPDATE asiento_funcion SET estado = 'libre', apartado_id = NULL, version = version + 1 WHERE apartado_id = :a AND estado = 'apartado'`; outbox `apartado.liberado`. Después: evento en vivo.

### 4.3 Trabajo `expirar_apartados` (cada 5 s)

```
candidatos = SELECT id FROM apartado WHERE estado = 'activo' AND vence_en <= :ahora
             ORDER BY vence_en LIMIT 200                                     -- Q4, sin bloqueo
para cada candidato (una transacción por apartado; orden de bloqueo: compra → apartado):
  T:
    compra = SELECT … FROM compra WHERE apartado_id = :a FOR UPDATE          (puede no existir)
    apartado = SELECT … FOR UPDATE; si ya no está 'activo': saltar
    si compra y compra.estado = 'cobrada': saltar                            -- la emisión la retoma conciliar_pagos
    si compra y tiene un intento 'en_proceso':
        si ahora < apartado.vence_en + pago_gracia_seg: saltar               -- S-11
        liberar_apartado(a, 'vencido')                                       -- la compra sigue 'iniciada' (E05 §2.3 regla 1)
    si no:
        liberar_apartado(a, 'vencido')
        si compra y compra.estado = 'iniciada': compra → 'expirada' (motivo 'apartado_vencido'); outbox compra.expirada
  COMMIT → eventos en vivo
```

El mismo trabajo expira las compras de **reventa** y de **regularización** `iniciada` con `vence_en ≤ ahora` y sin intento en proceso (en reventa, libera la reserva de la oferta).

## 5. Compra y pago (RF-CLI-08, RF-SIS-01 a 03, RNF-FIA-02, RNF-FIA-06)

Principio: **el resultado de un cobro puede llegar por tres caminos** (la respuesta de la pasarela, su aviso, o la conciliación) y los tres llaman a la misma función idempotente. Cualquiera puede llegar primero, repetirse o no llegar.

### 5.1 `POST /compras/{id}/pagos` (medio `yape` o `tarjeta`)

```
T1:
  compra = SELECT … FOR UPDATE
  intento = intento con (compra_id, Idempotency-Key)
  si existe:
      huella distinta                → IDEMPOTENCIA_CONFLICTO
      estado 'en_proceso'            → responder 202 con la compra
      estado 'aprobado'/'rechazado'  → responder lo mismo que la primera vez
  compra.estado ≠ 'iniciada'         → ESTADO_INVALIDO
  hay otro intento 'en_proceso'      → ESTADO_INVALIDO
  ahora ≥ compra.vence_en            → APARTADO_VENCIDO
  cuenta con bloqueo de pagos        → PAGOS_BLOQUEADOS
  medio yape y total > yape_max_cargo_centimos → MONTO_EXCEDE_LIMITE
  cortacircuitos 'pasarela' abierto  → PASARELA_NO_DISPONIBLE (no se crea intento)
  INSERT intento_pago (id nuevo, estado 'en_proceso')
      -- violación de UNIQUE por petición simultánea con la misma clave → IDEMPOTENCIA_EN_CURSO
COMMIT
punto de falla: antes_de_cobrar
resultado = pasarela.crear_cargo(clave_idempotencia = intento.id, monto, medio, token, referencia = compra.codigo)
punto de falla: despues_de_cobrar
si el resultado es desconocido (tiempo agotado o error tras los reintentos de §5.4) o 'pendiente':
    responder 202 con la compra
procesar_resultado_pago(intento.id, resultado, origen = 'respuesta')
responder según el estado final (E07 §6.3)
```

### 5.2 `compras.procesar_resultado_pago(intento_id, resultado, origen)` — idempotente

```
T2:
  compra = SELECT … FOR UPDATE ; intento = SELECT … FOR UPDATE
  si intento.estado ≠ 'en_proceso': COMMIT; terminar                -- ya lo procesó otro camino
  si resultado.estado = 'aprobado':
      intento → 'aprobado' (referencia_pasarela, resuelto_por = origen)
      compra 'iniciada' → 'cobrada' ; outbox compra.cobrada
  si resultado.estado = 'rechazado':
      intento → 'rechazado' (motivo, reintentable) ; compra.rechazos += 1
      antifraude.registrar_fallo('pago', cuenta)
      si no reintentable o compra.rechazos ≥ pago_max_intentos:
          compra → 'fallida' ; liberar_apartado('fallido') ; outbox compra.fallida          -- S-10
      si no, y el apartado ya no está 'activo':
          compra → 'expirada' ; outbox compra.expirada
COMMIT
punto de falla: despues_de_registrar_cobro
si compra.estado = 'cobrada': compras.emitir(compra.id)
eventos en vivo: compra.actualizada
```

### 5.3 `compras.emitir(compra_id)` — idempotente

```
T3:
  compra = SELECT … FOR UPDATE ; si estado ≠ 'cobrada': terminar
  origen 'venta':
      apartado = SELECT … FOR UPDATE
      asientos = SELECT … FROM asiento_funcion WHERE apartado_id = :a AND estado = 'apartado'
                 ORDER BY asiento_id FOR UPDATE
      ok = apartado.estado = 'activo' y len(asientos) = len(items) y funcion.estado ≠ 'cancelada'
      si ok:
          entradas = entradas.emitir(compra, items)                 -- INSERT entrada; protegido por entrada_viva_uq
          inventario.marcar_vendidos(apartado, {asiento: entrada})  -- 'apartado' → 'vendido'; apartado → 'convertido'
          taquilla: caja.registrar_movimiento(turno, 'venta', medio, total)
          compra → 'completada' ; outbox compra.completada, entrada.emitida
      si no:
          compra → 'reembolsando' (motivo_fin)
          pagos.solicitar_reembolso(intento aprobado, total, 'falla_post_cobro', clave 'falla:<compra_id>')
          si apartado.estado = 'activo': liberar_apartado('fallido')
          outbox compra.reembolsando
  origen 'reventa': finalizador de §11.3
  origen 'regularizacion': cuerpo de §17.3
  punto de falla: durante_emision                                   -- dentro de T3: provoca ROLLBACK
COMMIT
punto de falla: despues_de_emitir
eventos en vivo: compra.actualizada, asientos.cambiados ; web: fila.liberar_cupo(ambito, cuenta)   -- S-40
```

**Efectivo** (taquilla): una sola transacción crea el intento (`medio = efectivo`, `pasarela = caja`, estado `aprobado`), pasa la compra a `cobrada` y ejecuta el cuerpo de T3. Valida `monto_recibido ≥ total`.

### 5.4 Llamadas a la pasarela: tiempos, reintentos y cortacircuitos (RF-SIS-03)

| Mecanismo | Regla |
|---|---|
| Tiempo límite | Conexión 3 s; respuesta 10 s; presupuesto total de la operación 10 s |
| Reintentos | Solo ante error de conexión, tiempo agotado o `5xx`. Hasta 2 reintentos con espera 0,5 s y 1,5 s (± 20 % aleatorio), siempre con la **misma** clave de idempotencia, y sin pasar del presupuesto total |
| Cortacircuitos `pasarela` | Estado compartido en Redis. **Cerrado → abierto:** 5 fallas consecutivas. **Abierto:** 30 s rechazando al instante con `PASARELA_NO_DISPONIBLE` y `Retry-After`. **Semiabierto:** deja pasar 1 llamada de prueba; éxito → cerrado; falla → abierto otros 30 s |
| Mensaje al usuario | "El sistema de pagos no responde. Tus asientos siguen apartados hasta las HH:MM. Vuelve a intentar en unos segundos." |
| Si Redis no responde | El cortacircuitos se considera cerrado (falla abierta) |

Un rechazo de negocio (`fondos_insuficientes`) **no** cuenta como falla del cortacircuitos.

### 5.5 Aviso de la pasarela: `POST /webhooks/pasarela/{pasarela}` (RF-SIS-02)

```
aviso = pasarela.verificar_aviso(cabeceras, cuerpo)          → 401 FIRMA_INVALIDA (se registra y se cuenta en métricas)
    -- la ventana de ± 300 s se evalúa con el reloj REAL (E03 §7.4), no con el Reloj de negocio
T: INSERT webhook_pasarela ON CONFLICT (pasarela, evento_id) DO NOTHING
   si ya existía y estaba procesado: responder 200
punto de falla: aviso_antes_de_procesar
según aviso.tipo:
   cargo.aprobado / cargo.rechazado:
       intento = intento_pago con id = aviso.cargo.clave_idempotencia
       si existe: procesar_resultado_pago(intento.id, resultado, origen = 'aviso')
       si no existe y está aprobado: pagos.registrar_pago_sin_compra(cargo)                (§5.7.1)
   reembolso.completado: pagos.confirmar_reembolso(clave_idempotencia)
marcar procesado_en ; responder 200
```

### 5.6 Puntos de falla (para RNF-FIA-02 y RNF-FIA-05)

| Nombre | Dónde | Qué simula |
|---|---|---|
| `antes_de_cobrar` | Tras T1, antes de llamar a la pasarela | El servidor cae sin haber cobrado |
| `despues_de_cobrar` | Tras la respuesta de la pasarela, antes de T2 | **El servidor cae después de cobrar** (CB-02) |
| `despues_de_registrar_cobro` | Tras T2, antes de T3 | Cae con la compra en `cobrada` |
| `durante_emision` | Dentro de T3, antes de confirmar | Error al emitir entradas |
| `despues_de_emitir` | Tras T3 | Cae antes de avisar al cliente |
| `aviso_antes_de_procesar` | En el manejador del aviso | Cae con el aviso recibido y sin procesar |
| `antes_de_reembolsar` | En `procesar_reembolsos`, antes de llamar a la pasarela | Cae sin haber reembolsado |
| `despues_de_reembolsar` | Tras la respuesta del reembolso, antes de registrar | Cae con el reembolso hecho y sin registrar |
| `outbox_antes_de_marcar` | En `despachar_outbox`, tras ejecutar los suscriptores | Entrega duplicada de un evento |

Acciones: `abortar` (lanza una excepción; la petición responde `500`), `matar` (termina el proceso con `os._exit(1)`), `demorar:<ms>`. Formato: `KC_FALLAS="despues_de_cobrar:matar,durante_emision:abortar"`; opcionalmente `:una_vez`.

### 5.7 Trabajo `conciliar_pagos` (cada 60 s) — RNF-FIA-06

```
A. Intentos 'en_proceso' con creado_en < ahora − 20 s:
     r = pasarela.consultar_cargo(clave_idempotencia = intento.id)
     r aprobado o rechazado            → procesar_resultado_pago(intento.id, r, 'conciliacion')
     r no existe y creado_en < ahora − 180 s → procesar como rechazado (motivo 'sin_cargo', no reintentable)
     r 'pendiente' o pasarela caída    → se reintenta en el siguiente ciclo
B. Compras 'cobrada' con cobrada_en < ahora − 30 s → compras.emitir(compra.id)
C. Cargos aprobados de los últimos 15 min (pasarela.listar_cargos):
     sin intento_pago correspondiente  → pagos.registrar_pago_sin_compra(cargo)                  (§5.7.1)
     con intento 'en_proceso'          → procesar_resultado_pago (cubre avisos perdidos)
```

#### 5.7.1 `pagos.registrar_pago_sin_compra(cargo)` — idempotente (RNF-FIA-06, CB-24)

Un cargo aprobado sin `intento_pago` no tiene compra a la que entregarle entradas, así que se **devuelve completo, de forma automática**:

```
T:
  INSERT diferencia_conciliacion (tipo 'pago_sin_compra', pasarela, referencia_pasarela = cargo.id,
                                  monto_pasarela_centimos = cargo.monto, estado 'abierta')
      ON CONFLICT (diferencia_abierta_uq) DO NOTHING ; si ya existía: terminar
  INSERT reembolso (motivo 'pago_sin_compra', compra_id NULL, intento_pago_id NULL, pasarela,
                    cargo_referencia = cargo.id, medio = cargo.medio, monto = cargo.monto,
                    diferencia_conciliacion_id, clave_idempotencia 'sin_compra:<pasarela>:<cargo.id>')
      ON CONFLICT (clave_idempotencia) DO NOTHING
  auditoria 'reembolso.creado' ; outbox conciliacion.diferencia_detectada, reembolso.solicitado
```

El reembolso lo envía `procesar_reembolsos` como cualquier otro. Al completarse, en la misma transacción, la diferencia pasa a `resuelta` con `resolucion = 'reembolsado automáticamente'` y `resuelta_por = NULL`. Finanzas lo ve en su bandeja, pero no tiene que hacer nada. No se emite nota de crédito: nunca hubo comprobante.

Tiempo máximo hasta detectar un pago aprobado sin entrada: 20 s + 60 s (ciclo) ≈ 80 s; con la pasarela caída, hasta que se recupere. Meta: ≤ 5 min.

`conciliacion_diaria` (03:00): compara **todos** los cargos y reembolsos del día anterior, en ambos sentidos, y crea diferencias `pago_sin_compra`, `compra_sin_pago`, `monto_distinto`, `reembolso_sin_registro`, `reembolso_no_ejecutado` (RF-FIN-01).

### 5.8 Reembolsos

`pagos.solicitar_reembolso(intento, monto, motivo, entradas, clave)`: `T:` bloquea el `intento_pago`; verifica `Σ reembolsos previos + monto ≤ intento.monto_centimos` (INV-07); `INSERT reembolso (…, pasarela = intento.pasarela, cargo_referencia = intento.referencia_pasarela) ON CONFLICT (clave_idempotencia) DO NOTHING`; `auditoria.registrar('reembolso.creado')`; outbox `reembolso.solicitado`.

Trabajo `procesar_reembolsos` (cada 30 s), por cada reembolso `pendiente` con `proximo_intento_en ≤ ahora`:

```
medio 'efectivo': estado → 'pendiente_en_taquilla' ; terminar (lo completa un cajero: E07 §6)
T: estado → 'en_proceso' ; intentos += 1
punto de falla: antes_de_reembolsar
r = pasarela.crear_reembolso(clave_idempotencia = reembolso.id, referencia_pasarela = reembolso.cargo_referencia, monto)
punto de falla: despues_de_reembolsar
éxito: T: estado → 'completado' ; si motivo 'pago_sin_compra': diferencia → 'resuelta' (§5.7.1) ; outbox reembolso.completado
falla reintentable: estado → 'pendiente' ; proximo_intento_en = ahora + min(30 s × 2^intentos, 1 h)
intentos ≥ 10: estado → 'requiere_revision' ; notificar a finanzas
```

Los reembolsos `en_proceso` con más de 2 min (el proceso cayó a mitad) se consultan con `pasarela.consultar_reembolso(clave)`: si existe, se completan; si no, vuelven a `pendiente`.

Suscriptor de `reembolso.completado` en `compras` (publica `compra.reembolsada` cuando cambia el estado):

| Motivo del reembolso | Efecto en la compra |
|---|---|
| `pago_sin_compra` | Ninguno (no hay compra) |
| `pago_a_vendedor_reventa` | **Ninguno.** La compra del vendedor sigue `completada`: su entrada se vendió, no se le devolvió (7.3 solo pasa a `reembolsada` por cancelación o falla) |
| `falla_post_cobro` | `reembolsando` → `reembolsada` |
| `cancelacion_cliente`, `cancelacion_funcion`, `manual_reclamo` | `completada` → `reembolsada` **solo si** todas las entradas de la compra están `anulada` con motivo `reembolso` o `funcion_cancelada` (ninguna `vigente`, `en_reventa`, `usada`, `vencida` ni `revendida`). Si queda alguna de otra clase, la compra sigue `completada`. Una compra de origen `regularizacion` (sin entradas propias) pasa a `reembolsada` cuando su reembolso cubre el total |

## 6. Fila virtual (RF-CLI-06, RNF-ESP-01 a 05, RNF-REN-06, RN-40 a RN-42)

Todo el estado está en Redis (E02 §13). Cada operación es **un script Lua** (atómico). Los tiempos se pasan como argumento (`ahora_ms` del `Reloj`).

### 6.1 Ámbitos

- `fila.ambito_de(funcion)`: si la función tiene preventa en estado `programada`, `abierta` o `agotada` → `preventa-<id>`; en otro caso (`cerrada` o sin preventa) → `general`.
- `general`: siempre `abierta`, `ritmo = fila_ritmo_general_por_min`, `max_activos = fila_max_activos`.
- **Entre todos los ámbitos** nunca hay más de `fila_max_activos` activos: el cupo de un ámbito es `min(su max_activos, fila_max_activos − activos de los demás ámbitos)`.

### 6.2 `unirse(ambito, cuenta, ahora_ms)` — `POST /filas/{ambito}/turnos`

```
abrir_si_corresponde(ahora_ms)              -- §6.3
est = HGETALL estado
est.estado = 'agotada'                      → devolver AGOTADA           (API: 409 FILA_AGOTADA)
ord = HGET turnos cuenta
si ord:
    ZSCORE activos cuenta > ahora_ms        → devolver ADMITIDO(ord, vencimiento)
    ZSCORE espera cuenta existe             → devolver EN_ESPERA(ord)
    -- pase vencido o consumido: recibe un turno nuevo al final (RN-41)
est.estado = 'programada':  SADD previa cuenta → devolver ANTES_DE_APERTURA
ord = INCR seq ; HSET turnos cuenta ord
si ZCARD espera = 0 y hay cupo y est.fichas ≥ 1:                         -- vía rápida: nadie espera
    est.fichas −= 1 ; ZADD activos (ahora_ms + pase_ms) cuenta ; admitidos_hasta = ord
    devolver ADMITIDO(ord, vencimiento)
ZADD espera ord cuenta
devolver EN_ESPERA(ord)
```

### 6.3 `abrir_si_corresponde(ambito, ahora_ms)` — subrutina común

La apertura **no** depende de un trabajo periódico: la ejecuta, al comienzo, **todo** script de la fila (`unirse`, la consulta de `GET …/turnos/mio` y `tick`). Así, la primera operación con `ahora_ms ≥ abre_en_ms` abre la fila de forma atómica, y nadie que llegue después de la hora de apertura entra al sorteo.

```
si estado ≠ 'programada' o ahora_ms < abre_en_ms: terminar
mientras SPOP previa devuelva una cuenta (SPOP extrae al azar):          -- RN-40: orden aleatorio
    ord = INCR seq ; HSET turnos cuenta ord ; ZADD espera ord cuenta
HSET estado: estado = 'abierta', fichas = 0, ultimo_tick_ms = ahora_ms
```

Quien llega después de abrir recibe `INCR seq` directamente: orden de llegada estricto. Con 20 000 cuentas en `previa`, el sorteo es un solo script de unos milisegundos.

PostgreSQL se pone al día en el trabajo `admitir_fila` (cada 1 s), **antes** del `tick` de esa preventa: `T:` `preventa` `programada → abierta`; sus funciones `programada → en_preventa`. Como la apertura deja `fichas = 0` y solo `tick` admite, nadie recibe un pase antes de que sus funciones estén `en_preventa` en PostgreSQL.

### 6.4 `tick(ambito, ahora_ms, ritmo_por_min, cupo, en_pausa)` — trabajo `admitir_fila`, cada 1 s

```
abrir_si_corresponde(ahora_ms)                                           -- §6.3
si estado ≠ 'abierta': terminar
ZREMRANGEBYSCORE activos −inf ahora_ms                                   -- vencen los pases
dt = min(ahora_ms − ultimo_tick_ms, 5000)
fichas = min(fichas + ritmo_por_min × dt / 60000, max(ritmo_por_min / 6, 1))   -- ráfaga máxima: 10 s de ritmo
n = min(piso(fichas), cupo − ZCARD activos, ZCARD espera)
si en_pausa: n = 0
si n > 0:
    lote = ZPOPMIN espera n
    para cada (cuenta, ord) del lote: ZADD activos (ahora_ms + pase_ms) cuenta
    fichas −= n ; admitidos_hasta = mayor ord del lote
si ZCARD espera = 0: admitidos_hasta = valor de seq
ultimo_tick_ms = ahora_ms
```

El trabajo lee `ritmo_admision_por_min` de `preventa` en cada ciclo: un cambio por `PUT /admin/preventas/{id}/ritmo` aplica en ≤ 2 s (RNF-ESP-02). Precisión: la cubeta de fichas entrega `ritmo × t` admisiones ± 1 por ciclo; error < 10 % en cualquier ventana de 1 min mientras haya gente esperando y cupo.

### 6.5 Agotado y pausa (RN-42, RNF-ESP-04)

En cada ciclo, para cada preventa `abierta`:

```
(libres, apartados) = inventario.disponibilidad(funciones de la preventa)
libres = 0 y apartados = 0  → preventa → 'agotada' (PostgreSQL y Redis) ; outbox preventa.agotada
libres = 0 y apartados > 0  → en_pausa = true   (nadie más entra hasta que se libere o se venda todo)
en otro caso                → en_pausa = false
```

Presupuesto del aviso de agotado: detección ≤ 1 s + caché del estado ≤ 1 s + sondeo ≤ 7 s = **≤ 9 s**.

### 6.6 Pase y cupo

| Operación | Efecto en Redis |
|---|---|
| `verificar_pase(ambito, cuenta)` | `ZSCORE activos cuenta > ahora_ms` |
| `extender_cupo(ambito, cuenta, hasta)` (al apartar) | `ZADD activos GT <hasta_ms> cuenta` (solo sube) |
| `liberar_cupo(ambito, cuenta)` (compra en estado final) | `ZREM activos cuenta` |

Si Redis no responde: en un ámbito de **preventa** se responde `503` con `Retry-After: 5` (falla cerrada; RNF-ESP-05); en `general`, `verificar_pase` devuelve verdadero (falla abierta: PostgreSQL sigue garantizando que no hay doble venta).

## 7. Cancelación por el cliente (RF-CLI-16, RN-27, RN-28, RN-30)

```
POST /compras/{id}/cancelacion:
  compra.estado ≠ 'completada' o compra.origen = 'regularizacion' → ESTADO_INVALIDO
  f = función de las entradas 'vigente' de la compra (entrada.funcion_id; tras un cambio de función,
      §8, es la función destino, no compra.funcion_id)
  ahora > f.inicia_en − reembolso_plazo_min                       → FUERA_DE_PLAZO
  alguna entrada de la compra está 'en_reventa'                   → ESTADO_INVALIDO (retire la oferta primero)
  ninguna entrada 'vigente'                                       → ESTADO_INVALIDO
  T:
    entradas 'vigente' de la compra → 'anulada' (motivo 'reembolso')
    inventario.liberar_asientos_vendidos(funcion, asientos)       -- 'vendido' → 'libre' (RN-30)
    pagos.solicitar_reembolso(intento aprobado, Σ precio de esas entradas, 'cancelacion_cliente',
                              clave 'cancelacion:<compra_id>')
    outbox entrada.anulada
```

El reembolso va al mismo medio de pago; si fue efectivo queda `pendiente_en_taquilla` (RN-27). Las cortesías no tienen compra: no se reembolsan (RN-20).

## 8. Cancelación o reprogramación de una función (RF-OPE-02, RN-29)

```
POST /admin/funciones/{id}/cancelacion:
  T: funcion → 'cancelada' ; auditoria ; outbox funcion.cancelada {funcion_sugerida_id: null}

POST /admin/funciones/{id}/reprogramacion:                       -- S-20
  T: crear la función nueva (valida RN-01 a 03; reprogramada_desde_id = id) ;
     función original → 'cancelada' ; outbox funcion.cancelada {funcion_sugerida_id: nueva}
```

Suscriptores de `funcion.cancelada` (cada uno idempotente; procesan en lotes de 100 con una transacción por compra):

| Módulo | Efecto |
|---|---|
| `reventa` | Ofertas `publicada` de la función → `retirada` (motivo `funcion_cancelada`) |
| `compras` | (a) Apartados `activo` → liberados; compras `iniciada` sin intento en proceso → `expirada`. (b) Por cada compra `completada` que tenga entradas `vigente` o `en_reventa` **en la función** (buscadas por `entrada.funcion_id`, porque tras un cambio de función una compra tiene entradas en otra función): anula esas entradas (una `en_reventa` recorre `en_reventa → vigente → anulada`) y crea `opcion_cancelacion` `pendiente` con `vence_en = ahora + cancelacion_plazo_eleccion_h`. (c) Compras `completada` de origen `regularizacion` cuyas entradas regularizadas son de la función: reembolso total automático (`cancelacion_funcion`, clave `funcion:<compra_id>`), sin opción de cambio |
| `entradas` | Cortesías de la función → `anulada` |
| `notificaciones` | Aviso a cada comprador con sus opciones |

Las compras con un pago en vuelo no necesitan tratamiento especial: cuando el pago se apruebe, `emitir` verá la función `cancelada` y pasará a `reembolsando`.

Elección del comprador (`POST /opciones-cancelacion/{id}/eleccion`):

- `reembolso` → `pagos.solicitar_reembolso(…, 'cancelacion_funcion', clave 'funcion:<opcion_id>')`; opción → `reembolso_elegido`.
- `cambio` → valida: misma película, venta web abierta en la función destino, misma cantidad de asientos, reglas §3 (sin exigir pase). `T:` apartado `interno`; asientos `libre → apartado → vendido`; emite entradas nuevas bajo la misma compra (`compra_id` igual; `funcion_id` = destino; `compra_item_id` = el de la entrada que reemplaza; mismo `tipo_entrada` y `precio_centimos`; `entrada_origen_id` = la anulada); opción → `cambio_elegido` (S-21). `compra.funcion_id` **no** cambia: toda regla posterior sobre esas entradas (cancelación §7, reventa §11, ingreso §10, nueva cancelación de función) usa `entrada.funcion_id`.

Trabajo `resolver_opciones_cancelacion`: opciones `pendiente` con `vence_en ≤ ahora` → reembolso; estado `reembolso_automatico`.

## 9. Entrada con QR firmado (RF-CLI-09, RF-ADM-06)

### 9.1 Formato del token

```
KC1.<kid>.<carga>.<firma>
```

- `carga` = base64url sin relleno de un JSON compacto (sin espacios, claves en este orden):

| Clave | Contenido | Ejemplo |
|---|---|---|
| `e` | `entrada.id` | `"0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071"` |
| `f` | `funcion.id` | `"0193a5b2-…"` |
| `s` | Código de sede | `"LOL"` |
| `l` | Número de sala | `3` |
| `a` | Etiqueta del asiento | `"F-12"` |
| `t` | `tipo_entrada.abreviatura` (semilla: `AD` adulto, `NI` niño, `AM` adulto mayor, `DI` discapacidad); `CO` = cortesía | `"AM"` |
| `d` | Banderas: 1 = verificar documento de tarifa reducida; 2 = película `M18` (se suman) | `3` |
| `i` | Inicio de la función (segundos Unix) | `1795300200` |
| `m` | Emisión de la entrada (segundos Unix) | `1795290000` |

- `firma` = base64url sin relleno de la firma **Ed25519** (64 bytes) sobre los bytes ASCII de `KC1.<kid>.<carga>`, con la llave privada `kid` (`llave_firma`).
- Longitud total ≈ 300 caracteres → código QR versión 12 o 13 con corrección de errores nivel M. Se muestra con un lado mínimo de 5 cm y brillo alto.

### 9.2 Verificación (servidor y lector)

1. Dividir por `.` en 4 partes; la primera debe ser `KC1`. Si no → `QR_ILEGIBLE`.
2. Buscar la llave pública de `kid` (estados `activa` o `solo_verificacion`). Si no existe → `FIRMA_INVALIDA`.
3. Verificar la firma Ed25519. Si falla → `FIRMA_INVALIDA`.
4. Decodificar la carga y validar tipos. Si falla → `QR_ILEGIBLE`.

La firma demuestra que Kuntur emitió la entrada (no se puede falsificar ni alterar). **No** demuestra que siga vigente ni que no se haya usado: eso lo deciden la base de datos (en línea) o el manifiesto y el registro local (sin conexión). Una entrada revendida o reembolsada conserva una firma válida, pero su `id` figura como `anulada`.

## 10. Validación en la puerta (RF-ING-01 a 05, RNF-REN-04, RN-36 a RN-39)

### 10.1 Con red: decide el servidor (`POST /ingreso/validaciones`)

```
si ya existe una validación con ese id: devolver su resultado
verificar token (§9.2)                                   → rechazo QR_ILEGIBLE o FIRMA_INVALIDA
T:
  entrada = SELECT … FOR UPDATE (Q5) ; funcion
  dispositivo.sede_id ≠ funcion.sede_id                  → OTRA_SEDE
  funcion.id ∉ funciones_activas                         → OTRA_FUNCION (la respuesta indica sala y hora correctas)
  tipo 'ingreso':
     ahora fuera de [inicia_en − ingreso_abre_min_antes, inicia_en + ingreso_cierra_min_despues] → FUERA_DE_HORARIO
     estado 'anulada' → ENTRADA_ANULADA ; 'en_reventa' → ENTRADA_EN_REVENTA ; 'vencida' → ENTRADA_VENCIDA
     estado 'usada'   → ENTRADA_YA_USADA
     estado 'vigente' → aceptar: entrada → 'usada' ; aforo.ingresos += 1 ; dentro += 1
  tipo 'salida':
     'usada' y fuera = false → aceptar: fuera = true ; aforo.salidas += 1 ; dentro −= 1
     en otro caso            → ENTRADA_NO_INGRESADA
  tipo 'reingreso' (hasta termina_en):
     'usada' y fuera = true  → aceptar: fuera = false ; aforo.reingresos += 1 ; dentro += 1
     en otro caso            → SIN_SALIDA_REGISTRADA
  INSERT validacion (modo 'en_linea')
  si aceptada y dentro / capacidad ≥ aforo_alerta_pct / 100 y alerta_emitida_en es nulo:
       alerta_emitida_en = ahora ; outbox aforo.umbral_alcanzado
COMMIT → evento en vivo aforo.actualizado en 'aforo:<sede_id>'
```

Los rechazos también se registran en `validacion` (con `entrada_id` nulo si el QR no se pudo leer).

### 10.2 El lector (área `puerta` de la aplicación web)

Estado local en IndexedDB: `manifiesto` (por función), `llaves`, `usadas` (entrada → `{fuera}`), `asientos_ingresados` (función + asiento → entrada), `pendientes` (validaciones sin sincronizar), `hlc`.

```
al leer un QR (tipo 'ingreso'):
  1. verificar token localmente (§9.2) con las llaves guardadas → rechazo
  2. si hay red: POST /ingreso/validaciones con tiempo límite de 700 ms
        respuesta recibida → mostrarla, actualizar el estado local y terminar
        sin respuesta      → continuar sin conexión (y encolar la validación)
  3. sin conexión:
     carga.s ≠ sede del lector                           → OTRA_SEDE
     carga.f ∉ funciones activas del lector              → OTRA_FUNCION
     reloj local fuera de la ventana de ingreso (carga.i ± parámetros del manifiesto) → FUERA_DE_HORARIO
     e = manifiesto[carga.f].entradas[carga.e]
     si e existe:
         'anulada' → ENTRADA_ANULADA ; 'en_reventa' → ENTRADA_EN_REVENTA ; 'vencida' → ENTRADA_VENCIDA
         'usada' y no hay salida local                   → ENTRADA_YA_USADA
     si e no existe:
         carga.m ≤ manifiesto.generado_en                → ENTRADA_DESCONOCIDA (derivar al supervisor)
         carga.m > manifiesto.generado_en                → continuar (se emitió después de la última descarga; RN-39)
     carga.e ∈ usadas                                    → ENTRADA_YA_USADA
     asientos_ingresados[carga.f, carga.a] es otra entrada → ASIENTO_YA_INGRESADO (derivar al supervisor)
     aceptar: guardar en usadas y asientos_ingresados ; encolar en pendientes con hlc
  4. mostrar el resultado en ≤ 1 s: verde/rojo, asiento, sala y avisos de verificación:
        carga.d & 1 → "Verificar documento: <texto del tipo de entrada>" ; carga.d & 2 → "Verificar mayoría de edad (+18)"
```

`salida` y `reingreso` sin conexión usan `usadas[carga.e].fuera` con las mismas reglas de §10.1.

Mantenimiento del lector:

- Con red: descarga el manifiesto de sus funciones activas cada 30 s; envía `latido` cada 20 s con el número de `pendientes`.
- Al recuperar la red: `POST /ingreso/sincronizaciones` en lotes de hasta 500, en orden de `hlc`; borra de `pendientes` lo confirmado.
- `hlc` (reloj lógico híbrido): `ms = max(reloj local, último ms visto del servidor, último ms propio)`; si `ms` no avanzó, sube el contador; si avanzó, el contador vuelve a 0. Formato de ancho fijo de E02 §14: `<ms, 13 dígitos>-<contador, 6 dígitos con ceros>-<dispositivo_id>`, para que ordenar como texto sea ordenar por el reloj.
- La sesión del personal dura 12 h: el lector sigue validando sin conexión con la sesión ya iniciada.

### 10.3 Sincronización en el servidor (`POST /ingreso/sincronizaciones`) — RF-ING-02, RN-39

Por cada validación, en orden de `hlc`, una transacción:

```
si ya existe el id → 'ya_registrada'
resultado 'rechazada' → INSERT (solo queda el registro)
resultado 'aceptada':
  'ingreso' (entrada FOR UPDATE):
      'vigente'                          → entrada → 'usada' ; conflicto 'ninguno'
      'usada'                            → conflicto 'duplicada' ; conflicto_con_id = primera validación de ingreso aceptada
      'anulada', 'en_reventa', 'vencida' → conflicto 'entrada_no_vigente'
      en los tres casos: aforo.ingresos += 1 ; dentro += 1                 -- S-31: entró una persona
  'salida':    fuera = true ; aforo.salidas += 1
  'reingreso': fuera = false ; aforo.reingresos += 1
  siempre: dentro = max(ingresos + reingresos − salidas, 0)               -- se recalcula, no se acumula (INV-16)
INSERT validacion (modo 'sin_conexion', recibida_en = ahora)
```

Nunca se rechaza lo que un lector ya aceptó: la persona ya entró. El conflicto queda registrado para el supervisor.

### 10.4 Aforo (RF-SUP-01, RF-SUP-02, RN-38)

- `aforo_funcion.dentro` se actualiza en la misma transacción que la validación y siempre vale `max(ingresos + reingresos − salidas, 0)`.
- `GET /sedes/{id}/aforo` lista las funciones con ventana de ingreso abierta o `en_curso`. Pasado `ocupa_sala_hasta`, la función deja de listarse (la sala vuelve a 0).
- `conteo_completo = false` si algún lector con funciones activas lleva más de 60 s sin latido o reportó pendientes > 0: el supervisor sabe que el número puede estar incompleto.

## 11. Reventa (RF-CLI-15, RN-31 a RN-35)

### 11.1 Publicar (`POST /reventas`)

Condiciones (si falla alguna → `NO_REVENDIBLE` con `datos.motivo`): la entrada es del usuario y está `vigente`; su tipo es revendible (`adulto`) y no es cortesía; la venta web de la función está abierta (`ahora < inicia_en`); `0 < precio ≤ entrada.precio_centimos` y múltiplo de 0,50; el usuario tiene menos de `reventa_max_ofertas_por_funcion` ofertas `publicada` en esa función.

`T:` entrada `vigente → en_reventa`; `INSERT oferta_reventa` con `comision = redondear_centimo(precio × reventa_comision_pct / 100)` y `neto = precio − comision`; outbox `oferta.publicada`.

### 11.2 Comprar (`POST /reventas/{id}/compras`)

Requiere pase del ámbito de la función y que el comprador no sea el vendedor.

```
T:
  UPDATE oferta_reventa SET reserva_compra_id = :c, reserva_vence_en = :ahora + apartado_duracion_seg
    WHERE id = :o AND estado = 'publicada' AND (reserva_vence_en IS NULL OR reserva_vence_en <= :ahora)
    -- 0 filas → OFERTA_NO_DISPONIBLE (dos compradores a la vez: gana uno)
  INSERT compra (origen 'reventa', total = oferta.precio, vence_en = reserva_vence_en,
                 1 ítem: asiento de la entrada, tipo 'adulto', precio = oferta.precio)
```

El pago sigue §5.1 y §5.2 sin cambios.

### 11.3 Finalizador de reventa (cuerpo de T3 cuando `origen = 'reventa'`)

```
oferta = SELECT … FOR UPDATE ; original = entrada de la oferta FOR UPDATE
ok = oferta.estado = 'publicada' y oferta.reserva_compra_id = compra.id
     y original.estado = 'en_reventa' y funcion.estado ≠ 'cancelada'
si ok:
    original 'en_reventa' → 'anulada' (motivo 'revendida')
    nueva = entrada 'vigente' para el comprador (tipo 'adulto', precio = oferta.precio, entrada_origen_id = original)
    inventario.reasignar_entrada(funcion, asiento, nueva)          -- el asiento sigue 'vendido'
    oferta → 'vendida' (compra_id, entrada_nueva_id)
    pagos.solicitar_reembolso(intento aprobado de la compra del vendedor, oferta.neto,
                              'pago_a_vendedor_reventa', clave 'reventa:<oferta_id>')      -- S-24
    compra → 'completada' ; outbox oferta.vendida, compra.completada, entrada.emitida, entrada.anulada
si no:
    compra → 'reembolsando' ; reembolso total al comprador ('falla_post_cobro')
```

Comprobantes (RN-35, AV-05): boleta al comprador por `precio`; nota de crédito sobre el comprobante original del vendedor por `neto`.

### 11.4 Retirar y expirar

- `DELETE /reventas/{id}`: solo sin reserva vigente. `T:` oferta → `retirada`; entrada `en_reventa → vigente`.
- Trabajo `expirar_ofertas_reventa`: ofertas `publicada` con `funcion.inicia_en ≤ ahora` y sin reserva vigente → `expirada`; entrada → `vigente` (RN-33).

## 12. Auditoría encadenada (RF-ADM-03)

```
auditoria.registrar(actor, accion, entidad, entidad_id, datos)      -- dentro de la transacción del cambio
  SELECT pg_advisory_xact_lock(727001)                              -- un registro a la vez
  (seq_ant, hash_ant) = último registro, o (0, 32 bytes en cero)
  registro = {seq: seq_ant + 1, ocurrido_en (UTC, ISO con microsegundos), actor_id, actor_rol, sede_id,
              accion, entidad, entidad_id, datos}
  canon = JSON con claves ordenadas, sin espacios, UTF-8
  hash = SHA-256(hash_ant || canon)
  INSERT
```

- `verificar_cadena()`: recorre por `seq`, exige consecutivos sin huecos, recalcula cada hash y compara; compara además con `auditoria_ancla`. Devuelve el primer `seq` que no cuadra.
- Trabajo `ancla_auditoria`: guarda `(fecha, seq_hasta, hash)` y lo envía por correo a los `admin_ti`. El ancla fuera de la base permite detectar que alguien **borró el final** de la cadena o la reescribió completa.
- Acciones auditadas (lista canónica en E02 §15): `precio.version_publicada`, `precio.version_aprobada`, `precio.version_rechazada`, `precio.tipo_entrada_creado`, `precio.tipo_entrada_modificado`, `parametro.modificado`, `sede.creada`, `sede.modificada`, `preventa.creada`, `preventa.modificada`, `preventa.ritmo_cambiado`, `preventa.cerrada`, `cortesia.solicitada`, `cortesia.emitida`, `cortesia.rechazada`, `reembolso.creado`, `reembolso.pagado_en_taquilla`, `funcion.creada`, `funcion.cancelada`, `asiento.bloqueado`, `asiento.desbloqueado`, `personal.creado`, `personal.modificado`, `personal.mfa_restablecido`, `caja.turno_abierto`, `caja.turno_cerrado`, `conciliacion.diferencia_resuelta`, `reclamo.respondido`, `cuenta.eliminada`.
- `datos` lleva el antes y el después con identificadores y montos; **nunca** datos personales.

## 13. Antifraude y límites (RF-ADM-04, RNF-SEG-09)

Reglas (evaluadas en `antifraude`; ventanas deslizantes con contadores en Redis y verificación en PostgreSQL):

| Regla | Condición | Efecto |
|---|---|---|
| R1 `acceso_fallido` | `acceso_max_intentos` códigos, contraseñas o TOTP incorrectos para un mismo correo en 15 min | `bloqueo` de tipo `acceso` por `acceso_bloqueo_min`; respuesta `CUENTA_BLOQUEADA` |
| R2 `pagos_rechazados` | `pago_rechazos_para_bloqueo` rechazos de pago de una cuenta en 30 min | `bloqueo` de tipo `pago` por `pago_bloqueo_min`; respuesta `PAGOS_BLOQUEADOS` |
| R3 `velocidad_compras` | Más de `antifraude_max_compras_hora` compras `completada` de una cuenta en 1 h | `alerta_antifraude` |
| R4 `acaparamiento` | Una cuenta suma más de 10 entradas vivas en una misma función | `alerta_antifraude` |
| R5 `tarjetas_distintas` | 3 o más medios de pago distintos rechazados para una cuenta en 1 h | `alerta_antifraude` |
| R6 `reventa_intensiva` | Más de 8 ofertas publicadas por una cuenta en 7 días | `alerta_antifraude` |

Límites de peticiones:

| Alcance | Límite | Dónde |
|---|---|---|
| Por origen (dirección IP) | 10 peticiones/s, ráfaga 20 (excluye archivos estáticos y `GET /filas/*/estado`) | `proxy` |
| Por cuenta | `limite_cuenta_por_seg` peticiones/s, ráfaga 10, en rutas que modifican | `antifraude` (cubeta de fichas en Redis) |
| `POST /autenticacion/codigos` | 3 por correo cada 10 min; 10 por origen cada hora | `antifraude` |
| `POST /apartados` | 10 por cuenta por minuto | `antifraude` |
| `POST /filas/*/turnos` | 6 por cuenta por minuto | `antifraude` |

Frenos a bots y acaparadores en preventa: un turno por cuenta (RN-41), límite de asientos por cuenta (RN-10), pase obligatorio (RNF-ESP-05), límites anteriores y reglas R3 a R6. Si Redis no responde, los límites por cuenta se omiten (falla abierta) y queda el de `proxy`.

## 14. Sugerencia de asientos (RF-CLI-04)

```
sugerir(funcion, n, preferencia, presupuesto):
  precio_adulto = precio adulto de la clase de la sala
  si presupuesto y n × precio_adulto > presupuesto → PRESUPUESTO_INSUFICIENTE
  candidatas = toda ventana de n asientos 'libre' contiguos dentro de un segmento, de tipo 'regular' o 'prime',
               que no deje un asiento aislado (§3.1, sin excepción)
  puntaje(v) = w_fila × cercania_fila(v) + w_centro × centralidad(v) + w_pasillo × toca_pasillo(v)
      cercania_fila = 1 − |indice_fila − fila_ideal| / total_filas ; fila_ideal = redondear(0,65 × (total_filas − 1))
      centralidad   = 1 − |centro de la ventana − centro de la sala| / (columnas / 2)
      toca_pasillo  = 1 si un extremo de la ventana es borde de segmento ; 0 si no
      pesos (w_fila, w_centro, w_pasillo): 'centro' → (0,5 ; 0,5 ; 0) · 'pasillo' → (0,4 ; 0,1 ; 0,5)
  si hay candidatas: devolver la de mayor puntaje (empate: fila más cercana a la ideal, luego menor columna)
  si no: partir n en ⌈n/2⌉ y ⌊n/2⌋ y buscar el mejor par de ventanas en filas contiguas cuyas columnas se solapen
  si tampoco: SIN_BLOQUE
```

La sugerencia **no aparta**: el cliente la acepta con `POST /apartados` (que puede fallar si alguien se adelantó). Es una heurística voraz de costo O(asientos × n).

## 15. Pronóstico (RF-OPE-04, RNF-DAT-01)

### 15.1 Historial sintético (`semilla/historial.py`, semilla fija 42)

Para cada día de 104 semanas, cada sala y 5 funciones por día:

```
ocupacion = base_sede × factor_dia × factor_hora × atractivo × factor_feriado × factor_precio × ruido
atractivo      = popularidad × exp(−0,35 × semanas_desde_estreno)        (popularidad ~ Beta(2, 3), por película)
factor_dia     = lun 0,45 · mar 0,50 · mié 0,55 · jue 0,85 · vie 1,10 · sáb 1,45 · dom 1,30
factor_hora    = 11–15 h: 0,70 · 15–19 h: 1,00 · 19–23:30 h: 1,25
factor_feriado = 1,35 en feriados nacionales y vacaciones escolares
factor_precio  = (precio / precio_base) ^ (−0,6)
ruido          = lognormal(0 ; 0,25)
entradas_vendidas = redondear(capacidad × min(ocupacion, 1))
```

Calibrado para reproducir P-04: ≈ 22 % de ocupación de lunes a miércoles y sábados cerca del lleno. Dulcería: `unidades = asistentes × tasa_producto × lognormal(0 ; 0,15)`.

### 15.2 Modelo, línea base y validación

| Elemento | Definición |
|---|---|
| Objetivo | Ocupación de la función (`entradas_vendidas / capacidad`) |
| Variables | Día de la semana, hora, sede, tipo de sala, formato, género, semanas desde el estreno, popularidad, feriado, precio relativo, capacidad |
| Modelo | `HistGradientBoostingRegressor` de scikit-learn (300 iteraciones, tasa 0,06), semilla fija |
| Línea base (RNF-DAT-01) | Promedio simple de la ocupación de las 4 semanas previas para la misma sede, día de la semana, franja horaria y tipo de sala |
| Validación temporal | Origen móvil con 6 pliegues: para cada una de las últimas 6 semanas, entrenar con **todo lo anterior** y evaluar en esa semana. Nunca se entrena con datos posteriores a los evaluados |
| Métrica | MAPE sobre funciones con al menos 5 entradas reales (el MAPE no está definido cerca de 0) y WAPE sobre todas, para el modelo y la línea base |
| Criterio | `supera_linea_base = MAPE promedio del modelo < MAPE promedio de la línea base` |

### 15.3 Corrida semanal (`pronostico_semanal`, lunes 03:00)

1. Entrena y valida (§15.2); guarda `corrida_pronostico` con las métricas por pliegue.
2. Predice cada función `programada` o en venta de la semana de cine siguiente (jueves a miércoles): `ocupacion_esperada`, `entradas_esperadas`. La popularidad sale de `pelicula.popularidad_estimada`.
3. Dulcería por sede, producto y día: `unidades_esperadas = asistentes esperados × tasa`, donde la tasa es el promedio de las últimas 8 semanas de `unidades / asistentes` de ese producto y sede. Su línea base es el promedio de los 4 mismos días de la semana previos.
4. Si la corrida falla o no supera la línea base, se guarda igual (con `supera_linea_base = false`) y el panel lo muestra; las reglas de precio que dependen de `ocupacion_esperada` siguen usando la última corrida disponible.

Se ejecuta en un hilo aparte (`asyncio.to_thread`) para no detener los demás trabajos del `worker`.

## 16. Cortesías (RF-GER-09, RN-20)

```
POST /admin/cortesias {motivo, items: [{funcion_id, asiento_ids}], destinatario_correo}:
  supervisor_sede: todas las funciones deben ser de su sede             → SIN_PERMISO
  por cada función: cupo = piso(capacidad × cortesia_cupo_pct / 100)
       cortesías emitidas o pendientes de la función + nuevas > cupo    → CUPO_CORTESIA_EXCEDIDO
  cantidad = total de asientos de la operación
  T:
    cantidad ≤ cortesia_umbral_masiva:
        por cada función: apartado 'interno' ; asientos 'libre → apartado → vendido' ; entradas (es_cortesia, precio 0)
        cortesia → 'emitida' ; auditoria 'cortesia.emitida' ; comprobante gratuito (AV-04)
        si destinatario_correo: notificaciones.enviar_correo(destinatario_correo, 'cortesia_emitida',
                                {entradas con su QR}, clave 'cortesia:<id>')        -- encola; lo envía enviar_correos
    cantidad > cortesia_umbral_masiva:
        asientos 'libre → bloqueado' (motivo 'cortesia_pendiente')      -- S-25
        cortesia → 'pendiente_aprobacion' ; aprobaciones.solicitar('cortesia_masiva') ; auditoria 'cortesia.solicitada'
        → 202 REQUIERE_APROBACION
```

Resolutor de `cortesia_masiva`: aprobar → `bloqueado → libre → apartado → vendido`, emisión y el mismo correo `cortesia_emitida`; rechazar → `bloqueado → libre`, cortesía `rechazada`. Sin `destinatario_correo`, las entradas se imprimen desde la gestión (`GET /admin/cortesias` devuelve cada entrada con su `token_qr`). El aprobador debe tener `aprobacion.resolver` y ser distinto del solicitante (`AUTOAPROBACION_PROHIBIDA`).

Las cortesías no pasan por el motor de precios (que nunca produce 0), no se revenden y no se reembolsan.

## 17. Comprobantes y caja

### 17.1 Emisión de comprobantes (RF-CLI-10, RN-25)

En dos pasos, para que el suscriptor no llame a un sistema externo (E03 §7.2).

**1. Suscriptor** de `compra.completada` (y de `reembolso.completado` para notas de crédito, salvo motivo `pago_sin_compra`):

```
T: INSERT comprobante (estado 'pendiente', clave 'compra:<id>', proximo_intento_en = ahora) ON CONFLICT DO NOTHING
```

**2. Trabajo `emitir_comprobantes`** (cada 2 s):

```
pendientes = SELECT … FROM comprobante WHERE estado = 'pendiente' AND proximo_intento_en ≤ ahora
             ORDER BY proximo_intento_en LIMIT 20 FOR UPDATE SKIP LOCKED
por cada uno:
   si no tiene número: T: UPDATE serie_comprobante SET ultimo_numero = ultimo_numero + 1 … RETURNING → serie y número
   r = proveedor.emitir(documento)            -- idempotente por (serie, numero); hasta 5 en paralelo
   T: 'aceptado'  → estado 'emitido' ; outbox comprobante.emitido
      'rechazado' → estado 'rechazado' ; notificar a finanzas
      error del proveedor → intentos += 1 ; proximo_intento_en = ahora + min(2^intentos s, 5 min)
```

El trabajo `enviar_correos` (cada 2 s) funciona igual sobre `correo_saliente`: lotes de 20 con `SKIP LOCKED`, hasta 5 envíos en paralelo, espera exponencial y `fallido` tras 10 intentos.

| Caso | Tipo y serie | Total |
|---|---|---|
| Compra con boleta | `boleta`, `B001` | `compra.total_centimos` |
| Compra con factura | `factura`, `F001` | `compra.total_centimos` |
| Reembolso de una compra con boleta / factura | `nota_credito`, `BC01` / `FC01`, afecta al comprobante de la compra | `reembolso.monto_centimos` |
| Pago al vendedor de una reventa | `nota_credito` sobre el comprobante original del vendedor | `oferta.neto_centimos` (AV-05) |
| Cortesía | `boleta` `B001` con `es_gratuita = true` | 0 (el precio de lista va en `detalle` como valor referencial; AV-04) |

El número se asigna en el `worker`, no en la transacción de la compra, para que la fila de la serie no sea un punto de contención en la venta.

### 17.2 Arqueo de caja (RF-TAQ-04, RN-46)

```
efectivo_esperado = fondo_inicial + Σ movimientos en efectivo del turno
                    (venta: +, diferencia_tarifa: +, reembolso: −)
diferencia = efectivo_contado − efectivo_esperado
diferencia ≠ 0 y sin motivo_diferencia → VALIDACION
al cerrar: turno → 'cerrado' ; auditoria 'caja.turno_cerrado' ; si diferencia ≠ 0: outbox caja.diferencia_registrada
```

No se puede cerrar un turno con apartados `activo` del turno.

### 17.3 Regularización de tarifa en taquilla (RN-17)

Una persona con tarifa reducida que no muestra su documento paga en taquilla la diferencia hasta la tarifa adulto. Se modela como una **compra de taquilla de origen `regularizacion`**, para reutilizar sin cambios el pago (§5), la caja y el comprobante.

```
POST /taquilla/entradas/{id}/regularizacion     (taquilla.vender, turno abierto, sede de la función):
  entrada.estado ≠ 'vigente', es cortesía o tipo 'adulto'          → ESTADO_INVALIDO
  ahora > funcion.inicia_en + ingreso_cierra_min_despues           → VENTA_CERRADA
  adulto = compra_item.precio_adulto_centimos de la entrada        -- precio adulto congelado al apartar (RN-16)
  diferencia = adulto − entrada.precio_centimos                    -- ambos múltiplos de 50: la diferencia también
  si diferencia = 0: T: entrada.tipo_entrada = 'adulto', requiere_documento = false → 200 entrada (sin compra)
  T: INSERT compra (canal 'taquilla', origen 'regularizacion', turno_caja_id, entrada_regularizada_id = entrada.id,
                    funcion_id = entrada.funcion_id, total = diferencia, comprobante boleta,
                    vence_en = ahora + apartado_duracion_seg,
                    1 ítem: asiento de la entrada, tipo 'adulto', precio = diferencia, precio_adulto = adulto)
  → 201 compra ; se paga con POST /compras/{id}/pagos (efectivo, Yape o tarjeta), igual que una venta
```

Cuerpo de T3 (§5.3) cuando `origen = 'regularizacion'`:

```
entrada = SELECT … FOR UPDATE
ok = entrada.estado = 'vigente' y entrada.tipo_entrada ≠ 'adulto'
si ok:  entradas.regularizar(entrada): tipo_entrada = 'adulto' ; requiere_documento = false
        -- precio_centimos NO cambia: es lo que pagó la compra original (cuenta para RN-27 y RN-32)
        caja.registrar_movimiento(turno, 'diferencia_tarifa', medio, total) ; compra → 'completada'
si no:  compra → 'reembolsando' ; reembolso total ('falla_post_cobro')
```

- El comprobante (boleta por la diferencia) lo emite el suscriptor normal de `compra.completada`.
- `token_qr` se genera desde los datos actuales de la entrada: tras regularizar, la bandera `d & 1` desaparece del QR, y el manifiesto del lector la recoge en su siguiente descarga (≤ 30 s).
- Una compra de regularización no se cancela (§7) ni se revende. Si la función se cancela, se reembolsa sola (§8, fila `compras` (c)).
