// Sala de espera (E12 §2, entre los pasos 1 y 2; RF-CLI-06). Solo se ve si hay espera: muestra la
// posición y la espera estimada y pasa sola al mapa al ser admitida. Sigue las reglas del cliente de
// E07 §5 (ver logica.ts). La función a la que se vuelve viaja en `?funcion=` (sobrevive a una
// recarga); la ficha o el mapa pueden pasar además `FuncionElegida` en el estado de navegación.
import './fila.css'

import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'

import { api, ErrorApi } from '../../../api/cliente'
import type { EstadoFila, TurnoFila } from '../../../api/tipos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import type { FuncionElegida } from '../asientos/Asientos'
import {
  debeAnunciar,
  desfaseServidor,
  objetivoApertura,
  REINTENTO_APERTURA_MS,
  reintentoMs,
  siguientePaso,
  textoAnuncio,
  vistaDe,
  type Vista,
} from './logica'

const OPERACIONES = [
  'POST /api/v1/filas/{ambito}/turnos',
  'GET /api/v1/filas/{ambito}/turnos/mio',
  'DELETE /api/v1/filas/{ambito}/turnos/mio',
] as const

export function Fila() {
  const { ambito = '' } = useParams()
  const [params] = useSearchParams()
  const funcionId = params.get('funcion') ?? ''
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <SalaDeEspera key={`${ambito}|${funcionId}`} ambito={ambito} funcionId={funcionId} />
    </ExigeSesion>
  )
}

interface Mostrado {
  estadoTurno: TurnoFila['estado_turno']
  ordinal: number | null
  fila: EstadoFila
}

/** Se cancela con la señal (al salir de la pantalla). */
function dormir(ms: number, senal: AbortSignal): Promise<void> {
  return new Promise((resolver, rechazar) => {
    if (senal.aborted) return rechazar(senal.reason)
    const t = setTimeout(resolver, ms)
    senal.addEventListener('abort', () => {
      clearTimeout(t)
      rechazar(senal.reason)
    }, { once: true })
  })
}

const esCodigo = (e: unknown, codigo: string) => e instanceof ErrorApi && e.codigo === codigo

