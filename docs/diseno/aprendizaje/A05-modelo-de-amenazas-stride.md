# A05 · Modelo de amenazas STRIDE

> **Tipo:** entregable de análisis (RNF-SEG-01) y explicación · **Lectores:** estudiante, IA verificadora (cada amenaza tiene una prueba)
> Cubre los tres alcances que pide el requerimiento: **la compra**, **la entrada QR** y **el panel de administración**. Los controles (`CS-nn`) se construyen según [E10](../especificacion/E10-seguridad-y-control-de-acceso.md) §11.

## 1. Método

Modelar amenazas es responder cuatro preguntas (Shostack, 2014): **¿qué estamos construyendo?** (un diagrama de flujo de datos), **¿qué puede salir mal?** (STRIDE), **¿qué vamos a hacer al respecto?** (controles) y **¿lo hicimos bien?** (pruebas).

STRIDE es una lista para no olvidar ningún tipo de ataque. Cada letra ataca una propiedad de seguridad:

| Letra | Amenaza | Propiedad que viola | Pregunta guía |
|---|---|---|---|
| **S** | Suplantación (*spoofing*) | Autenticidad | ¿Puede alguien hacerse pasar por otro usuario o sistema? |
| **T** | Manipulación (*tampering*) | Integridad | ¿Puede alguien alterar datos en tránsito o guardados? |
| **R** | Repudio (*repudiation*) | No repudio | ¿Puede alguien negar lo que hizo sin que podamos probarlo? |
| **I** | Divulgación de información | Confidencialidad | ¿Puede alguien ver lo que no debe? |
| **D** | Denegación de servicio | Disponibilidad | ¿Puede alguien impedir que otros usen el sistema? |
| **E** | Elevación de privilegios | Autorización | ¿Puede alguien hacer más de lo que su rol permite? |

**Riesgo** = probabilidad × impacto, en tres niveles (A alto, M medio, B bajo), estimado **antes** de aplicar controles. La columna "Prueba" indica el criterio de V02 (o la prueba de V01 §6) que demuestra que el control funciona.

**Fronteras de confianza** (donde los datos cambian de nivel de confianza y, por tanto, donde hay que validar): navegador ↔ servidor; lector de puerta ↔ servidor; servidor ↔ pasarela; servidor ↔ proveedor de comprobantes; aplicación ↔ base de datos; red de la sede ↔ internet.

**Activos que se protegen:** el dinero de los clientes; el inventario de asientos; la validez de las entradas; los datos personales; la integridad de precios y de la auditoría; la disponibilidad en preventas.

## 2. Alcance 1 — La compra

```plantuml
@startuml dfd_compra
left to right direction
skinparam rectangle {
  BorderStyle dashed
}
actor Cliente
rectangle "Frontera: internet" {
  component "Navegador\n(aplicación web)" as Nav
}
rectangle "Frontera: plataforma Kuntur" {
  component "proxy" as Px
  component "api" as Api
  component "worker" as Wk
  database "PostgreSQL" as Pg
  database "Redis" as Rd
}
rectangle "Frontera: terceros" {
  component "Pasarela" as Pas
  component "Comprobantes" as Com
  component "Correo" as Mail
}
Cliente --> Nav
Nav --> Px : 1. HTTPS: turno, mapa,\napartado, compra, pago (token)
Nav --> Pas : 2. datos de tarjeta o Yape\n(directo; devuelve token)
Px --> Api
Api --> Pg : 3. asientos, compra, intento
Api --> Rd : 4. pase, límites, eventos
Api --> Pas : 5. cargo (clave de idempotencia)
Pas --> Px : 6. aviso firmado
Wk --> Pas : 7. consulta, reembolso
Wk --> Com : 8. comprobante
Wk --> Mail : 9. correo con entradas
Wk --> Pg
@enduml
```

