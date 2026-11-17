// Elegir las funciones de esta puerta (E12 §3, E07 §8 `GET /ingreso/funciones`). "Empezar" descarga
// el manifiesto (con las llaves) y lo guarda en IndexedDB antes de abrir el lector: desde ahí,
// valida también sin red.
import { useState, type FormEvent } from 'react'

import { api } from '../../api/cliente'
import type { Dispositivo } from '../../api/tipos'
import { useDatos } from '../../componentes/datos'
import { mensajeDeError } from '../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../componentes/Estados'
import { hora } from '../../componentes/formatos'
import { Titulo } from '../../componentes/Titulo'
import { guardarManifiesto } from './almacen'
import { desdeManifiesto } from './decision'
import { prepararSonido } from './sonido'
import { nombreFuncion } from './textos'

/** E07 §8: el manifiesto admite hasta 10 funciones. */
const MAX_FUNCIONES = 10

export function Funciones({ dispositivo, alEmpezar }: { dispositivo: Dispositivo; alEmpezar: () => void }) {
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/ingreso/funciones', { consulta: { sede_id: dispositivo.sede_id }, senal }),
    [dispositivo.sede_id],
  )
  const [elegidas, setElegidas] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function empezar(e: FormEvent) {
    e.preventDefault()
    if (ocupado) return
    if (elegidas.length === 0) {
      setError('Elige al menos una función para esta puerta.')
      return
    }
    if (elegidas.length > MAX_FUNCIONES) {
      setError(`Elige hasta ${MAX_FUNCIONES} funciones.`)
      return
    }
    // El toque de "Empezar" deja sonar el aviso del resultado más adelante.
    prepararSonido()
    setOcupado(true)
    setError(null)
    try {
      const m = await api.get('/api/v1/ingreso/manifiesto', { consulta: { funcion_id: elegidas } })
      const { funciones, sesion } = desdeManifiesto(m, elegidas)
      await guardarManifiesto(sesion, funciones, m.llaves)
      alEmpezar()
    } catch (err) {
      setError(mensajeDeError(err))
      setOcupado(false)
    }
  }

  return (
    <div className="seccion">
      <Titulo texto="Puerta: funciones">Funciones de esta puerta</Titulo>
      <p className="meta">Lector «{dispositivo.nombre}».</p>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las funciones" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && carga.datos.items.length === 0 && (
        <Vacio titulo="No hay funciones con ingreso abierto en las próximas 6 h">
          <p>Cuando se acerque la hora de una función, aparecerá aquí.</p>
          <p>
            <button type="button" className="boton" onClick={reintentar}>
              Volver a buscar
            </button>
          </p>
        </Vacio>
      )}
      {carga.estado === 'listo' && carga.datos.items.length > 0 && (
        <form className="formulario" onSubmit={empezar} noValidate>
          {error && (
            <p className="alerta error" role="alert" id="error-funciones">
              {error}
            </p>
          )}
          {/* El fieldset va dentro de un div y no como hijo directo del formulario (flex): WebKit
              contaba la leyenda dos veces en el alto del formulario hasta el siguiente cambio de
              estilo, que llegaba al presionar "Empezar"; la página se acortaba bajo el dedo y el
              toque caía en otra fila (duda 90 de la verificadora; duda 314). */}
          <div>
            <fieldset className="lista-funciones-puerta" aria-describedby={error ? 'error-funciones' : undefined}>
              <legend>Elige qué funciones controla esta puerta</legend>
              {carga.datos.items.map((f) => (
                <label key={f.id} className="casilla funcion-puerta">
                  <input
                    type="checkbox"
                    checked={elegidas.includes(f.id)}
                    onChange={(e) =>
                      setElegidas((antes) => (e.target.checked ? [...antes, f.id] : antes.filter((x) => x !== f.id)))
                    }
                  />
                  <span>
                    <strong>{nombreFuncion(f)}</strong>
                    <span className="meta">
                      {' '}
                      Ingreso de {hora(f.ingreso_abre_en)} a {hora(f.ingreso_cierra_en)}
                      {f.clasificacion === 'M18' ? ' · Solo mayores de 18' : ''}
                    </span>
                  </span>
                </label>
              ))}
            </fieldset>
          </div>
          <button type="submit" className="boton ancho" disabled={ocupado}>
            {ocupado ? 'Descargando las entradas…' : 'Empezar'}
          </button>
        </form>
      )}
    </div>
  )
}