function SalaDeEspera({ ambito, funcionId }: { ambito: string; funcionId: string }) {
  const funcion = (useLocation().state as FuncionElegida | null) ?? null
  const navegar = useNavigate()
  const [mostrado, setMostrado] = useState<Mostrado | null>(null)
  const [agotada, setAgotada] = useState(false)
  const [reconectando, setReconectando] = useState(false)
  const [falla, setFalla] = useState<unknown>(null)
  const [vuelta, setVuelta] = useState(0)
  const inicial = useRef<number | null>(null)

  useEffect(() => {
    const control = new AbortController()
    const senal = control.signal
    const azar = Math.random
    let desfase = 0
    const ahora = () => Date.now() + desfase
    const tomarHora = (fila: EstadoFila) => {
      desfase = desfaseServidor(fila.generado_en, Date.now())
    }
    const alMapa = () =>
      void navegar(`/funcion/${encodeURIComponent(funcionId)}/asientos`, { replace: true, state: funcion })

    /** Reintenta en silencio sin red, con `5xx` o `429` (tras `Retry-After`); otro error sube. */
    async function insistir<T>(pedir: () => Promise<T>): Promise<T> {
      for (;;) {
        try {
          const r = await pedir()
          setReconectando(false)
          return r
        } catch (e) {
          if (senal.aborted) throw e
          const ms = reintentoMs(e)
          if (ms === null) throw e
          setReconectando(true)
          await dormir(ms, senal)
        }
      }
    }

    const ruta = { ambito }
    const pedirTurno = () => insistir(() => api.post('/api/v1/filas/{ambito}/turnos', { ruta, senal }))

    async function esperar() {
      // Repetir el `POST` devuelve el mismo turno; con el pase vencido da uno nuevo al final (E09 §6.2).
      let turno = await pedirTurno()
      let estadoTurno = turno.estado_turno
      let ordinal = turno.ordinal
      let fila = turno.fila
      tomarHora(fila)
      let abreEnUsado = fila.abre_en
      let objetivo = estadoTurno === 'antes_de_apertura' ? objetivoApertura(fila.abre_en, ahora(), azar) : null
      let trasMio = false
      for (;;) {
        setMostrado({ estadoTurno, ordinal, fila })
        if (ordinal !== null && inicial.current === null) inicial.current = ordinal - fila.admitidos_hasta
        // Si la gerencia movió el inicio mientras tanto, se recalcula la espera de la regla 4.
        if (estadoTurno === 'antes_de_apertura' && fila.abre_en !== abreEnUsado) {
          abreEnUsado = fila.abre_en
          objetivo = objetivoApertura(fila.abre_en, ahora(), azar)
        }
        const paso = siguientePaso({ estadoTurno, ordinal, fila, ahoraMs: ahora(), objetivoAperturaMs: objetivo, trasMio }, azar)
        if (paso.tipo === 'mapa' || paso.tipo === 'cerrada') return alMapa()
        if (paso.tipo === 'agotada') return setAgotada(true)
        await dormir(paso.enMs, senal)
        if (paso.tipo === 'estado') {
          try {
            fila = await insistir(() => api.get('/api/v1/filas/{ambito}/estado', { ruta, senal }))
          } catch (e) {
            if (esCodigo(e, 'NO_ENCONTRADO')) return alMapa()
            throw e
          }
          tomarHora(fila)
          trasMio = false
          continue
        }
        try {
          turno = await insistir(() => api.get('/api/v1/filas/{ambito}/turnos/mio', { ruta, senal }))
        } catch (e) {
          // Sin turno (p. ej. el pase venció sin usarse): se pide otro, al final de la fila.
          if (!esCodigo(e, 'NO_ENCONTRADO')) throw e
          turno = await pedirTurno()
        }
        estadoTurno = turno.estado_turno
        ordinal = turno.ordinal ?? ordinal
        fila = turno.fila
        tomarHora(fila)
        objetivo = estadoTurno === 'antes_de_apertura' ? ahora() + REINTENTO_APERTURA_MS : null
        trasMio = true
      }
    }

    esperar().catch((e: unknown) => {
      if (senal.aborted) return
      if (esCodigo(e, 'FILA_AGOTADA')) setAgotada(true)
      // Preventa cerrada o ámbito que ya no existe: la función se vende en `general` (E09 §6.1).
      else if (esCodigo(e, 'NO_ENCONTRADO')) alMapa()
      else setFalla(e)
    })
    return () => control.abort()
  }, [ambito, funcionId, funcion, navegar, vuelta])

  async function salir() {
    try {
      await api.delete('/api/v1/filas/{ambito}/turnos/mio', { ruta: { ambito } })
    } catch {
      // Salir no puede fallar para la persona: el turno sin usar vence solo.
    }
    void navegar(funcion ? `/pelicula/${funcion.pelicula_id}` : '/')
  }

  const volver = funcion ? `/pelicula/${funcion.pelicula_id}` : '/'
  const cabecera = (
    <>
      <p className="meta">
        <Link to={volver}>‹ {funcion ? funcion.titulo : 'Cartelera'}</Link>
      </p>
      <Titulo texto="Sala de espera">Sala de espera</Titulo>
      {funcion && (
        <p className="meta">
          {diaYHora(funcion.inicia_en)} · {funcion.sede} · Sala {funcion.sala}
        </p>
      )}
    </>
  )

  if (agotada) {
    return (
      <>
        {cabecera}
        <div className="vacio" role="status">
          <h2>Preventa agotada</h2>
          <p>{mensajeDeError(new ErrorApi(409, 'FILA_AGOTADA', null, {}))}</p>
          <Link to="/" className="boton secundario">
            Ver la cartelera
          </Link>
        </div>
      </>
    )
  }
  if (falla) {
    return (
      <>
        {cabecera}
        <ErrorConReintento
          error={falla}
          reintentar={() => {
            setFalla(null)
            setVuelta((v) => v + 1)
          }}
        />
      </>
    )
  }
  if (!mostrado) {
    return (
      <>
        {cabecera}
        <Esqueleto filas={2} etiqueta="Buscando tu lugar en la fila" />
        {reconectando && <Reconectando />}
      </>
    )
  }

  const vista = vistaDe(mostrado.estadoTurno, mostrado.ordinal, mostrado.fila)
  return (
    <>
      {cabecera}
      <Anuncio vista={vista} />
      <section className="tarjeta-fila" aria-labelledby="titulo-lugar">
        <h2 id="titulo-lugar">{vista.tipo === 'previa' ? 'Ya estás en la sala previa' : 'Tu lugar en la fila'}</h2>
        {vista.tipo === 'previa' ? (
          <Previa abreEn={mostrado.fila.abre_en} />
        ) : vista.tipo === 'entrando' ? (
          <p className="entrando-fila">Es tu turno. Estamos abriendo el mapa de asientos…</p>
        ) : (
          <>
            <div className="cifras-fila">
              <p>
                <span>Posición</span> <strong>{vista.posicion}</strong>
              </p>
              <p>
                <span>Espera estimada</span> <strong>{vista.espera}</strong>
              </p>
            </div>
            <Avance inicial={inicial.current} actual={vista.posicion ?? 0} />
          </>
        )}
        {vista.tipo === 'pausa' && (
          <p className="alerta info">
            La fila está en pausa: ya no quedan asientos libres, pero hay compras sin terminar. Conservas tu lugar; si se
            liberan asientos, la fila volverá a avanzar.
          </p>
        )}
        <p className="nota-fila">
          No cierres esta pantalla: cuando sea tu turno, se abrirá solo el mapa de asientos y tendrás unos minutos
          para elegir.
        </p>
      </section>
      {reconectando && <Reconectando />}
      <button type="button" className="boton secundario" onClick={salir}>
        Salir de la fila
      </button>
    </>
  )
}

