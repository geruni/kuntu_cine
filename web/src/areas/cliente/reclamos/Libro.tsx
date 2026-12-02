// Libro de Reclamaciones: hoja de reclamación y constancia (E12 §3, §11; RF-CLI-22; E07 §10.1).
// Se puede presentar sin cuenta; con sesión de cliente queda ligado a la cuenta (duda 323). La
// constancia muestra el código de seguimiento grande y solo aquí: no se guarda en claro ni va en el
// correo (duda 321), así que tampoco se pone en la URL ni en el historial.
import './reclamos.css'

import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { ConstanciaReclamo } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import {
  cuerpoReclamo,
  erroresDelServidor,
  HOJA_VACIA,
  NOMBRE_CAMPO,
  revisarHoja,
  type CampoHoja,
  type HojaReclamo,
} from './logica'
import { NavLibro } from './NavLibro'

export function Libro() {
  const [constancia, setConstancia] = useState<ConstanciaReclamo | null>(null)
  return constancia ? (
    <Constancia constancia={constancia} alOtro={() => setConstancia(null)} />
  ) : (
    <Hoja alRegistrar={setConstancia} />
  )
}

function Hoja({ alRegistrar }: { alRegistrar: (c: ConstanciaReclamo) => void }) {
  const { cuenta } = useSesion()
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  // Con sesión de cliente se proponen su nombre y su correo; se pueden cambiar.
  const [hoja, setHoja] = useState<HojaReclamo>(() =>
    cuenta?.tipo === 'cliente' ? { ...HOJA_VACIA, nombre: cuenta.nombre, correo: cuenta.correo } : HOJA_VACIA,
  )
  const [errores, setErrores] = useState<Partial<Record<CampoHoja, string>>>({})
  const resumen = useRef<HTMLDivElement>(null)
  const accion = useAccion()

  const poner = <C extends CampoHoja>(campo: C, valor: HojaReclamo[C]) => setHoja((h) => ({ ...h, [campo]: valor }))

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const encontrados = revisarHoja(hoja)
    setErrores(encontrados)
    if (Object.keys(encontrados).length > 0) {
      // El resumen se anuncia (role="alert") y recibe el foco (E12 §5, 3.3.1).
      requestAnimationFrame(() => resumen.current?.focus())
      return
    }
    const r = await accion.ejecutar(() => api.post('/api/v1/reclamos', { cuerpo: cuerpoReclamo(hoja) }))
    if (r.ok) {
      window.scrollTo({ top: 0 })
      alRegistrar(r.valor)
    } else {
      setErrores(erroresDelServidor(r.error))
    }
  }

  const listaErrores = Object.keys(errores) as CampoHoja[]
  const campo = (c: CampoHoja) => ({
    error: errores[c],
    idError: `${c}-error`,
  })

  return (
    <>
      <Titulo texto="Libro de Reclamaciones">Libro de Reclamaciones</Titulo>
      <NavLibro />
      <p>
        Conforme al Código de Protección y Defensa del Consumidor, Kuntur Cines cuenta con un Libro de Reclamaciones
        virtual. Te responderemos por correo dentro de los 15 días hábiles siguientes.
      </p>
      <p className="meta">
        <strong>Reclamo:</strong> disconformidad con lo que compraste. <strong>Queja:</strong> malestar con la atención
        que recibiste. Presentar un reclamo no impide acudir a otras vías de solución ni es requisito para presentar una
        denuncia ante INDECOPI.
      </p>

      <form className="hoja-reclamos" noValidate onSubmit={(e) => void enviar(e)}>
        {listaErrores.length > 0 && (
          <div ref={resumen} tabIndex={-1} className="alerta error" role="alert">
            <p>Completa o corrige los campos obligatorios marcados:</p>
            <ul>
              {listaErrores.map((c) => (
                <li key={c}>
                  <a href={`#${c}`}>{NOMBRE_CAMPO[c]}</a>
                </li>
              ))}
            </ul>
          </div>
        )}

        <fieldset className="grupo-reclamos">
          <legend>1. ¿Qué quieres presentar?</legend>
          <Opciones
            nombre="tipo"
            leyenda="Reclamo o queja"
            valor={hoja.tipo}
            opciones={[
              { valor: 'reclamo', texto: 'Reclamo', ayuda: 'Sobre el producto o servicio que compraste.' },
              { valor: 'queja', texto: 'Queja', ayuda: 'Sobre la atención que recibiste.' },
            ]}
            error={errores.tipo}
            alCambiar={(v) => poner('tipo', v as HojaReclamo['tipo'])}
          />
          <Fila id="sede_id" etiqueta="Sede" error={errores.sede_id}>
            {sedes.carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando las sedes" />}
            {sedes.carga.estado === 'error' && <ErrorConReintento error={sedes.carga.error} reintentar={sedes.reintentar} />}
            {sedes.carga.estado === 'listo' && (
              <select
                id="sede_id"
                value={hoja.sede_id}
                onChange={(e) => poner('sede_id', e.target.value)}
                aria-invalid={errores.sede_id ? true : undefined}
                aria-describedby={errores.sede_id ? 'sede_id-error' : undefined}
              >
                <option value="">Elige la sede</option>
                {sedes.carga.datos.items.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.nombre}
                  </option>
                ))}
              </select>
            )}
          </Fila>
        </fieldset>

        <fieldset className="grupo-reclamos">
          <legend>2. Tus datos</legend>
          <Texto id="nombre" etiqueta="Nombre completo" valor={hoja.nombre} alCambiar={(v) => poner('nombre', v)} autocompletar="name" {...campo('nombre')} />
          <div className="par-reclamos">
            <Fila id="doc_tipo" etiqueta="Tipo de documento">
              <select id="doc_tipo" value={hoja.doc_tipo} onChange={(e) => poner('doc_tipo', e.target.value as HojaReclamo['doc_tipo'])}>
                <option value="dni">DNI</option>
                <option value="ce">Carné de extranjería</option>
                <option value="pasaporte">Pasaporte</option>
                <option value="ruc">RUC</option>
              </select>
            </Fila>
            <Texto id="doc_numero" etiqueta="Número de documento" valor={hoja.doc_numero} alCambiar={(v) => poner('doc_numero', v)} modo={hoja.doc_tipo === 'dni' || hoja.doc_tipo === 'ruc' ? 'numeric' : 'text'} {...campo('doc_numero')} />
          </div>
          <Texto id="domicilio" etiqueta="Domicilio" valor={hoja.domicilio} alCambiar={(v) => poner('domicilio', v)} autocompletar="street-address" {...campo('domicilio')} />
          <div className="par-reclamos">
            <Texto id="correo" etiqueta="Correo electrónico" tipo="email" valor={hoja.correo} alCambiar={(v) => poner('correo', v)} autocompletar="email" ayuda="Aquí te enviaremos la constancia y la respuesta." {...campo('correo')} />
            <Texto id="telefono" etiqueta="Teléfono (opcional)" tipo="tel" valor={hoja.telefono} alCambiar={(v) => poner('telefono', v)} autocompletar="tel" {...campo('telefono')} />
          </div>
          <label className="casilla" htmlFor="es_menor">
            <input id="es_menor" type="checkbox" checked={hoja.es_menor} onChange={(e) => poner('es_menor', e.target.checked)} />
            <span>Quien reclama es menor de edad (lo presenta su padre, madre o apoderado)</span>
          </label>
          {hoja.es_menor && (
            <Texto id="apoderado_nombre" etiqueta="Nombre del padre, madre o apoderado" valor={hoja.apoderado_nombre} alCambiar={(v) => poner('apoderado_nombre', v)} {...campo('apoderado_nombre')} />
          )}
        </fieldset>

        <fieldset className="grupo-reclamos">
          <legend>3. Lo que pasó</legend>
          <Opciones
            nombre="bien_tipo"
            leyenda="¿Sobre un producto o un servicio?"
            valor={hoja.bien_tipo}
            opciones={[
              { valor: 'producto', texto: 'Producto', ayuda: 'Por ejemplo, algo de la dulcería.' },
              { valor: 'servicio', texto: 'Servicio', ayuda: 'Por ejemplo, una función o una entrada.' },
            ]}
            error={errores.bien_tipo}
            alCambiar={(v) => poner('bien_tipo', v as HojaReclamo['bien_tipo'])}
          />
          <div className="par-reclamos">
            <Texto id="monto_reclamado" etiqueta="Monto reclamado en soles (opcional)" modo="decimal" valor={hoja.monto_reclamado} alCambiar={(v) => poner('monto_reclamado', v)} ayuda="Por ejemplo, 18.50." {...campo('monto_reclamado')} />
            <Texto id="codigo_compra" etiqueta="Código de compra (opcional)" valor={hoja.codigo_compra} alCambiar={(v) => poner('codigo_compra', v)} ayuda="Empieza con KC-; está en tu correo de compra." {...campo('codigo_compra')} />
          </div>
          <Area id="descripcion" etiqueta="Detalle de lo ocurrido" valor={hoja.descripcion} alCambiar={(v) => poner('descripcion', v)} {...campo('descripcion')} />
          <Area id="pedido" etiqueta="Pedido del consumidor" valor={hoja.pedido} alCambiar={(v) => poner('pedido', v)} ayuda="Qué solución esperas de nosotros." {...campo('pedido')} />
        </fieldset>

        {accion.error !== null && Object.keys(erroresDelServidor(accion.error)).length === 0 && (
          <p className="alerta error" role="alert">
            {mensajeDeError(accion.error)} No se registró el reclamo.
          </p>
        )}
        <button type="submit" className="boton" aria-disabled={accion.ocupado || undefined}>
          {accion.ocupado ? 'Enviando…' : 'Enviar reclamo'}
        </button>
      </form>
    </>
  )
}