| ID | STRIDE | Dónde | Amenaza | Riesgo | Controles | Prueba |
|---|---|---|---|---|---|---|
| AM-01 | S | Flujo 1 | Robar la cookie de sesión de un cliente (guion malicioso, red abierta) y comprar o revender en su nombre | A | CS-01, CS-02, CS-27, CS-34 | CA-RF-CLI-19-1; V01 §6 (cabeceras) |
| AM-02 | S | Acceso | Adivinar por fuerza bruta el código de acceso de 6 dígitos | M | CS-04, CS-23 | CA-RF-ADM-04-1; CA-RF-CLI-17-2 |
| AM-03 | S | Flujo 6 | Enviar un aviso falso de "cargo aprobado" para obtener entradas sin pagar | **A** | CS-11 | CA-RF-SIS-02-1 |
| AM-04 | T | Flujo 1 | Alterar el precio, el total, el tipo de entrada o el estado en la petición | **A** | CS-13, CS-26 | V01 §6 (manipulación); CA-RF-CLI-26-1 |
| AM-05 | T | Flujo 6 | Repetir un aviso válido capturado para duplicar un efecto | M | CS-11 (deduplicación y ventana de tiempo) | CA-RF-SIS-02-2 |
| AM-06 | T | Flujo 3 | Provocar una carrera para obtener dos entradas con un pago, o un asiento vendido dos veces | **A** | CS-10, CS-14 | CA-RF-SIS-01-1; CA-RNF-FIA-01-1 |
| AM-07 | T | Flujo 1 | CSRF: una página ajena hace que el navegador de la víctima publique una reventa o cancele una compra | M | CS-03 | V01 §6 (CSRF) |
| AM-08 | T | Flujo 1 | Inyectar HTML o guiones en un campo que luego se muestra (nombre, razón social, reclamo) | M | CS-26, CS-27 | CA-RNF-SEG-03-2 |
| AM-09 | R | Flujos 3, 5 | El cliente niega la compra, o la empresa no puede probar qué cobró y qué entregó | M | `intento_pago` con referencia de la pasarela, comprobante numerado, trazas; CS-10 | CA-RF-CLI-10-1; CA-RNF-OPE-01-1 |
| AM-10 | I | Flujo 2 | Los datos de tarjeta pasan por el servidor y quedan en registros o en la base | **A** | CS-12 | CA-RNF-SEG-04-1, 2 |
| AM-11 | I | Flujo 3 | Un volcado de la base o un respaldo revela DNI y teléfonos | M | CS-19, CS-33 | CA-RNF-SEG-05-1 |
| AM-12 | I | Registros | Datos personales o tokens en los registros y en las trazas | M | CS-20 | CA-RNF-SEG-08-1 |
| AM-13 | I | Flujo 1 | Ver compras, entradas o comprobantes de otra persona cambiando el identificador | **A** | CS-08 | V01 §6 (recursos ajenos) |
| AM-14 | D | Flujo 1 | Bots o una multitud real saturan la preventa | **A** | CS-22, CS-24, CS-32 | CA-RNF-REN-06-1 |
| AM-15 | D | Flujo 3 | Retener el inventario apartando asientos sin pagar, una y otra vez | M | CS-25 (un apartado por función, 8 min, 10 asientos), CS-22 (10 apartados por minuto), CS-24 | CA-RNF-SEG-09-2; CA-RF-CLI-05-4 |
| AM-16 | D | Flujo 5 | La pasarela caída o lenta agota las conexiones del servidor | M | CS-31 | CA-RF-SIS-03-1 |
| AM-17 | E | Flujo 1 | Saltarse la fila llamando directamente a la API del mapa o de apartar | **A** | CS-24 | CA-RNF-ESP-05-1 |
| AM-18 | E | Flujo 1 | Un cliente usa rutas de taquilla (pagar "en efectivo") o de gestión | **A** | CS-07 | CA-RF-TAQ-02-2; CA-RF-ADM-01-1 |
| AM-19 | E | Flujo 3 | Superar los límites de preventa repartiendo la compra en varias sesiones o cuentas | M | CS-25 (límite por cuenta; reglas R3 a R6) | CA-RF-GER-10-2; CA-RF-ADM-04-3 |

