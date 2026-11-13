# E15 · Secuencias de los flujos críticos

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora, estudiante
> Cumple el punto 7 de la sección 14.2 de los requerimientos. Diagramas de secuencia UML 2.5.1 en PlantUML. Los pasos exactos están en [E09](E09-reglas-y-algoritmos.md); aquí se ve **quién habla con quién y en qué orden**.
> Participantes: `Web` = aplicación web; `proxy`, `api`, `worker`, `db`, `redis` = unidades de E02 §3; `Pasarela` = simulador o Mercado Pago.

## 1. Compra: camino sin fallas

```plantuml
@startuml sec_compra_feliz
autonumber
actor Cliente
participant Web
participant api
database db
database redis
participant Pasarela
participant worker

Cliente -> Web : elige asientos F-12 y F-13
Web -> api : POST /apartados
api -> redis : verificar_pase(ambito, cuenta)
api -> db : T: bloquear asientos libres (SKIP LOCKED),\ncrear apartado, fijar precios, marcar 'apartado'
api -> redis : PUBLISH asientos.cambiados
api --> Web : 201 apartado (vence en 8 min)
Cliente -> Web : elige tipos de entrada y boleta
Web -> api : POST /compras
api -> db : T: crear compra 'iniciada' con sus ítems
api --> Web : 201 compra
Cliente -> Web : ingresa celular y código de Yape
Web -> Pasarela : POST /tokens (directo, sin pasar por Kuntur)
Pasarela --> Web : token
Web -> api : POST /compras/{id}/pagos\nIdempotency-Key: K
api -> db : T1: crear intento_pago 'en_proceso'
api -> Pasarela : crear_cargo(clave = intento.id)
Pasarela --> api : aprobado
api -> db : T2: intento 'aprobado', compra 'cobrada'
api -> db : T3: emitir entradas, asientos 'vendido',\ncompra 'completada', outbox compra.completada
api -> redis : PUBLISH compra.actualizada, asientos.cambiados
api --> Web : 200 compra 'completada' con entradas y QR
Pasarela -> api : aviso cargo.aprobado (firmado)
api -> db : intento ya resuelto: no hace nada
api --> Pasarela : 200
worker -> db : despachar_outbox: compra.completada
worker -> worker : emite comprobante,\ncrea notificación, envía correo
@enduml
```

## 2. Compra con falla después del cobro (CB-02, CB-07)

El servidor muere entre la respuesta de la pasarela y el registro del cobro. El dinero ya salió de la cuenta del cliente.

```plantuml
@startuml sec_compra_falla
autonumber
actor Cliente
participant Web
participant "api-1" as api1
participant "api-2" as api2
database db
participant Pasarela
participant worker

Web -> api1 : POST /compras/{id}/pagos (clave K)
api1 -> db : T1: intento_pago 'en_proceso'
note right: La intención queda guardada\nANTES de tocar el dinero
api1 -> Pasarela : crear_cargo(clave = intento.id)
Pasarela --> api1 : aprobado
api1 -[#red]>x api1 : el proceso muere\n(punto de falla despues_de_cobrar)
Web -> Web : la petición falla;\nmuestra "confirmando tu pago"
Web -> api2 : reintenta POST …/pagos con la MISMA clave K
api2 -> db : existe intento 'en_proceso' con clave K
api2 --> Web : 202 compra 'iniciada', pago 'en_proceso'
Web -> api2 : GET /eventos?canal=compra:{id}

alt Camino A: llega el aviso de la pasarela (≈ 1 s)
  Pasarela -> api2 : aviso cargo.aprobado (firma HMAC)
  api2 -> api2 : verificar firma y marca de tiempo
  api2 -> db : registrar aviso (único por evento_id)
  api2 -> db : T2: intento 'aprobado', compra 'cobrada'
else Camino B: el aviso se pierde; conciliación (≤ 80 s)
  worker -> db : conciliar_pagos: intentos 'en_proceso' > 20 s
  worker -> Pasarela : consultar_cargo(clave = intento.id)
  Pasarela --> worker : aprobado
  worker -> db : T2: intento 'aprobado', compra 'cobrada'
end

alt El apartado sigue activo (dentro de la gracia de 120 s)
  api2 -> db : T3: emitir entradas, asientos 'vendido',\ncompra 'completada'
  api2 --> Web : evento compra.actualizada (completada)
  Web --> Cliente : muestra las entradas
else Los asientos ya se liberaron
  api2 -> db : T3: compra 'reembolsando',\ncrear reembolso 'pendiente'
  api2 --> Web : evento compra.actualizada (reembolsando)
  Web --> Cliente : "Te devolveremos S/ 37.50"
  worker -> Pasarela : crear_reembolso(clave = reembolso.id)
  Pasarela --> worker : completado
  worker -> db : reembolso 'completado', outbox reembolso.completado
  worker -> db : compra 'reembolsada';\nnota de crédito; correo al cliente
end
@enduml
```