/** Región `aria-live` con la posición y la espera; habla a lo sumo cada 30 s (logica.debeAnunciar). */
function Anuncio({ vista }: { vista: Vista }) {
  const ultimo = useRef<{ tipo: Vista['tipo']; enMs: number } | null>(null)
  const [texto, setTexto] = useState('')
  const nuevo = textoAnuncio(vista)
  useEffect(() => {
    const ahora = Date.now()
    if (!debeAnunciar(ultimo.current, vista, ahora)) return
    ultimo.current = { tipo: vista.tipo, enMs: ahora }
    setTexto(nuevo)
  }, [nuevo, vista])
  return (
    <p className="solo-lectores" aria-live="polite" aria-atomic="true">
      {texto}
    </p>
  )
}

function Previa({ abreEn }: { abreEn: string | null }) {
  return (
    <p>
      La venta abre {abreEn ? `el ${diaYHora(abreEn)}` : 'en unos minutos'}. Al abrir, todas las personas de la sala previa
      reciben un lugar al azar, así que no hace falta llegar primero.
    </p>
  )
}

/** Barra decorativa de avance desde la posición con la que se llegó; las cifras ya lo dicen. */
function Avance({ inicial, actual }: { inicial: number | null; actual: number }) {
  if (!inicial || inicial <= 0) return null
  const hecho = Math.min(1, Math.max(0, (inicial - actual) / inicial))
  return (
    <div className="avance-fila" aria-hidden="true">
      <div style={{ width: `${Math.round(hecho * 100)}%` }} />
    </div>
  )
}

function Reconectando() {
  return (
    <p className="reconectando-fila" role="status">
      Reconectando con la fila… Conservas tu lugar.
    </p>
  )
}
