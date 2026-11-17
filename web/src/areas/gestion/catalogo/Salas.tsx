// Catálogo: salas de la sede (E12 §3; E07 §12; RF-OPE-01). Lista, alta y cambio de número, tipo y
// estado. La sede es la de la sesión, nunca un campo libre. Una sala nace con la distribución
// estándar de su tipo (duda 51); cambiar la distribución butaca por butaca (`PUT …/asientos`) no
// tiene pantalla todavía (duda 302).
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { SalaAdmin } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { normalizarEntero } from '../comun/logica'
import { TIPOS_SALA } from './logica'

type Edicion = { tipo: 'nueva' } | { tipo: 'cambio'; actual: SalaAdmin } | null

export default function Salas() {
  const { cuenta } = useSesion()
  const sedeId = cuenta?.sede_id ?? null
  return (
    <>
      <Titulo texto="Salas">Salas</Titulo>
      {sedeId ? (
        <DeLaSede sedeId={sedeId} />
      ) : (
        <p className="alerta info">
          Las salas se administran desde la cuenta de operaciones de cada sede. Tu cuenta no tiene una sede asignada.
        </p>
      )}
    </>
  )
}

function DeLaSede({ sedeId }: { sedeId: string }) {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/admin/salas', { consulta: { sede_id: sedeId }, senal }),
    [sedeId, vuelta],
  )
  const [edicion, setEdicion] = useState<Edicion>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  return (
    <>
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las salas" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && (
        <section className="bloque-gestion" aria-labelledby="titulo-salas">
          <h2 id="titulo-salas">Salas de tu sede</h2>
          {carga.datos.items.length === 0 ? (
            <Vacio titulo="Tu sede no tiene salas">
              <p>Agrega la primera con "Nueva sala".</p>
            </Vacio>
          ) : (
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de salas">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Sala</th>
                    <th scope="col">Tipo</th>
                    <th scope="col">Capacidad</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Cambiar</th>
                  </tr>
                </thead>
                <tbody>
                  {[...carga.datos.items]
                    .sort((a, b) => a.numero - b.numero)
                    .map((s) => (
                      <tr key={s.id}>
                        <th scope="row">Sala {s.numero}</th>
                        <td>{TIPOS_SALA[s.tipo] ?? s.tipo}</td>
                        <td className="cifra-gestion">{s.capacidad} asientos</td>
                        <td>
                          <span className="estado-gestion">{s.activa ? 'Activa' : 'Inactiva'}</span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="boton secundario"
                            aria-label={`Editar, sala ${s.numero}`}
                            onClick={() => {
                              setHecho(null)
                              setEdicion({ tipo: 'cambio', actual: s })
                            }}
                          >
                            Editar
                          </button>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="acciones-gestion">
            <button
              type="button"
              className="boton secundario"
              onClick={() => {
                setHecho(null)
                setEdicion({ tipo: 'nueva' })
              }}
            >
              Nueva sala
            </button>
          </div>
        </section>
      )}
      {edicion && (
        <FormularioSala
          key={edicion.tipo === 'nueva' ? 'nueva' : edicion.actual.id}
          sedeId={sedeId}
          actual={edicion.tipo === 'cambio' ? edicion.actual : null}
          alTerminar={(t) => {
            setEdicion(null)
            setHecho(t)
            setVuelta((v) => v + 1)
          }}
          alCancelar={() => setEdicion(null)}
        />
      )}
    </>
  )
}

function FormularioSala({
  sedeId,
  actual,
  alTerminar,
  alCancelar,
}: {
  sedeId: string
  actual: SalaAdmin | null
  alTerminar: (texto: string) => void
  alCancelar: () => void
}) {
  const [numero, setNumero] = useState(actual ? String(actual.numero) : '')
  const [tipo, setTipo] = useState<SalaAdmin['tipo']>(actual?.tipo ?? 'regular')
  const [activa, setActiva] = useState(actual?.activa ?? true)
  const [errorNumero, setErrorNumero] = useState<string | null>(null)
  const accion = useAccion()
  const delServidor = erroresDeCampo(accion.error)

  async function guardar() {
    const n = normalizarEntero(numero, 1, 99)
    if (n === null) {
      setErrorNumero('Un número de 1 a 99.')
      return
    }
    setErrorNumero(null)
    const r = await accion.ejecutar(() =>
      actual
        ? api.patch('/api/v1/admin/salas/{sala_id}', { ruta: { sala_id: actual.id }, cuerpo: { numero: n, tipo, activa } })
        : api.post('/api/v1/admin/salas', { cuerpo: { sede_id: sedeId, numero: n, tipo } }),
    )
    if (r.ok) alTerminar(actual ? `Guardamos los cambios de la sala ${r.valor.numero}.` : `Creamos la sala ${r.valor.numero} con ${r.valor.capacidad} asientos.`)
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-form-sala">
      <h2 id="titulo-form-sala">{actual ? `Editar la sala ${actual.numero}` : 'Nueva sala'}</h2>
      <div className="rejilla-gestion">
        <Campo
          id="sala-numero"
          etiqueta="Número"
          modo="numeric"
          valor={numero}
          error={errorNumero ?? delServidor.numero}
          alCambiar={setNumero}
        />
        <div className="campo">
          <label htmlFor="sala-tipo">Tipo</label>
          <select id="sala-tipo" value={tipo} onChange={(e) => setTipo(e.target.value as SalaAdmin['tipo'])}>
            {Object.entries(TIPOS_SALA).map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </div>
      </div>
      {!actual && <p className="meta">La sala nace con la distribución estándar de su tipo.</p>}
      {actual && (
        <label className="casilla">
          <input type="checkbox" checked={activa} onChange={(e) => setActiva(e.target.checked)} />
          <span>Activa (se pueden programar funciones)</span>
        </label>
      )}
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      <div className="acciones-gestion">
        <button type="button" className="boton" onClick={() => void guardar()} disabled={accion.ocupado}>
          {accion.ocupado ? 'Guardando…' : actual ? 'Guardar la sala' : 'Crear la sala'}
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar}>
          Cancelar
        </button>
      </div>
    </section>
  )
}
