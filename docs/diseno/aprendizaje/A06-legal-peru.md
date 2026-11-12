# A06 · Marco legal peruano y cómo lo atiende el diseño

> **Tipo:** explicación · **Lector:** estudiante
> **Advertencia:** este documento **no es asesoría legal**. Resume lo que el diseño asume sobre cada norma y dónde lo implementa. Todo lo marcado **[A VERIFICAR]** debe confirmarse en la publicación oficial (El Peruano, SUNAT, Indecopi, Ministerio de Justicia) antes de afirmarlo en un entregable; la lista completa está en [E01](../especificacion/E01-alcance-y-supuestos.md) §5. Las normas cambian: anota la fecha en que las consultaste.

## 1. Protección de datos personales (Ley N.º 29733)

### 1.1 Lo esencial de la norma

La Ley N.º 29733 y su reglamento (el vigente es el aprobado por D.S. N.º 016-2024-JUS, en vigor desde el 30 de marzo de 2025 **[A VERIFICAR: AV-08]**) se apoyan en principios. Cada uno se traduce en una decisión de diseño:

| Principio | Qué exige, en simple | Cómo lo atiende el diseño |
|---|---|---|
| Consentimiento | El titular acepta de forma libre, previa, expresa e informada | Casillas separadas y sin marcar; `consentimiento` guarda tipo, versión del texto y fecha (E06 §2, E12 §11) |
| Finalidad | Los datos se usan solo para lo que se informó | Marketing tiene su propio consentimiento, separado del necesario para comprar (RF-CLI-20) |
| Proporcionalidad | Solo los datos necesarios | Registro con correo y nombre; DNI solo cuando una norma lo exige (RN-44); no se pide fecha de nacimiento (S-28) |
| Calidad | Datos exactos y actualizados | El titular corrige sus datos (`PATCH /yo`) |
| Seguridad | Medidas técnicas y organizativas | Cifrado de campos, control de acceso, registros sin datos personales, auditoría (E10) |
| Nivel de protección adecuado | Cuidado al enviar datos fuera del país | La nube gratuita aloja datos fuera del Perú: debe informarse en la política de privacidad **[A VERIFICAR: AV-21]** |

### 1.2 Derechos del titular

| Derecho | Implementación | Estado |
|---|---|---|
| Acceso | `GET /yo/datos` entrega todo lo que el sistema tiene del titular | C |
| Rectificación | `PATCH /yo` | C |
| Cancelación (supresión) | `DELETE /yo`: borra los datos personales; conserva los comprobantes por obligación tributaria (RN-45) | C |
| Oposición y revocación del consentimiento | `PUT /yo/consentimientos/marketing` | C |
| Portabilidad | El archivo de `GET /yo/datos` está en formato estructurado (JSON) **[A VERIFICAR si el reglamento vigente la exige y en qué formato]** | C |

Plazos de respuesta a una solicitud del titular: el sistema los atiende **al instante** por autoservicio; los plazos máximos legales son **[A VERIFICAR]**.

### 1.3 Obligaciones que no son software (el estudiante debe mencionarlas)

- Redactar la **política de privacidad** con: identidad del responsable, finalidades, destinatarios (pasarela, proveedor de comprobantes, proveedor de correo, nube), transferencia internacional, plazo de conservación y cómo ejercer los derechos. El sistema la versiona en `documento_legal`.
- Inscripción de los bancos de datos personales y, según el caso, designación de un oficial de datos personales **[A VERIFICAR]**.
- **Notificación de incidentes de seguridad:** dentro de las 48 horas de conocido, a la autoridad, cuando afecta un gran volumen de datos o de personas (art. 34 del reglamento) **[A VERIFICAR: AV-08]**. El procedimiento es alcance D (A07 §2.16).
- Menores de edad: las cuentas son solo para mayores de 18 años (RN-43), lo que evita tratar datos de menores; el dato "tarifa niño" no identifica a ningún menor.

### 1.4 Conservación

| Dato | Conservación asumida | Motivo |
|---|---|---|
| Cuenta y datos de contacto | Hasta el borrado o 3 años de inactividad (RN-45; la anonimización automática es D) | Finalidad cumplida |
| Comprobantes | Plazo tributario, se asume 5 años **[A VERIFICAR: AV-01]** | Obligación legal |
| Reclamos | Plazo que fije la norma del Libro de Reclamaciones, se asume 2 años **[A VERIFICAR: AV-10]** | Obligación legal |
| Registros técnicos | 30 días; sin datos personales | Diagnóstico |

## 2. Comprobantes de pago electrónicos (SUNAT)

### 2.1 Lo que asume el diseño