## 3. Alcance 2 — La entrada QR y el ingreso

```plantuml
@startuml dfd_qr
left to right direction
skinparam rectangle {
  BorderStyle dashed
}
actor "Cliente" as Cli
actor "Personal de puerta" as Per
rectangle "Frontera: dispositivo del cliente" {
  component "Aplicación web\n(entrada guardada)" as App
}
rectangle "Frontera: lector (celular del personal)" {
  component "Área puerta" as Lec
  database "IndexedDB\n(manifiesto, llave pública,\npendientes)" as Idb
}
rectangle "Frontera: plataforma Kuntur" {
  component "api" as Api
  database "PostgreSQL\n(entradas, llave privada cifrada)" as Pg
}
Cli --> App
App --> Lec : 1. QR (óptico)
Per --> Lec
Api --> App : 2. token firmado
Api --> Lec : 3. manifiesto y llaves públicas
Lec --> Idb : 4. decisión local
Lec --> Api : 5. validación en línea /\nsincronización
Api --> Pg
@enduml
```

| ID | STRIDE | Dónde | Amenaza | Riesgo | Controles | Prueba |
|---|---|---|---|---|---|---|
| AM-20 | S | Flujo 1 | Fabricar una entrada desde cero | **A** | CS-15 | CA-RF-CLI-09-2 |
| AM-21 | T | Flujo 1 | Alterar una entrada real (otra butaca, otra función, tarifa completa en lugar de reducida) | **A** | CS-15 | CA-RF-CLI-09-2 |
| AM-22 | S | Flujo 1 | Reutilizar una captura del QR (dos personas con la misma entrada) | **A** | CS-16, CS-17 | CA-RF-CLI-09-3; CA-RF-ING-01-3; CA-RF-ING-02-3 |
| AM-23 | S | Flujo 1 | Vender la entrada por reventa y entrar con el QR original | **A** | CS-18 | CA-RF-CLI-15-3 |
| AM-24 | S | Flujo 2 | Robar la llave privada de firma del servidor y emitir entradas ilimitadas | M (impacto muy alto) | La llave está cifrada en la base con una llave que vive fuera de ella; CS-28, CS-30; rotación por `kid` (A07 §2.8) | Revisión de E10 §6; CA-RNF-SEG-06-1 |
| AM-25 | I | Flujo 4 | Robar o perder un lector | M | El lector solo tiene la llave **pública** (CS-15) y un manifiesto sin datos personales (CS-36); la sesión vence en 12 h | Inspección del manifiesto (E07 §8.1) |
| AM-26 | I | Flujo 1 | El QR revela datos personales a quien lo fotografíe | B | CS-36 (solo identificadores, asiento y tipo) | Decodificar la carga (E09 §9.1) |
| AM-27 | T | Flujo 5 | Inyectar validaciones falsas por la API de sincronización (inflar el aforo, "quemar" entradas ajenas) | M | CS-07 (`ingreso.validar` de la sede y lector registrado); cada validación queda con personal y dispositivo | CA-RF-SUP-01-3; V01 §6 (matriz de permisos) |
| AM-28 | T | Lector | Personal deshonesto deja pasar sin validar, o modifica la aplicación del lector para aceptar todo | M | No se evita por software: se **detecta** comparando aforo, validaciones y entradas vendidas; conflictos registrados (CS-17) | CA-RF-SUP-01-1 |
| AM-29 | T | Lector | Cambiar la hora del lector para validar fuera de la ventana de ingreso | B | El servidor guarda su propia hora de recepción; aviso si el reloj difiere más de 2 min | Riesgo residual (§5) |
| AM-30 | R | Flujo 5 | El personal niega haber aceptado una entrada duplicada | M | `validacion` con personal, dispositivo, hora y reloj lógico | CA-RF-ING-02-3 |
| AM-31 | D | Flujo 5 | Se cae internet en la sede y no se puede validar | **A** | Decisión local sin conexión; sincronización posterior | CA-RF-ING-01-3; CA-RNF-REN-04-1 |
| AM-32 | E | Flujo 1 | Usar una tarifa reducida sin tener derecho | M | Bandera de verificación en el QR firmado; el lector obliga a confirmar (RF-ING-05) | CA-RF-ING-05-1, 2 |
| AM-33 | S | Flujo 3 | Un servidor falso entrega al lector llaves públicas del atacante | B | CS-01 (TLS con certificado válido); las llaves solo se descargan del origen de la aplicación | V01 §6 (TLS) |