function Constancia({ constancia, alOtro }: { constancia: ConstanciaReclamo; alOtro: () => void }) {
  const [copiado, setCopiado] = useState<string | null>(null)

  async function copiar() {
    try {
      await navigator.clipboard.writeText(constancia.codigo_seguimiento)
      setCopiado('Copiaste el código.')
    } catch {
      setCopiado('No se pudo copiar: anótalo a mano.')
    }
  }

  return (
    <>
      <Titulo texto="Reclamo registrado">Tu reclamo quedó registrado</Titulo>
      {/* El número y el código van primero y juntos: es lo único que se necesita para seguirlo. */}
      <section className="constancia-reclamos" aria-labelledby="titulo-constancia">
        <h2 id="titulo-constancia" className="solo-lectores">
          Constancia
        </h2>
        <dl>
          <div>
            <dt>Número de reclamo</dt>
            <dd className="numero-reclamos">{constancia.numero}</dd>
          </div>
          <div>
            <dt>Código de seguimiento</dt>
            <dd className="codigo-reclamos">{constancia.codigo_seguimiento}</dd>
          </div>
          <div>
            <dt>Plazo de respuesta</dt>
            <dd>hasta el {diaYHora(constancia.vence_en)}</dd>
          </div>
        </dl>
        <div className="acciones-reclamos">
          <button type="button" className="boton secundario" onClick={() => void copiar()}>
            Copiar el código
          </button>
          <span role="status" aria-live="polite" className="meta">
            {copiado}
          </span>
        </div>
      </section>
      <div className="alerta info">
        <p>
          <strong>Guarda el código ahora.</strong> Solo se muestra en esta pantalla: no lo enviamos por correo. Con el número
          y el código puedes ver el estado y la respuesta sin ingresar a tu cuenta.
        </p>
      </div>
      <p>Te enviamos una copia de la hoja a tu correo. La respuesta también llegará por correo.</p>
      <div className="acciones-reclamos">
        <Link className="boton" to="/libro-reclamaciones/seguimiento">
          Ir al seguimiento
        </Link>
        <button type="button" className="boton secundario" onClick={alOtro}>
          Presentar otro
        </button>
      </div>
    </>
  )
}

