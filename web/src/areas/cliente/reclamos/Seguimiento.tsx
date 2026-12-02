// Seguimiento de un reclamo sin cuenta (RF-CLI-22; E07 §10): número y código de seguimiento. Un
// número que no existe o un código incorrecto dan lo mismo (`NO_ENCONTRADO`, duda 321): la pantalla
// no dice cuál de los dos falló. El código distingue mayúsculas: se convierte al escribirlo.
import './reclamos.css'

import { useState, type FormEvent } from 'react'

import { api, ErrorApi } from '../../../api/cliente'
import type { SeguimientoReclamo } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { mensajeDeError } from '../../../componentes/errores'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import {
  ESTADO_RECLAMO,
  normalizarCodigoSeguimiento,
  normalizarNumeroReclamo,
  numeroReclamoValido,
} from './logica'
import { NavLibro } from './NavLibro'

export function Seguimiento() {
  const [numero, setNumero] = useState('')
  const [codigo, setCodigo] = useState('')
  const [errores, setErrores] = useState<{ numero?: string; codigo?: string }>({})
  const [resultado, setResultado] = useState<SeguimientoReclamo | null>(null)
  const accion = useAccion()

  async function consultar(e: FormEvent) {
    e.preventDefault()
    const n = normalizarNumeroReclamo(numero)
    const c = normalizarCodigoSeguimiento(codigo)
    const encontrados: typeof errores = {}
    if (!numeroReclamoValido(n)) encontrados.numero = 'Escribe el número como aparece en tu constancia, por ejemplo LR-2026-000012.'
    if (c.replace(/-/g, '').length < 6) encontrados.codigo = 'Escribe el código de seguimiento de tu constancia.'
    setErrores(encontrados)
    setResultado(null)
    if (Object.keys(encontrados).length > 0) return
    const r = await accion.ejecutar(() =>
      api.get('/api/v1/reclamos/{numero}', { ruta: { numero: n }, consulta: { codigo_seguimiento: c } }),
    )
    if (r.ok) setResultado(r.valor)
  }

  const noEncontrado = accion.error instanceof ErrorApi && accion.error.codigo === 'NO_ENCONTRADO'

  return (
    <>
      <Titulo texto="Seguimiento de un reclamo">Libro de Reclamaciones</Titulo>
      <NavLibro />
      <form className="formulario" noValidate onSubmit={(e) => void consultar(e)} aria-labelledby="titulo-seguimiento">
        <h2 id="titulo-seguimiento">Seguimiento de un reclamo</h2>
        <p className="meta">Con el número y el código de tu constancia ves el estado y la respuesta, sin ingresar.</p>
        <div className="campo">
          <label htmlFor="numero-reclamo">Número de reclamo</label>
          <input
            id="numero-reclamo"
            value={numero}
            autoComplete="off"
            placeholder="LR-2026-000012"
            onChange={(e) => setNumero(e.target.value.toUpperCase())}
            aria-invalid={errores.numero ? true : undefined}
            aria-describedby={errores.numero ? 'numero-reclamo-error' : undefined}
          />
          {errores.numero && (
            <span id="numero-reclamo-error" className="error-campo">
              {errores.numero}
            </span>
          )}
        </div>
        <div className="campo">
          <label htmlFor="codigo-seguimiento">Código de seguimiento</label>
          <input
            id="codigo-seguimiento"
            value={codigo}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            onChange={(e) => setCodigo(e.target.value.toUpperCase())}
            aria-invalid={errores.codigo ? true : undefined}
            aria-describedby={['ayuda-codigo-seguimiento', errores.codigo ? 'codigo-seguimiento-error' : null].filter(Boolean).join(' ')}
          />
          <span id="ayuda-codigo-seguimiento" className="ayuda">
            Son 12 letras y números, como ABCD-2345-EFGH. Lo viste al presentar el reclamo.
          </span>
          {errores.codigo && (
            <span id="codigo-seguimiento-error" className="error-campo">
              {errores.codigo}
            </span>
          )}
        </div>
        <button type="submit" className="boton" aria-disabled={accion.ocupado || undefined}>
          {accion.ocupado ? 'Consultando…' : 'Consultar'}
        </button>
      </form>

      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {noEncontrado
            ? 'No encontramos un reclamo con ese número y ese código. Revisa los dos datos de tu constancia (el código distingue letras de números) e inténtalo de nuevo.'
            : mensajeDeError(accion.error)}
        </p>
      )}

      {resultado && (
        <section className="bloque-reclamos" aria-labelledby="titulo-resultado" role="status">
          <h2 id="titulo-resultado">
            {resultado.tipo === 'queja' ? 'Queja' : 'Reclamo'} {resultado.numero}
          </h2>
          <dl className="datos-reclamos">
            <div>
              <dt>Estado</dt>
              <dd>
                <span className="estado-reclamos">{ESTADO_RECLAMO[resultado.estado] ?? resultado.estado}</span>
              </dd>
            </div>
            <div>
              <dt>Presentado</dt>
              <dd>{diaYHora(resultado.registrado_en)}</dd>
            </div>
            <div>
              <dt>{resultado.respondido_en ? 'Respondido' : 'Plazo de respuesta'}</dt>
              <dd>{diaYHora(resultado.respondido_en ?? resultado.vence_en)}</dd>
            </div>
          </dl>
          {resultado.respuesta ? (
            <div className="respuesta-reclamos">
              <h3>Respuesta</h3>
              <p>{resultado.respuesta}</p>
            </div>
          ) : (
            <p>Todavía no hay respuesta. Te avisaremos por correo cuando la tengamos.</p>
          )}
        </section>
      )}
    </>
  )
}