## 4. Alcance 3 — El panel de administración

```plantuml
@startuml dfd_admin
left to right direction
skinparam rectangle {
  BorderStyle dashed
}
actor "Gerencia" as Ger
actor "Finanzas" as Fin
actor "Operaciones" as Ope
actor "Supervisor" as Sup
actor "Admin TI" as Adm
rectangle "Frontera: red interna o internet" {
  component "Navegador\n(área gestión)" as Nav
}
rectangle "Frontera: plataforma Kuntur" {
  component "api\n(RBAC por rol y sede)" as Api
  database "PostgreSQL\n(precios, parámetros,\npersonal, auditoría)" as Pg
}
Ger --> Nav
Fin --> Nav
Ope --> Nav
Sup --> Nav
Adm --> Nav
Nav --> Api : 1. contraseña + TOTP
Nav --> Api : 2. precios, cortesías,\nreembolsos, cancelaciones
Api --> Pg : 3. cambios
Api --> Pg : 4. auditoría (solo inserción)
@enduml
```

| ID | STRIDE | Dónde | Amenaza | Riesgo | Controles | Prueba |
|---|---|---|---|---|---|---|
| AM-40 | S | Flujo 1 | Robar o adivinar la contraseña de un gerente | **A** | CS-06 (segundo factor obligatorio), CS-23 | CA-RF-ADM-02-1 |
| AM-41 | S | Flujo 1 | Usar una sesión de personal que quedó abierta en un equipo compartido | M | Sesión de 12 h; cierre de sesión; lista de sesiones (CS-34) | CA-RF-CLI-19-1; riesgo residual (§5) |
| AM-42 | E | Flujo 2 | Un cajero llama a la API de precios o de reembolsos | **A** | CS-07 | CA-RF-ADM-01-1 |
| AM-43 | E | Flujo 2 | Operar otra sede cambiando un identificador | **A** | CS-07 (la sede se lee del recurso) | CA-RF-SUP-01-3; CA-RF-OPE-01-3 |
| AM-44 | E | Flujo 2 | `admin_ti` se da a sí mismo (o a un cómplice) un rol con más poder | M | Un rol por cuenta; `personal.modificado` en auditoría; `admin_ti` no puede cambiar precios ni reembolsar (E10 §5) | CA-RF-ADM-01-3; riesgo residual (§5) |
| AM-45 | T | Flujo 2 | Un gerente pone un precio casi nulo para beneficiar a alguien | **A** | Piso de precio; CS-09 (segundo gerente si el cambio supera 30 %); CS-21 | CA-RF-GER-08-1, 2; CA-RF-GER-03-1 |
| AM-46 | T | Flujo 2 | Emitir cortesías sin control | M | Cupo de 5 % por función, motivo obligatorio, CS-09 para masivas, CS-21 | CA-RF-GER-09-2, 3 |
| AM-47 | T | Flujo 2 | Reembolsos manuales fraudulentos | M | Motivo obligatorio, tope en el saldo del pago, CS-21, reporte de reembolsos | CA-RF-FIN-02-1; riesgo residual (§5) |
| AM-48 | T | Flujo 3 | Inyección SQL o datos maliciosos en formularios de gestión | M | CS-26 | `seguridad.yml` (SAST y DAST) |
| AM-49 | T, R | Flujo 4 | Alterar o borrar la auditoría para ocultar un cambio | **A** | CS-21, CS-30 | CA-RF-ADM-03-1, 2 |
| AM-50 | R | Flujo 2 | Negar haber hecho un cambio de precio, una cortesía o un reembolso | M | CS-21 (actor, fecha, antes y después) | CA-RF-FIN-04-1 |
| AM-51 | I | Flujo 2 | Extraer datos de clientes por reportes o por el panel | M | Los reportes no llevan datos personales; permiso `reporte.exportar`; documentos enmascarados en la API | CA-RF-FIN-03-1 |
| AM-52 | D | Flujo 2 | Cancelar funciones en masa, por error o con mala intención | M | Permiso limitado a la sede; confirmación en pantalla; auditoría; el reembolso es automático (no hay pérdida para el cliente) | CA-RF-OPE-02-1; riesgo residual (§5) |
| AM-53 | E | Despliegue | La API de pruebas (reiniciar la base, crear sesiones) queda accesible en un entorno público | **A** | CS-35 | V01 §6 (API de pruebas en `demo`) |
| AM-54 | I | Repositorio | Secretos en el repositorio o en una imagen de contenedor | **A** | CS-28, CS-29 | CA-RNF-SEG-06-1 |
| AM-55 | T | Cadena de suministro | Una dependencia vulnerable o maliciosa | M | CS-29 (SCA, versiones fijadas con archivos de bloqueo, escaneo de imágenes) | CA-RNF-SEG-07-1 |

