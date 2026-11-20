// Reportes (E12 §3; RF-FIN-03; E07 §14; duda 307). Exporta los CSV de T-046 (UTF-8 con BOM,
// separador `;`): ventas, reembolsos y cortesías, por rango de días de Lima y, si se quiere, por sede.
import { useState, type FormEvent } from 'react'

import { api, pedirArchivo } from '../../../api/cliente'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { guardarArchivo } from '../../../componentes/descarga'
import { mensajeDeError } from '../../../componentes/errores'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { errorDeRango, semanaActual } from '../panel/logica'
import { nombreReporte, TIPOS_REPORTE, type TipoReporte } from './logica'

export default function Reportes() {
  const [tipo, setTipo] = useState<TipoReporte>('ventas')
  const [rango, setRango] = useState(() => semanaActual(new Date()))
  const [sedeId, setSedeId] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const accion = useAccion()

  async function descargar(e: FormEvent) {
    e.preventDefault()
    setHecho(null)
    // Mismo control que el panel, sin tope de días: el CSV es para periodos largos.
    const problema = errorDeRango(rango.desde, rango.hasta)
    if (problema && !problema.startsWith('Elige como máximo')) return setError(problema)
    setError(null)
    const r = await accion.ejecutar(() =>
      pedirArchivo('/api/v1/admin/reportes/{tipo}.csv', {
        ruta: { tipo },
        consulta: { desde: rango.desde, hasta: rango.hasta, sede_id: sedeId || undefined },
      }),
    )
    if (r.ok) {
      const nombre = r.valor.nombre ?? nombreReporte(tipo, rango.desde, rango.hasta)
      guardarArchivo(r.valor.contenido, nombre)
      setHecho(`Listo: se descargó ${nombre}. Ábrelo con una hoja de cálculo (separador punto y coma).`)
    }
  }

  return (
    <>
      <Titulo texto="Reportes">Reportes</Titulo>
      <p className="meta">
        Archivos CSV para la contabilidad y las auditorías. Las fechas son días de Lima, los dos incluidos.
      </p>
      <form className="bloque-gestion" noValidate onSubmit={(e) => void descargar(e)} aria-labelledby="titulo-reporte">
        <h2 id="titulo-reporte">Exportar</h2>
        <fieldset className="casillas-gestion">
          <legend>Reporte</legend>
          <div className="opciones-gestion opciones-columna-gestion">
            {TIPOS_REPORTE.map((t) => (
              <label key={t.valor}>
                <input type="radio" name="tipo-reporte" value={t.valor} checked={tipo === t.valor} onChange={() => setTipo(t.valor)} />
                {t.texto}
                <span className="meta"> · {t.ayuda}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="rejilla-gestion">
          <Campo id="reporte-desde" etiqueta="Desde" tipo="date" valor={rango.desde} alCambiar={(v) => setRango({ ...rango, desde: v })} />
          <Campo id="reporte-hasta" etiqueta="Hasta" tipo="date" valor={rango.hasta} alCambiar={(v) => setRango({ ...rango, hasta: v })} />
          <div className="campo">
            <label htmlFor="reporte-sede">Sede</label>
            <select id="reporte-sede" value={sedeId} onChange={(e) => setSedeId(e.target.value)}>
              <option value="">Todas las sedes</option>
              {sedes.carga.estado === 'listo' &&
                sedes.carga.datos.items.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.nombre}
                  </option>
                ))}
            </select>
          </div>
        </div>
        {error && (
          <p className="alerta error" role="alert">
            {error}
          </p>
        )}
        {accion.error !== null && (
          <p className="alerta error" role="alert">
            {mensajeDeError(accion.error, { accion: 'gestion' })}
          </p>
        )}
        <div className="acciones-gestion">
          <button type="submit" className="boton" disabled={accion.ocupado}>
            {accion.ocupado ? 'Preparando el archivo…' : 'Descargar CSV'}
          </button>
        </div>
        <div role="status" aria-live="polite">
          {hecho && <p className="alerta info">{hecho}</p>}
        </div>
      </form>
    </>
  )
}
