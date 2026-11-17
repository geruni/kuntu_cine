// Bloqueos de asientos de una función (E12 §3; E07 §12; RF-OPE-03; RN-09). Se bloquean asientos
// `libre` elegidos en el mapa, con un motivo; se desbloquean los `bloqueado` de la lista. Es todo o
// nada: si alguno cambió, el servidor responde `ASIENTO_NO_DISPONIBLE` o `ESTADO_INVALIDO` y no
// cambia ninguno. Bloquear se deshace desbloqueando: no pide confirmación.
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { api } from '../../../api/cliente'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { useMapaGestion } from '../comun/mapa'
import { MapaGestion } from '../comun/MapaGestion'
import { bloqueadosDe, motivoBloqueoValido } from './logica'

export default function Bloqueos() {
  const { id = '' } = useParams()
  const [vuelta, setVuelta] = useState(0)
  const m = useMapaGestion(id, vuelta)
  // El título es un adorno: si la función no está en la cartelera pública, basta el mapa.
  const detalle = useDatos(
    (senal) => api.get('/api/v1/funciones/{funcion_id}', { ruta: { funcion_id: id }, senal }).catch(() => null),
    [id],
  )
  const funcion = detalle.carga.estado === 'listo' ? detalle.carga.datos : null
  const [motivo, setMotivo] = useState('')
  const [errorMotivo, setErrorMotivo] = useState<string | null>(null)
  const [desbloquear, setDesbloquear] = useState<string[]>([])
  const [hecho, setHecho] = useState<string | null>(null)
  const [ultima, setUltima] = useState<'bloquear' | 'desbloquear'>('bloquear')
  const accion = useAccion()

  const seleccion = m.estado?.seleccion ?? []
  const bloqueados = m.mapa ? bloqueadosDe(m.mapa) : []
  const etiqueta = (aid: string) => m.estado?.porId.get(aid)?.etiqueta ?? ''

  async function bloquear() {
    if (!motivoBloqueoValido(motivo)) {
      setErrorMotivo('Escribe el motivo (de 3 a 200 caracteres), como «Butaca rota».')
      return
    }
    setErrorMotivo(null)
    setUltima('bloquear')
    setHecho(null)
    const ids = [...seleccion]
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/funciones/{funcion_id}/bloqueos', {
        ruta: { funcion_id: id },
        cuerpo: { asiento_ids: ids, motivo: motivo.trim() },
      }),
    )
    if (r.ok) {
      setHecho(`Bloqueamos ${ids.map(etiqueta).join(', ')}. Ya no se pueden vender.`)
      setMotivo('')
    }
    // Con éxito o con error, el mapa se vuelve a pedir: así se ve lo que cambió.
    m.limpiar()
    setVuelta((v) => v + 1)
  }

  async function liberar() {
    setUltima('desbloquear')
    setHecho(null)
    const ids = [...desbloquear]
    const r = await accion.ejecutar(() =>
      api.delete('/api/v1/admin/funciones/{funcion_id}/bloqueos', { ruta: { funcion_id: id }, cuerpo: { asiento_ids: ids } }),
    )
    if (r.ok) setHecho(`Desbloqueamos ${ids.map(etiqueta).join(', ')}. Vuelven a estar a la venta.`)
    setDesbloquear([])
    setVuelta((v) => v + 1)
  }

  const titulo = funcion ? `Bloqueos: ${funcion.pelicula.titulo}` : 'Bloqueos de asientos'
  return (
    <>
      <p className="no-imprimir">
        <Link to="/gestion/funciones">Volver a las funciones</Link>
      </p>
      <Titulo texto={titulo}>{titulo}</Titulo>
      {funcion && (
        <p className="meta">
          {funcion.sede.nombre} · Sala {funcion.sala.numero} · {diaYHora(funcion.inicia_en)}
        </p>
      )}
      <div role="status" aria-live="polite">
        {accion.ocupado && <p className="alerta info">Enviando…</p>}
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: ultima })}
        </p>
      )}
      <div className="dos-columnas-gestion">
        <section className="bloque-gestion" aria-labelledby="titulo-mapa-bloqueos">
          <h2 id="titulo-mapa-bloqueos">Mapa</h2>
          <MapaGestion carga={m.carga} reintentar={m.reintentar} estado={m.estado} alAlternar={m.alternar} />
        </section>
        <div className="seccion">
          <section className="bloque-gestion" aria-labelledby="titulo-bloquear">
            <h2 id="titulo-bloquear">Bloquear</h2>
            <Campo
              id="motivo-bloqueo"
              etiqueta="Motivo"
              valor={motivo}
              maximo={200}
              error={errorMotivo ?? undefined}
              ayuda="Queda en la auditoría."
              alCambiar={setMotivo}
            />
            <button type="button" className="boton" onClick={() => void bloquear()} disabled={accion.ocupado || seleccion.length === 0}>
              {seleccion.length === 0
                ? 'Elige asientos en el mapa'
                : `Bloquear ${seleccion.length} ${seleccion.length === 1 ? 'asiento' : 'asientos'}`}
            </button>
          </section>
          <section className="bloque-gestion" aria-labelledby="titulo-desbloquear">
            <h2 id="titulo-desbloquear">Bloqueados</h2>
            {bloqueados.length === 0 ? (
              <p className="vacio">Esta función no tiene asientos bloqueados.</p>
            ) : (
              <>
                <fieldset className="casillas-gestion">
                  <legend>Elige los que quieres desbloquear</legend>
                  <div className="opciones-gestion bloqueados-gestion">
                    {bloqueados.map((a) => (
                      <label key={a.id}>
                        <input
                          type="checkbox"
                          checked={desbloquear.includes(a.id)}
                          onChange={(e) =>
                            setDesbloquear((d) => (e.target.checked ? [...d, a.id] : d.filter((x) => x !== a.id)))
                          }
                        />
                        {a.etiqueta}
                      </label>
                    ))}
                  </div>
                </fieldset>
                <button
                  type="button"
                  className="boton secundario"
                  onClick={() => void liberar()}
                  disabled={accion.ocupado || desbloquear.length === 0}
                >
                  {desbloquear.length === 0 ? 'Desbloquear' : `Desbloquear ${desbloquear.length}`}
                </button>
              </>
            )}
          </section>
        </div>
      </div>
    </>
  )
}