| Regla | Supuesto | Dónde está |
|---|---|---|
| Toda venta genera un comprobante | Boleta por defecto; factura si el cliente da RUC y razón social | RN-25; E09 §17.1 |
| Boleta por más de S/ 700 | Debe identificar al adquirente con su documento **[A VERIFICAR: AV-02]** | Parámetro `boleta_monto_dni_centimos`; `DOCUMENTO_REQUERIDO` |
| Devolución de dinero | Nota de crédito vinculada al comprobante original | E09 §17.1 |
| Numeración | Serie + número correlativo sin huecos por serie; la nota de crédito usa una serie que empieza con la letra del comprobante que modifica (`BC01`, `FC01`) **[A VERIFICAR el formato de serie]** | `serie_comprobante` |
| IGV | 18 % incluido en el precio mostrado | RN-15; E09 §1 |
| Conservación | 5 años **[A VERIFICAR: AV-01]**; nunca se borra un comprobante | E10 §7.2 |
| Emisión electrónica real | A través de un operador o proveedor de servicios electrónicos autorizado; aquí se **simula** (S-33) | Puerto `ProveedorComprobantes` |

### 2.2 Tres puntos tributarios que debes verificar antes de defender el diseño

1. **Tributos de las entradas de cine [AV-03].** Además del IGV, en el Perú existe un impuesto municipal a los espectáculos públicos no deportivos, con una tasa específica para el cine. El caso asume "IGV 18 % incluido y nada más" (RN-15). Confirma el tratamiento vigente; si hay otro tributo, afecta el desglose del comprobante, no el precio al cliente.
2. **Cortesías [AV-04].** Entregar una entrada gratis es, en principio, una transferencia a título gratuito: suele requerir comprobante con la leyenda correspondiente y un valor referencial. El diseño emite una boleta con `es_gratuita = true` y total 0, con el precio de lista como referencia.
3. **Reventa [AV-05].** El caso asume (RN-35) nota de crédito al vendedor y boleta al comprador. Otra lectura posible es que Kuntur solo cobra una **comisión por intermediación** (un servicio distinto, con su propio comprobante) y la entrada cambia de titular. La elección cambia qué comprobantes se emiten; el diseño lo aísla en el finalizador de reventa (E09 §11.3) para poder cambiarlo.

## 3. Libro de Reclamaciones (Código de Protección y Defensa del Consumidor)

### 3.1 Lo esencial

Todo proveedor que atiende al público debe tener un Libro de Reclamaciones; si vende por internet, uno **virtual**, accesible desde el sitio. Base: Ley N.º 29571 y el Reglamento del Libro de Reclamaciones (D.S. N.º 011-2011-PCM y modificatorias, entre ellas el D.S. N.º 101-2022-PCM).

| Exigencia | Cómo la atiende el diseño |
|---|---|
| Enlace visible al Libro de Reclamaciones | En el pie de todas las pantallas del área `cliente` (E12 §11) |
| Distinguir **reclamo** (disconformidad con el producto o servicio) de **queja** (malestar con la atención) | Campo `tipo` |
| Hoja de reclamación con datos del consumidor, del bien contratado, el detalle y el pedido | Campos de `reclamo` (E06 §11, E07 §10.1) **[A VERIFICAR el formato exacto: AV-10]** |
| Numeración correlativa | `LR-<año>-<número>` |
| Entregar copia al consumidor | Correo de constancia inmediato con el número |
| Responder en **15 días hábiles**, improrrogables | `vence_en` calculado en días hábiles; aviso al supervisor antes de vencer **[A VERIFICAR: AV-09]** |
| Reclamo de un menor | Datos del padre, madre o apoderado (`es_menor`, `apoderado_nombre`) |
| Conservar los reclamos | Nunca se borran por la API |

Presentar un reclamo **no** requiere tener cuenta ni haber comprado: por eso la ruta es pública.

Cálculo de días hábiles: de lunes a viernes, sin feriados nacionales. La lista de feriados es un dato de configuración que hay que mantener cada año.

### 3.2 Lo que no es software

Formación del personal para atender reclamos; reporte de reclamaciones a Indecopi cuando corresponda según el tamaño del proveedor **[A VERIFICAR]**; aviso físico del Libro de Reclamaciones en cada sede.

## 4. Protección al consumidor y política de cancelación

### 4.1 Principios del Código que tocan al sistema

| Principio | Cómo se refleja |
|---|---|
| **Información relevante y veraz:** el precio anunciado es el precio total | El precio mostrado incluye impuestos y no hay cargos añadidos (RN-15); el precio se fija al apartar (RN-16) |
| **Idoneidad:** lo que se entrega corresponde a lo ofrecido | Si la función se cancela o cambia, el cliente elige reembolso o cambio (RN-29) |
| **No a los métodos coercitivos:** nada preseleccionado que cueste dinero | No hay productos añadidos por defecto; el consentimiento de marketing no viene marcado |
| **Derecho a reclamar** | Libro de Reclamaciones (§3) |
| **Trato no discriminatorio** | Los precios dinámicos dependen del día, la hora y la ocupación; **nunca** de quién es el cliente, de su historial ni de su dispositivo |

Sobre los **precios dinámicos**: son legítimos si son transparentes (el cliente ve el precio antes de comprometerse) y no discriminan por características personales. Por diseño, el motor de precios no recibe ningún dato del cliente (E09 §2.1): es imposible que personalice el precio.