## 5. Riesgos residuales (aceptados y declarados)

Ningún modelo de amenazas termina en "riesgo cero". Lo profesional es decir qué queda y por qué se acepta.

| Riesgo | Por qué se acepta | Qué lo reduciría |
|---|---|---|
| Dos puertas sin conexión aceptan la misma entrada (AM-22) | Solo ocurre con la sede sin internet y dos personas coordinadas; se detecta al sincronizar | QR dinámico (A07 §3); una sola puerta por sala cuando no hay red |
| Personal de puerta deshonesto (AM-28) | No hay control de software contra quien abre la puerta | Conteo físico; revisión de conflictos; rotación de personal |
| Reloj del lector manipulado (AM-29) | Impacto bajo (ingresar algo antes o después de la ventana) | Bloquear el lector si no se sincronizó la hora en las últimas 12 h |
| Quien controla el correo del cliente controla su cuenta | Es inherente al acceso por código al correo | Llave de acceso obligatoria para acciones sensibles; segundo factor del cliente (RF-CLI-18, D) |
| `admin_ti` con mucho poder (AM-44) | El laboratorio no justifica más controles | Aprobación de un segundo administrador para cambios de rol; aviso automático a gerencia |
| Un solo rol aprueba reembolsos manuales (AM-47) | Los requerimientos no piden doble aprobación para reembolsos | Doble aprobación sobre cierto monto (A10) |
| Sesión de personal abierta en un equipo compartido (AM-41) | 12 h es práctico para un turno | Cierre por inactividad de 30 min en taquilla y gestión |
| Si Redis cae en una preventa, la admisión se detiene y la fila se reinicia | Preferible a dejar pasar a todos | Redis con réplica y persistencia |
| La llave maestra vive en una variable de entorno (AM-24) | Es lo que ofrecen los planes gratuitos | Servicio de gestión de llaves; módulo de seguridad de hardware |
| Cancelación masiva por error (AM-52) | El cliente no pierde dinero | Doble confirmación o aprobación cuando hay más de N compras afectadas |

## 6. Cómo mantener vivo este modelo

- Cada funcionalidad nueva que cruce una frontera de confianza añade su fila aquí **antes** de programarse.
- Cada amenaza de riesgo alto debe tener una prueba automática que falle si el control desaparece.
- El modelo se revisa cuando cambia una frontera (por ejemplo, al cambiar el simulador por una pasarela real: revisar AM-03, AM-05, AM-10 y AM-16 con la documentación del proveedor).