// --- campos -----------------------------------------------------------------------------------

function Fila({ id, etiqueta, error, children }: { id: string; etiqueta: string; error?: string; children: ReactNode }) {
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      {children}
      {error && (
        <span id={`${id}-error`} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}

function Texto({
  id,
  etiqueta,
  valor,
  alCambiar,
  error,
  idError,
  ayuda,
  tipo = 'text',
  modo,
  autocompletar = 'off',
}: {
  id: string
  etiqueta: string
  valor: string
  alCambiar: (v: string) => void
  error?: string
  idError: string
  ayuda?: string
  tipo?: string
  modo?: 'numeric' | 'decimal' | 'text'
  autocompletar?: string
}) {
  const describe = [error ? idError : null, ayuda ? `${id}-ayuda` : null].filter(Boolean).join(' ') || undefined
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <input
        id={id}
        type={tipo}
        inputMode={modo}
        value={valor}
        autoComplete={autocompletar}
        onChange={(e) => alCambiar(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describe}
      />
      {ayuda && (
        <span id={`${id}-ayuda`} className="ayuda">
          {ayuda}
        </span>
      )}
      {error && (
        <span id={idError} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}

function Area({
  id,
  etiqueta,
  valor,
  alCambiar,
  error,
  idError,
  ayuda,
}: {
  id: string
  etiqueta: string
  valor: string
  alCambiar: (v: string) => void
  error?: string
  idError: string
  ayuda?: string
}) {
  const describe = [error ? idError : null, ayuda ? `${id}-ayuda` : null].filter(Boolean).join(' ') || undefined
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <textarea
        id={id}
        value={valor}
        maxLength={4000}
        onChange={(e) => alCambiar(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describe}
      />
      {ayuda && (
        <span id={`${id}-ayuda`} className="ayuda">
          {ayuda}
        </span>
      )}
      {error && (
        <span id={idError} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}

/** Radios con su leyenda. La ayuda de cada opción va fuera de la etiqueta: el nombre accesible del
 * radio es solo "Reclamo", "Queja", "Producto" o "Servicio" (duda 97). */
function Opciones({
  nombre,
  leyenda,
  valor,
  opciones,
  error,
  alCambiar,
}: {
  nombre: string
  leyenda: string
  valor: string
  opciones: { valor: string; texto: string; ayuda: string }[]
  error?: string
  alCambiar: (v: string) => void
}) {
  return (
    <fieldset
      id={nombre}
      tabIndex={-1}
      className="opciones-reclamos"
      aria-invalid={error ? true : undefined}
      aria-describedby={error ? `${nombre}-error` : undefined}
    >
      <legend>{leyenda}</legend>
      {opciones.map((o) => (
        <div key={o.valor} className="opcion-reclamos">
          <input
            type="radio"
            id={`${nombre}-${o.valor}`}
            name={nombre}
            value={o.valor}
            checked={valor === o.valor}
            onChange={() => alCambiar(o.valor)}
            aria-describedby={`${nombre}-${o.valor}-ayuda`}
          />
          <label htmlFor={`${nombre}-${o.valor}`}>{o.texto}</label>
          <span id={`${nombre}-${o.valor}-ayuda`} className="meta">
            {o.ayuda}
          </span>
        </div>
      ))}
      {error && (
        <span id={`${nombre}-error`} className="error-campo">
          {error}
        </span>
      )}
    </fieldset>
  )
}
