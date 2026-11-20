// Aforo en vivo y lectores del supervisor (E12 §3; E07 §8; E08 §3; RF-SUP-01, 02; RN-38).
// Carga inicial por GET y después el canal `aforo:<sede_id>`; ante `resincronizar` o una reconexión
// se vuelve a pedir el GET (E08 §3.3). Los lectores no tienen eventos: se piden cada 20 s mientras
// la pestaña se ve. La sede es la de la sesión: no hay selector.
import './aforo.css'

import { useEffect, useRef, useState } from 'react'

import { api } from '../../../api/cliente'
import { CanalesEnVivo } from '../../../api/sse'
import type { Lector } from '../../../api/tipos'
import { useSesion } from '../../../componentes/contextoSesion'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { hora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import {
  alertasNuevas,
  aplicarActualizado,
  aplicarAlerta,
  AVISO_CONTEO_INCOMPLETO,
  desdeRespuesta,
  horaConSegundos,
  ordenarLectores,
  porcentajeTexto,
  REFRESCO_LECTORES_MS,
  type Tablero,
} from './logica'

type Estado<T> = { tipo: 'cargando' } | { tipo: 'listo'; datos: T } | { tipo: 'error'; error: unknown }

export function Aforo() {
  const { cuenta } = useSesion()
  const sedeId = cuenta?.sede_id ?? null
  return (
    <div className="seccion tablero-aforo">
      <Titulo texto="Aforo en vivo">Aforo en vivo</Titulo>
      {sedeId ? (
        <TableroDeSede key={sedeId} sedeId={sedeId} />
      ) : (
        <p className="alerta info">
          Tu cuenta no tiene una sede asignada. El aforo en vivo se ve con la sede de tu sesión; pide a TI que te asigne
          una.
        </p>
      )}
    </div>
  )
}

function TableroDeSede({ sedeId }: { sedeId: string }) {
  const [aforo, setAforo] = useState<Estado<Tablero>>({ tipo: 'cargando' })
  const [lectores, setLectores] = useState<Estado<{ items: Lector[]; conteoCompleto: boolean }>>({ tipo: 'cargando' })
  const [anuncio, setAnuncio] = useState('')
  const [vuelta, setVuelta] = useState(0)
  const [actualizadoEn, setActualizadoEn] = useState<string | null>(null)
  const pedirAforo = useRef<() => Promise<void>>(async () => {})
  const pedirLectores = useRef<() => Promise<void>>(async () => {})

  useEffect(() => {
    let vigente = true
    const control = new AbortController()
    let ultimo: Tablero | null = null
    let vivo: CanalesEnVivo | null = null

    const instantanea = async () => {
      const r = await api.get('/api/v1/sedes/{sede_id}/aforo', { ruta: { sede_id: sedeId }, senal: control.signal })
      if (!vigente) return
      const t = desdeRespuesta(r)
      const nuevas = alertasNuevas(ultimo, t)
      if (nuevas) setAnuncio(nuevas)
      ultimo = t
      setAforo({ tipo: 'listo', datos: t })
    }
    pedirAforo.current = () =>
      instantanea().catch((e: unknown) => {
        // Si ya había datos se dejan (el canal o el próximo refresco los corrigen).
        if (vigente && !ultimo) setAforo({ tipo: 'error', error: e })
      })

    const leerLectores = async () => {
      try {
        const r = await api.get('/api/v1/sedes/{sede_id}/lectores', { ruta: { sede_id: sedeId }, senal: control.signal })
        if (!vigente) return
        setLectores({ tipo: 'listo', datos: { items: ordenarLectores(r.items), conteoCompleto: r.conteo_completo } })
        setActualizadoEn(new Date().toISOString())
      } catch (e) {
        if (vigente) setLectores((previo) => (previo.tipo === 'listo' ? previo : { tipo: 'error', error: e }))
      }
    }
    pedirLectores.current = leerLectores

    instantanea().then(
      () => {
        if (!vigente) return
        vivo = new CanalesEnVivo({
          canales: [`aforo:${sedeId}`],
          // `resincronizar` (al conectar, al reconectar o por mensajes perdidos): de nuevo el GET.
          instantanea,
          alMensaje: (m) => {
            if (!ultimo) return
            if (m.tipo === 'aforo.actualizado') {
              const r = aplicarActualizado(ultimo, m.datos)
              if (r.desconocida) void pedirAforo.current()
              else {
                ultimo = r.tablero
                setAforo({ tipo: 'listo', datos: r.tablero })
              }
            } else if (m.tipo === 'aforo.alerta') {
              const r = aplicarAlerta(ultimo, m.datos)
              setAnuncio(r.anuncio)
              if (r.desconocida) void pedirAforo.current()
              else {
                ultimo = r.tablero
                setAforo({ tipo: 'listo', datos: r.tablero })
              }
            }
          },
        })
        vivo.abrir()
      },
      (e: unknown) => {
        if (vigente) setAforo({ tipo: 'error', error: e })
      },
    )
    void leerLectores()

    // Los lectores (y `conteo_completo`, que depende de sus latidos) no llegan por el canal.
    // Solo mientras la pestaña se ve; al volver a ella se piden de inmediato.
    const refrescar = () => {
      if (document.visibilityState !== 'visible') return
      void leerLectores()
      void pedirAforo.current()
    }
    const reloj = setInterval(refrescar, REFRESCO_LECTORES_MS)
    document.addEventListener('visibilitychange', refrescar)
    return () => {
      vigente = false
      control.abort()
      vivo?.cerrar()
      clearInterval(reloj)
      document.removeEventListener('visibilitychange', refrescar)
    }
  }, [sedeId, vuelta])

  const incompleto =
    (aforo.tipo === 'listo' && !aforo.datos.conteoCompleto) || (lectores.tipo === 'listo' && !lectores.datos.conteoCompleto)

  return (
    <>
      {/* E12 §5 (4.1.3): la alerta se anuncia, además de verse en la fila con texto y no solo color. */}
      <div className="solo-lectores" role="status" aria-live="polite">
        {anuncio}
      </div>
      {incompleto && (
        <p className="alerta aviso-conteo" role="status">
          <strong>Atención:</strong> {AVISO_CONTEO_INCOMPLETO.charAt(0).toLowerCase() + AVISO_CONTEO_INCOMPLETO.slice(1)}
        </p>
      )}
      {aforo.tipo === 'listo' && aforo.datos.items.length > 0 && <CifrasAforo items={aforo.datos.items} />}
      <div className="bloque-aforo" aria-labelledby="titulo-funciones-aforo">
        <h2 id="titulo-funciones-aforo">Funciones con ingreso abierto</h2>
        {aforo.tipo === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando el aforo" />}
        {aforo.tipo === 'error' && <ErrorConReintento error={aforo.error} reintentar={() => setVuelta((v) => v + 1)} />}
        {aforo.tipo === 'listo' && aforo.datos.items.length === 0 && (
          <Vacio titulo="No hay funciones con ingreso abierto">
            <p>Cuando abra el ingreso de una función de tu sede, su aforo aparecerá aquí y se actualizará solo.</p>
            <button type="button" className="boton secundario" onClick={() => void pedirAforo.current()}>
              Actualizar
            </button>
          </Vacio>
        )}
        {aforo.tipo === 'listo' && aforo.datos.items.length > 0 && (
          <div className="tabla-desplazable" role="region" aria-labelledby="titulo-funciones-aforo" tabIndex={0}>
            <table className="tabla tabla-gestion">
              <caption className="solo-lectores">Aforo por función; se actualiza solo</caption>
              <thead>
                <tr>
                  <th scope="col">Sala</th>
                  <th scope="col">Película</th>
                  <th scope="col">Inicio</th>
                  <th scope="col">Dentro / capacidad</th>
                  <th scope="col">Ocupación</th>
                  <th scope="col">Estado</th>
                </tr>
              </thead>
              <tbody>
                {aforo.datos.items.map((f) => (
                  <tr key={f.funcion_id} className={f.en_alerta ? 'en-alerta' : undefined}>
                    <th scope="row">Sala {f.sala_numero}</th>
                    <td>{f.pelicula_titulo}</td>
                    <td>{hora(f.inicia_en)}</td>
                    <td className="cifra">
                      {f.dentro} / {f.capacidad}
                    </td>
                    <td className="cifra">
                      <span className="barra-aforo" aria-hidden="true">
                        <span style={{ width: `${Math.min(100, Math.max(0, f.porcentaje))}%` }} />
                      </span>
                      {porcentajeTexto(f.porcentaje)}
                    </td>
                    <td>
                      {f.en_alerta ? (
                        <span className="marca-alerta">
                          <span aria-hidden="true">▲ </span>Alerta de aforo
                        </span>
                      ) : (
                        'Normal'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="bloque-aforo" aria-labelledby="titulo-lectores">
        <h2 id="titulo-lectores">Lectores</h2>
        <p className="meta">
          Se actualiza cada {REFRESCO_LECTORES_MS / 1000} s mientras esta pestaña está abierta
          {actualizadoEn ? ` (última vez a las ${horaConSegundos(actualizadoEn)})` : ''}.{' '}
          <button type="button" className="boton-enlace" onClick={() => void pedirLectores.current()}>
            Actualizar ahora
          </button>
        </p>
        {lectores.tipo === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando los lectores" />}
        {lectores.tipo === 'error' && <ErrorConReintento error={lectores.error} reintentar={() => void pedirLectores.current()} />}
        {lectores.tipo === 'listo' && lectores.datos.items.length === 0 && (
          <Vacio titulo="No hay lectores registrados en esta sede">
            <p>Un lector aparece aquí cuando el personal de ingreso lo registra en la puerta.</p>
          </Vacio>
        )}
        {lectores.tipo === 'listo' && lectores.datos.items.length > 0 && (
          <div className="tabla-desplazable" role="region" aria-labelledby="titulo-lectores" tabIndex={0}>
            <table className="tabla tabla-gestion">
              <caption className="solo-lectores">Estado de los lectores de la sede</caption>
              <thead>
                <tr>
                  <th scope="col">Lector</th>
                  <th scope="col">Conexión</th>
                  <th scope="col">Último latido</th>
                  <th scope="col">Última sincronización</th>
                  <th scope="col">Pendientes</th>
                </tr>
              </thead>
              <tbody>
                {lectores.datos.items.map((l) => (
                  <tr key={l.dispositivo_id}>
                    <th scope="row">{l.nombre}</th>
                    <td>
                      <span className={l.en_linea ? 'en-linea' : 'fuera-linea'}>
                        <span aria-hidden="true">{l.en_linea ? '● ' : '○ '}</span>
                        {l.en_linea ? 'En línea' : 'Sin conexión'}
                      </span>
                    </td>
                    <td>{horaConSegundos(l.ultimo_latido_en)}</td>
                    <td>{horaConSegundos(l.ultima_sincronizacion_en)}</td>
                    <td className="cifra">{l.pendientes_reportados}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}

/** Lo que el supervisor mira primero: cuánta gente hay dentro y si alguna sala está en alerta. */
function CifrasAforo({ items }: { items: { dentro: number; capacidad: number; en_alerta: boolean }[] }) {
  const dentro = items.reduce((s, f) => s + f.dentro, 0)
  const capacidad = items.reduce((s, f) => s + f.capacidad, 0)
  const alertas = items.filter((f) => f.en_alerta).length
  return (
    <dl className="resumen-gestion">
      <div>
        <dt>Personas dentro</dt>
        <dd>
          {dentro.toLocaleString('es-PE')} <span className="meta">de {capacidad.toLocaleString('es-PE')}</span>
        </dd>
      </div>
      <div>
        <dt>Funciones con ingreso abierto</dt>
        <dd>{items.length}</dd>
      </div>
      <div className={alertas > 0 ? 'cifra-alerta-aforo' : undefined}>
        <dt>Salas en alerta</dt>
        <dd>{alertas === 0 ? 'Ninguna' : alertas}</dd>
      </div>
    </dl>
  )
}
