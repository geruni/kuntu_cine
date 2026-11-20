// Alertas antifraude (E12 §3; RF-ADM-04; E07 §14; E09 §13). Las que marcaron las reglas, de la más
// nueva a la más antigua, paginadas con `cursor`; "Marcar como revisada" (idempotente).
import { useEffect, useState } from 'react'

import { api } from '../../../api/cliente'
import type { AlertaAntifraude } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { detalleEnPalabras, NOMBRE_REGLA } from './logica'

type Filtro = 'abierta' | 'revisada' | 'todas'
type Estado =
  | { clave: string; estado: 'listo'; items: AlertaAntifraude[]; cursor: string | null }
  | { clave: string; estado: 'error'; error: unknown }

export default function Alertas() {
  const [filtro, setFiltro] = useState<Filtro>('abierta')
  const [vuelta, setVuelta] = useState(0)
  const clave = `${filtro}-${vuelta}`
  const [resultado, setResultado] = useState<Estado | null>(null)
  const [mas, setMas] = useState<{ ocupado: boolean; error: unknown }>({ ocupado: false, error: null })
  const [hecho, setHecho] = useState<string | null>(null)
  const accion = useAccion()

  useEffect(() => {
    const control = new AbortController()
    api
      .get('/api/v1/admin/alertas-antifraude', {
        consulta: { estado: filtro === 'todas' ? undefined : filtro, limite: 50 },
        senal: control.signal,
      })
      .then(
        (r) => setResultado({ clave, estado: 'listo', items: r.items, cursor: r.cursor_siguiente }),
        (error: unknown) => {
          if (!control.signal.aborted) setResultado({ clave, estado: 'error', error })
        },
      )
    return () => control.abort()
  }, [clave, filtro])

  const actual = resultado?.clave === clave ? resultado : null

  async function cargarMas() {
    if (actual?.estado !== 'listo' || !actual.cursor) return
    setMas({ ocupado: true, error: null })
    try {
      const r = await api.get('/api/v1/admin/alertas-antifraude', {
        consulta: { estado: filtro === 'todas' ? undefined : filtro, limite: 50, cursor: actual.cursor },
      })
      setResultado({ ...actual, items: [...actual.items, ...r.items], cursor: r.cursor_siguiente })
      setMas({ ocupado: false, error: null })
    } catch (error) {
      setMas({ ocupado: false, error })
    }
  }

  async function revisar(a: AlertaAntifraude) {
    setHecho(null)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/alertas-antifraude/{alerta_id}/revision', { ruta: { alerta_id: a.id } }),
    )
    if (r.ok) {
      setHecho(`Marcaste como revisada la alerta de ${NOMBRE_REGLA[a.regla] ?? a.regla}.`)
      setVuelta((v) => v + 1)
    }
  }

  return (
    <>
      <Titulo texto="Alertas antifraude">Alertas antifraude</Titulo>
      <p className="meta">
        Las reglas de E09 marcan compras y cuentas con un comportamiento raro. Una alerta no bloquea nada por sí sola:
        revísala y márcala como revisada.
      </p>
      <div className="chips envuelve" role="group" aria-label="Qué alertas ver">
        {(
          [
            ['abierta', 'Abiertas'],
            ['revisada', 'Revisadas'],
            ['todas', 'Todas'],
          ] as const
        ).map(([valor, texto]) => (
          <button key={valor} type="button" className="chip" aria-pressed={filtro === valor} onClick={() => setFiltro(valor)}>
            {texto}
          </button>
        ))}
      </div>
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      {!actual && <Esqueleto filas={2} etiqueta="Cargando las alertas" />}
      {actual?.estado === 'error' && <ErrorConReintento error={actual.error} reintentar={() => setVuelta((v) => v + 1)} />}
      {actual?.estado === 'listo' &&
        (actual.items.length === 0 ? (
          <Vacio titulo={filtro === 'abierta' ? 'No hay alertas abiertas' : 'No hay alertas'}>
            <p>Cuando una regla detecte algo raro, aparecerá aquí.</p>
          </Vacio>
        ) : (
          <section className="bloque-gestion" aria-labelledby="titulo-alertas">
            <h2 id="titulo-alertas">Alertas</h2>
            <ul className="tarjetas-gestion">
              {actual.items.map((a) => (
                <li key={a.id} className="tarjeta-gestion">
                  <div className="cabeza-tarjeta-gestion">
                    <strong>{NOMBRE_REGLA[a.regla] ?? a.regla}</strong>
                    <span className={a.estado === 'abierta' ? 'estado-gestion atencion-gestion' : 'estado-gestion'}>
                      {a.estado === 'abierta' ? 'Abierta' : 'Revisada'}
                    </span>
                  </div>
                  <p>{detalleEnPalabras(a)}</p>
                  <p className="meta texto-largo-gestion">
                    {diaYHora(a.creado_en)}
                    {a.cuenta_id && ` · cuenta ${a.cuenta_id.slice(0, 8)}`}
                    {a.compra_id && ` · compra ${a.compra_id.slice(0, 8)}`}
                  </p>
                  {a.estado === 'abierta' && (
                    <div className="acciones-gestion">
                      <button type="button" className="boton secundario" disabled={accion.ocupado} onClick={() => void revisar(a)}>
                        Marcar como revisada
                      </button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {mas.error !== null && (
              <p className="alerta error" role="alert">
                {mensajeDeError(mas.error)}
              </p>
            )}
            {actual.cursor && (
              <div>
                <button type="button" className="boton secundario" disabled={mas.ocupado} onClick={() => void cargarMas()}>
                  {mas.ocupado ? 'Cargando…' : 'Ver alertas anteriores'}
                </button>
              </div>
            )}
          </section>
        ))}
    </>
  )
}