Sobre la **reventa**: el diseño limita el precio al valor pagado (RN-32), lo que evita el sobreprecio. Si existe alguna restricción legal específica a la reventa de entradas de espectáculos, debe verificarse **[A VERIFICAR]**.

### 4.2 Texto propuesto de la política de cancelación y reembolso

Para `documento_legal` de tipo `politica_cancelacion` (el estudiante debe revisarlo; RNF-LEG-04):

> **Política de cancelación y reembolso de Kuntur Cines**
>
> 1. **Cancelación por el cliente.** Puedes cancelar tu compra hasta 2 horas antes del inicio de la función. Te devolveremos el 100 % de lo pagado al mismo medio de pago. Si pagaste en efectivo, la devolución se hace en la taquilla de la sede. Emitiremos la nota de crédito correspondiente.
> 2. **Después de ese plazo** no hay devolución por decisión del cliente. Puedes ofrecer tu entrada en la reventa de la plataforma hasta el inicio de la función.
> 3. **Cancelación o reprogramación por Kuntur Cines.** Si cancelamos o reprogramamos una función, te avisaremos por la aplicación y por correo. Podrás elegir entre la devolución del 100 % o el cambio a otra función de la misma película sin costo adicional. Si no eliges en 48 horas, te devolveremos el dinero automáticamente.
> 4. **Fallas en el pago.** Si se realiza un cobro y no podemos emitir tu entrada, te devolveremos el importe completo de forma automática, sin que tengas que solicitarlo.
> 5. **Plazo de la devolución.** Ordenamos la devolución de inmediato; el tiempo en que la verás reflejada depende de tu banco o billetera.
> 6. **Entradas que no admiten devolución ni reventa:** las cortesías. Las entradas con tarifa reducida admiten devolución pero no reventa.
> 7. **Tarifas reducidas.** Las entradas de niño, adulto mayor y persona con discapacidad requieren mostrar el documento que lo acredite al ingresar. Si no lo presentas, podrás pagar la diferencia en taquilla.
> 8. **Reventa.** El precio de reventa no puede superar lo que pagaste. Kuntur Cines descuenta una comisión del 10 % del precio de reventa. Mientras tu entrada está publicada no sirve para ingresar.
> 9. **Reclamos.** Puedes presentar un reclamo o una queja en nuestro Libro de Reclamaciones virtual; responderemos en un máximo de 15 días hábiles.

Cada punto corresponde a una regla que el sistema **hace cumplir** (RN-27 a RN-34): la política no es un texto aparte, es la descripción de lo que el software hace. Esa correspondencia es lo que se defiende en RNF-LEG-04.

## 5. Otras normas que tocan el diseño

| Norma | Qué toca | Estado |
|---|---|---|
| Ley N.º 29973, Ley General de la Persona con Discapacidad | Espacios accesibles en la sala (RN-08) y posibles descuentos obligatorios en espectáculos **[A VERIFICAR: AV-07, AV-20]**. El caso fija −30 % como dato | Parámetro por tipo de entrada: se ajusta sin tocar código |
| Normas de accesibilidad en edificaciones | Número mínimo de espacios para silla de ruedas por sala **[A VERIFICAR: AV-07]** | Dato de la distribución de cada sala |
| Normas sobre la persona adulta mayor | Posibles beneficios tarifarios **[A VERIFICAR: AV-20]** | Parámetro por tipo de entrada |
| Normas sobre correo comercial no solicitado | El correo de marketing exige consentimiento y forma de darse de baja | No hay correo de marketing en esta versión; el consentimiento ya se registra |
| Clasificación de películas | Categorías y verificación de edad **[A VERIFICAR: AV-06]** | `pelicula.clasificacion`; aviso en el lector (RF-ING-05) |
| Normas de pagos | Los datos de tarjeta solo los trata la pasarela (estándar PCI DSS de la industria) | El sistema nunca los recibe (RNF-SEG-04) |
| Accesibilidad web | WCAG 2.1 AA es un requisito del curso (RNF-USA-03), no necesariamente una obligación legal para privados **[A VERIFICAR]** | E12 §4 y §5 |

## 6. Lista de verificación legal para tus entregables

- [ ] Confirmé cada dato marcado [A VERIFICAR] en la fuente oficial y anoté la fecha de consulta.
- [ ] Cité las normas desde su publicación oficial, en APA 7 (G05 §10).
- [ ] La política de privacidad menciona a cada tercero que recibe datos y la transferencia internacional.
- [ ] La política de cancelación (4.2) coincide con los parámetros configurados en el sistema.
- [ ] Puedo mostrar, para cada derecho del titular, la pantalla o la ruta que lo hace efectivo.
- [ ] Puedo mostrar un reclamo de prueba: constancia, plazo de vencimiento y respuesta.
- [ ] Puedo mostrar un comprobante y su nota de crédito emitidos por el simulador, y explicar qué cambiaría con un proveedor real.
- [ ] Dejé claro que Kuntur es ficticia y que no se emitieron comprobantes con validez tributaria.
