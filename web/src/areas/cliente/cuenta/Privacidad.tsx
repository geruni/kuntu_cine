// Mi cuenta → Privacidad (E12 §11; RF-CLI-20; E07 §3; E10 §7.2). Interruptor de marketing (solo
// cambia marketing), "Descargar mis datos" (`GET /yo/datos`, un archivo JSON) y "Borrar mi cuenta":
// explica qué se conserva y por qué, pide el código enviado al correo (E10 §2.3) y llama a
// `DELETE /yo`. Tras el `204` ya no hay sesión: se vuelve a la cartelera sin cuenta.
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { api, pedirArchivo } from '../../../api/cliente'
import { useAccion } from '../../../componentes/accion'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { guardarArchivo } from '../../../componentes/descarga'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora } from '../../../componentes/formatos'
import { borrarDatosLocales } from '../../../sin_conexion/almacen'
import { codigoDeAcceso, nombreArchivoDatos, SE_BORRA, SE_CONSERVA } from './logica'

const OPERACIONES = [
  'GET /api/v1/yo/consentimientos',
  'PUT /api/v1/yo/consentimientos/marketing',
  'GET /api/v1/yo/datos',
  'DELETE /api/v1/yo',
] as const

export function Privacidad() {
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <MiPrivacidad />
    </ExigeSesion>
  )
}

function MiPrivacidad() {
  return (
    <>
      <Marketing />
      <Descarga />
      <Borrado />
    </>
  )
}

function Marketing() {
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/yo/consentimientos', { senal }), [])
  const accion = useAccion()
  // Lo que respondió el servidor al último cambio; hasta entonces, lo que se cargó.
  const [respuesta, setRespuesta] = useState<{ otorgado: boolean; registrado_en: string | null } | null>(null)
  const marketing = respuesta ?? (carga.estado === 'listo' ? carga.datos.marketing : null)

  async function cambiar(otorgado: boolean) {
    // Mientras guarda no se acepta otro cambio. No se usa `disabled`: un control que se desactiva
    // con el foco encima lo pierde y el teclado vuelve al inicio de la página (E12 §5, 2.4.3).
    if (accion.ocupado) return
    const r = await accion.ejecutar(() => api.put('/api/v1/yo/consentimientos/marketing', { cuerpo: { otorgado } }))
    if (r.ok) setRespuesta(r.valor.marketing)
  }

  return (
    <section className="bloque-cuenta" aria-labelledby="titulo-marketing">
      <h2 id="titulo-marketing">Correos de novedades</h2>
      {carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando tus preferencias" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {marketing && (
        <>
          <label className="interruptor-cuenta">
            <input
              type="checkbox"
              role="switch"
              checked={marketing.otorgado}
              aria-disabled={accion.ocupado || undefined}
              aria-describedby="ayuda-marketing"
              onChange={(e) => void cambiar(e.target.checked)}
            />
            <span>Recibir correos de marketing con estrenos, promociones y novedades</span>
          </label>
          <p id="ayuda-marketing" className="estado-interruptor-cuenta" role="status" aria-live="polite">
            {accion.ocupado
              ? 'Guardando…'
              : marketing.otorgado
                ? `Activado${marketing.registrado_en ? ` desde el ${diaYHora(marketing.registrado_en)}` : ''}. Puedes desactivarlo cuando quieras.`
                : 'Desactivado. Igual te enviaremos tus entradas, comprobantes y avisos de tus compras.'}
          </p>
          <p className="meta">Esto no cambia los términos ni la política de privacidad que aceptaste.</p>
        </>
      )}
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error)} No se cambió tu preferencia.
        </p>
      )}
    </section>
  )
}

function Descarga() {
  const accion = useAccion()
  const [listo, setListo] = useState(false)

  async function descargar() {
    setListo(false)
    const r = await accion.ejecutar(() => pedirArchivo('/api/v1/yo/datos'))
    if (r.ok) {
      guardarArchivo(r.valor.contenido, nombreArchivoDatos(r.valor.nombre, new Date()))
      setListo(true)
    }
  }

  return (
    <section className="bloque-cuenta" aria-labelledby="titulo-descarga">
      <h2 id="titulo-descarga">Tus datos</h2>
      <p>
        Descarga un archivo con todo lo que guardamos de ti: tu cuenta, tus consentimientos, compras, entradas, reclamos y
        sesiones. Por seguridad no incluye los códigos QR de tus entradas; esos están en Mis entradas.
      </p>
      <div>
        <button type="button" className="boton secundario" disabled={accion.ocupado} onClick={() => void descargar()}>
          {accion.ocupado ? 'Preparando el archivo…' : 'Descargar mis datos'}
        </button>
      </div>
      <div role="status" aria-live="polite">
        {listo && <p className="alerta info">Listo: tu navegador descargó el archivo. Guárdalo en un lugar seguro.</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error)}
        </p>
      )}
    </section>
  )
}