Lo que garantiza el resultado: (1) la intención se guarda antes del cobro; (2) el resultado tiene tres caminos independientes; (3) todos llaman a la misma función idempotente; (4) el estado final solo puede ser `completada` o `reembolsada`.

## 3. Fila de preventa (CU-02)

```plantuml
@startuml sec_fila
autonumber
actor Cliente
participant Web
participant proxy
participant api
database redis
participant worker
database db

== Antes de la apertura ==
Cliente -> Web : entra a la preventa
Web -> api : POST /filas/{ambito}/turnos
api -> redis : unirse → SADD previa
api --> Web : 200 antes_de_apertura (abre_en)

== Apertura ==
worker -> db : actualizar_estados_funcion:\npreventa 'abierta', funciones 'en_preventa'
worker -> redis : abrir: SPOP previa (al azar) → números 1..N
Web -> api : GET /filas/{ambito}/turnos/mio\n(tras una espera aleatoria de 0 a 10 s)
api --> Web : en_espera, ordinal 15233

== Espera ==
loop cada 6 s ± 1 s
  Web -> proxy : GET /filas/{ambito}/estado
  alt en la micro-caché (1 s)
    proxy --> Web : estado (sin llegar al servidor)
  else
    proxy -> api : GET …/estado
    api -> redis : HGETALL estado
    api --> proxy : admitidos_hasta, ritmo (max-age=1)
    proxy --> Web : estado
  end
  Web -> Web : posición = ordinal − admitidos_hasta\nespera = posición / ritmo
end

loop cada 1 s
  worker -> db : ¿quedan asientos libres o apartados?
  worker -> redis : tick: purgar pases vencidos, sumar fichas,\nZPOPMIN n → activos, admitidos_hasta
end

== Admisión ==
Web -> Web : admitidos_hasta ≥ 15233
Web -> api : GET /filas/{ambito}/turnos/mio
api -> redis : ZSCORE activos cuenta
api --> Web : admitido, pase vence en 10 min
Web -> api : GET /funciones/{id}/mapa
api -> redis : verificar_pase
api --> Web : 200 mapa
Web -> api : GET /eventos?canal=funcion:{id}

== Agotado ==
worker -> db : libres = 0 y apartados = 0
worker -> redis : estado = 'agotada'
worker -> db : preventa 'agotada'
Web -> proxy : GET /filas/{ambito}/estado
proxy --> Web : estado 'agotada'
Web --> Cliente : "Las entradas se agotaron" (≤ 10 s)
@enduml
```

## 4. Validación sin conexión y sincronización (CU-03, CB-04)

```plantuml
@startuml sec_validacion
autonumber
actor "Personal puerta A" as PA
participant "Lector A" as LA
actor "Personal puerta B" as PB
participant "Lector B" as LB
participant api
database db
actor Supervisor

== Con red: preparación ==
LA -> api : GET /ingreso/manifiesto?funcion_id=…
api --> LA : entradas, llaves públicas, generado_en
LB -> api : GET /ingreso/manifiesto?funcion_id=…
api --> LB : entradas, llaves públicas, generado_en

== Se cae la red de la sede ==
PA -> LA : lee el QR de la entrada E
LA -> LA : verifica firma Ed25519 (llave pública local)
LA -> api : POST /ingreso/validaciones
LA -[#red]>x api : sin respuesta en 700 ms
LA -> LA : decide con el manifiesto y su registro local:\nE 'vigente', no usada aquí → ACEPTA
LA -> LA : guarda validación pendiente (id, hlc)
LA --> PA : "ADELANTE — F-12 · Sala 3" (< 1 s)

PB -> LB : lee una captura del mismo QR E
LB -> LB : firma válida; E 'vigente' en su manifiesto;\nno usada aquí → ACEPTA (no puede saber de la puerta A)
LB -> LB : guarda validación pendiente
LB --> PB : "ADELANTE"

PA -> LA : vuelve a leer E (otra captura)
LA -> LA : E ya está en su registro local
LA --> PA : "YA USADA" (rechazo local)

== Vuelve la red ==
LA -> api : POST /ingreso/sincronizaciones [validación de A]
api -> db : E 'vigente' → 'usada'; aforo +1; conflicto 'ninguno'
api --> LA : registrada
LB -> api : POST /ingreso/sincronizaciones [validación de B]
api -> db : E ya 'usada' → conflicto 'duplicada' (apunta a la de A);\naforo +1 (entraron dos personas)
api --> LB : registrada, conflicto 'duplicada'
LB -> api : POST /ingreso/sincronizaciones (reenvío por corte)
api --> LB : ya_registrada (sin efecto)

Supervisor -> api : GET /sedes/{id}/aforo
api --> Supervisor : dentro, capacidad, conteo_completo = true
@enduml
```

## 5. Reventa (CU-04)

