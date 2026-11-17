// Precios: versiones (E12 §3; E07 §13; RF-GER-06). La lista de versiones con la vigente marcada y
// "Nueva versión": un borrador copiado de la que se elija (por omisión, la vigente). Volver a una
// versión anterior es crear una nueva basada en ella y publicarla (E07 §13).
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { api } from '../../../api/cliente'
import type { VersionResumen } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { ESTADO_VERSION, textoEstado } from '../comun/logica'

export default function Versiones() {
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/admin/versiones-precios', { senal }), [])
  return (
    <>
      <Titulo texto="Precios">Precios</Titulo>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las versiones de precios" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && <Contenido versiones={carga.datos.items} vigenteId={carga.datos.vigente_id} />}
    </>
  )
}

function Contenido({ versiones, vigenteId }: { versiones: VersionResumen[]; vigenteId: string | null }) {
  const navegar = useNavigate()
  const accion = useAccion()
  const [base, setBase] = useState(vigenteId ?? '')
  const [nota, setNota] = useState('')
  const ordenadas = [...versiones].sort((a, b) => b.numero - a.numero)

  async function crear() {
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/versiones-precios', { cuerpo: { basada_en_id: base || null, nota: nota.trim() } }),
    )
    if (r.ok) void navegar(`/gestion/precios/${r.valor.id}`)
  }

  return (
    <>
      <section className="bloque-gestion" aria-labelledby="titulo-nueva-version">
        <h2 id="titulo-nueva-version">Crear un borrador</h2>
        <p className="meta">
          Un borrador copia los precios base y las reglas de la versión que elijas. Para volver a una versión anterior,
          crea uno basado en ella y publícalo.
        </p>
        <div className="rejilla-gestion">
          <div className="campo">
            <label htmlFor="base-version">Copiar de</label>
            <select id="base-version" value={base} onChange={(e) => setBase(e.target.value)}>
              {vigenteId === null && <option value="">Sin versión vigente</option>}
              {ordenadas.map((v) => (
                <option key={v.id} value={v.id}>
                  Versión {v.numero}
                  {v.id === vigenteId ? ' (la vigente)' : ` (${textoEstado(ESTADO_VERSION, v.estado).toLowerCase()})`}
                </option>
              ))}
            </select>
          </div>
          <div className="campo">
            <label htmlFor="nota-version">Nota (opcional)</label>
            <input id="nota-version" value={nota} maxLength={500} onChange={(e) => setNota(e.target.value)} />
          </div>
        </div>
        {accion.error !== null && (
          <p className="alerta error" role="alert">
            {mensajeDeError(accion.error, { accion: 'gestion' })}
          </p>
        )}
        <div className="acciones-gestion">
          <button type="button" className="boton" onClick={() => void crear()} disabled={accion.ocupado}>
            {accion.ocupado ? 'Creando…' : 'Nueva versión'}
          </button>
        </div>
      </section>

      <section className="bloque-gestion" aria-labelledby="titulo-versiones">
        <h2 id="titulo-versiones">Versiones</h2>
        {ordenadas.length === 0 ? (
          <Vacio titulo="Todavía no hay versiones de precios">
            <p>Crea la primera con "Nueva versión": sin una versión publicada no se vende ninguna función.</p>
          </Vacio>
        ) : (
          <div className="desplazable-gestion" tabIndex={0} role="region" aria-labelledby="titulo-versiones">
            <table className="tabla-gestion">
              <thead>
                <tr>
                  <th scope="col">Versión</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Rige</th>
                  <th scope="col">Nota</th>
                  <th scope="col">Creada</th>
                </tr>
              </thead>
              <tbody>
                {ordenadas.map((v) => (
                  <tr key={v.id}>
                    <th scope="row">
                      <Link to={`/gestion/precios/${v.id}`}>Versión {v.numero}</Link>
                    </th>
                    <td>
                      <span className={v.id === vigenteId ? 'estado-gestion vigente-gestion' : 'estado-gestion'}>
                        {v.id === vigenteId ? 'Vigente' : textoEstado(ESTADO_VERSION, v.estado)}
                      </span>
                    </td>
                    <td className="cifra-gestion">
                      {v.vigente_desde ? `desde ${diaYHora(v.vigente_desde)}` : '—'}
                      {v.vigente_hasta ? ` hasta ${diaYHora(v.vigente_hasta)}` : ''}
                    </td>
                    <td>{v.nota || <span className="meta">Sin nota</span>}</td>
                    <td className="cifra-gestion">{diaYHora(v.creado_en)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}