type PasoBorrado = 'cerrado' | 'explicado' | 'codigo'

function Borrado() {
  const { cuenta, establecer } = useSesion()
  const navegar = useNavigate()
  const [paso, setPaso] = useState<PasoBorrado>('cerrado')
  const [codigo, setCodigo] = useState('')
  const [errorCodigo, setErrorCodigo] = useState<string | null>(null)
  const envio = useAccion()
  const borrado = useAccion()

  async function enviarCodigo() {
    if (!cuenta) return
    const r = await envio.ejecutar(() => api.post('/api/v1/autenticacion/codigos', { cuerpo: { correo: cuenta.correo } }))
    if (r.ok) setPaso('codigo')
  }

  async function borrar(e: FormEvent) {
    e.preventDefault()
    const limpio = codigoDeAcceso(codigo)
    if (!limpio) {
      setErrorCodigo('Escribe el código de 6 cifras que te enviamos.')
      return
    }
    setErrorCodigo(null)
    const r = await borrado.ejecutar(() => api.delete('/api/v1/yo', { cuerpo: { codigo: limpio } }))
    if (r.ok) {
      // Primero se sale de esta pantalla (exige sesión): si no, mandaría a "Ingresar".
      await Promise.resolve(navegar('/', { replace: true }))
      await borrarDatosLocales()
      establecer(null)
    }
  }

  return (
    <section className="bloque-cuenta peligro-cuenta" aria-labelledby="titulo-borrado">
      <h2 id="titulo-borrado">Borrar tu cuenta</h2>
      {paso === 'cerrado' ? (
        <>
          <p>Si borras tu cuenta, no podrás recuperarla. Antes te diremos qué se borra y qué se conserva.</p>
          <div>
            <button type="button" className="boton peligro" onClick={() => setPaso('explicado')}>
              Borrar mi cuenta
            </button>
          </div>
        </>
      ) : (
        <>
          <p>
            <strong>Se borra:</strong>
          </p>
          <ul>
            {SE_BORRA.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          <p>
            <strong>Se conserva, y por qué:</strong>
          </p>
          <ul>
            {SE_CONSERVA.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          <p className="meta">
            No se puede borrar mientras tengas entradas para funciones que aún no pasan, una compra o un reembolso en
            curso.
          </p>
          {paso === 'explicado' && (
            <div className="acciones-cuenta">
              <button
                type="button"
                className="boton"
                disabled={envio.ocupado}
                onClick={() => void enviarCodigo()}
              >
                {envio.ocupado ? 'Enviando…' : 'Enviar código a mi correo'}
              </button>
              <button type="button" className="boton secundario" onClick={() => setPaso('cerrado')}>
                No, conservar mi cuenta
              </button>
            </div>
          )}
          {envio.error !== null && (
            <p className="alerta error" role="alert">
              {mensajeDeError(envio.error)}
            </p>
          )}
          {paso === 'codigo' && (
            <form className="formulario" noValidate onSubmit={(e) => void borrar(e)}>
              <p role="status">Te enviamos un código de 6 cifras a {cuenta?.correo}. Vence en 10 minutos.</p>
              <div className="campo codigo-cuenta">
                <label htmlFor="codigo-borrado">Código del correo</label>
                <input
                  id="codigo-borrado"
                  className="codigo-input"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={9}
                  value={codigo}
                  onChange={(e) => setCodigo(e.target.value)}
                  aria-invalid={errorCodigo ? true : undefined}
                  aria-describedby={errorCodigo ? 'codigo-borrado-error' : undefined}
                />
                {errorCodigo && (
                  <span id="codigo-borrado-error" className="error-campo">
                    {errorCodigo}
                  </span>
                )}
              </div>
              {borrado.error !== null && (
                <p className="alerta error" role="alert">
                  {mensajeDeError(borrado.error)}
                </p>
              )}
              <button type="submit" className="boton peligro" disabled={borrado.ocupado}>
                {borrado.ocupado ? 'Borrando…' : 'Borrar definitivamente'}
              </button>
              <button
                type="button"
                className="boton-enlace"
                disabled={envio.ocupado}
                onClick={() => void enviarCodigo()}
              >
                Enviar otro código
              </button>
              <button type="button" className="boton secundario" onClick={() => setPaso('cerrado')}>
                No, conservar mi cuenta
              </button>
            </form>
          )}
        </>
      )}
    </section>
  )
}