```plantuml
@startuml sec_reventa
autonumber
actor Vendedor
actor Comprador
participant Web
participant api
database db
participant Pasarela
participant worker

Vendedor -> Web : publica su entrada E1 a S/ 18.00
Web -> api : POST /reventas {entrada_id, precio}
api -> db : T: validar RN-31 y RN-32;\nE1 'vigente' → 'en_reventa';\noferta 'publicada' (comisión 1.80, neto 16.20)
api --> Web : 201 oferta
note over Vendedor : El QR de E1 deja de mostrarse (RN-33)

Comprador -> Web : elige la oferta
Web -> api : POST /reventas/{id}/compras
api -> db : T: UPDATE oferta_reventa SET reserva…\nWHERE publicada y sin reserva vigente
note right: Dos compradores a la vez:\nel UPDATE afecta 1 fila solo para uno
api -> db : crear compra (origen 'reventa') 'iniciada'
api --> Web : 201 compra (vence en 8 min)

Comprador -> Web : paga
Web -> api : POST /compras/{id}/pagos
api -> Pasarela : crear_cargo(S/ 18.00)
Pasarela --> api : aprobado
api -> db : T2: compra 'cobrada'
api -> db : T3 (finalizador de reventa):\nE1 'en_reventa' → 'anulada';\nnueva entrada E2 'vigente' del comprador;\nel asiento sigue 'vendido', ahora con E2;\noferta 'vendida'; reembolso al vendedor por 16.20;\ncompra 'completada'
api --> Web : 200 compra 'completada' con E2

worker -> Pasarela : crear_reembolso(pago original del vendedor, 16.20)
Pasarela --> worker : completado
worker -> db : reembolso 'completado'
worker -> worker : boleta al comprador,\nnota de crédito al vendedor,\navisos a ambos
note over Vendedor : Si intenta ingresar con E1:\n"ENTRADA ANULADA"
@enduml
```

## 6. Mil clientes piden la misma butaca (CB-01)

```plantuml
@startuml sec_mismo_asiento
autonumber
participant "Cliente 1" as C1
participant "Cliente 2" as C2
participant "Cliente 3…1000" as CN
participant api
database db

C1 -> api : POST /apartados {F-12}
C2 -> api : POST /apartados {F-12}
CN -> api : POST /apartados {F-12}

api -> db : (C1) SELECT … WHERE estado = 'libre'\nFOR UPDATE SKIP LOCKED
db --> api : 1 fila (C1 tiene el bloqueo)
api -> db : (C2) el mismo SELECT
db --> api : 0 filas (la fila está bloqueada: se salta)
api --> C2 : 409 ASIENTO_NO_DISPONIBLE (sin esperar)
api -> db : (C1) INSERT apartado;\nUPDATE asiento SET estado = 'apartado'; COMMIT
api --> C1 : 201 apartado
api -> db : (C3…1000) el mismo SELECT
db --> api : 0 filas (ya no está 'libre')
api --> CN : 409 ASIENTO_NO_DISPONIBLE
note over db : Resultado: exactamente 1 apartado activo.\nSi dos transacciones llegaran a emitir entradas,\nel índice único entrada_viva_uq rechazaría la segunda.
@enduml
```

## 7. Cancelación de una función con compras, reventas y pagos en curso (CU-05, CB-06)

```plantuml
@startuml sec_cancelacion
autonumber
actor Operaciones
participant api
database db
participant worker
participant Pasarela
actor Compradores

Operaciones -> api : POST /admin/funciones/{id}/cancelacion {motivo}
api -> db : T: función 'cancelada'; auditoría;\noutbox funcion.cancelada
api --> Operaciones : 202 (compras_afectadas: 72)

worker -> db : despachar_outbox: funcion.cancelada
group Suscriptor de reventa
  worker -> db : ofertas 'publicada' → 'retirada'
end
group Suscriptor de compras (lotes de 100, una transacción por compra)
  worker -> db : apartados 'activo' → liberados;\ncompras 'iniciada' sin pago en curso → 'expirada'
  worker -> db : por cada compra 'completada':\nentradas → 'anulada'\n(las 'en_reventa': en_reventa → vigente → anulada);\ncrear opcion_cancelacion (vence en 48 h)
end
group Suscriptor de notificaciones
  worker -> Compradores : bandeja + correo con las dos opciones
end

alt El comprador elige reembolso (o pasan 48 h)
  Compradores -> api : POST /opciones-cancelacion/{id}/eleccion {reembolso}
  api -> db : crear reembolso 'pendiente'
  worker -> Pasarela : crear_reembolso
  worker -> db : reembolso 'completado'; compra 'reembolsada';\nnota de crédito
else El comprador elige cambio
  Compradores -> api : POST …/eleccion {cambio, funcion_destino_id, asiento_ids}
  api -> db : T: asientos libre → apartado → vendido;\nentradas nuevas bajo la misma compra
  api --> Compradores : entradas nuevas
end

note over api, Pasarela
  Pago en curso al cancelar: cuando la pasarela lo aprueba,
  la emisión ve la función 'cancelada' y la compra pasa a
  'reembolsando' → 'reembolsada' (secuencia 2).
end note
@enduml
```
