// Lector de puerta (E12 §8, E09 §10.2): la cámara lee el QR, el motor decide (con el servidor o
// sin conexión) y el resultado se ve a pantalla completa. Indicador permanente de conexión y
// pendientes, y botones grandes de modo. Va en su propio trozo (jsQR y la firma).
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'

import type { Dispositivo } from '../../api/tipos'
import { Titulo } from '../../componentes/Titulo'
import { borrarPendientes, guardarManifiesto, registrarDecision, type Guardado, type SesionLector } from './almacen'
import { abrirCamara, cerrarCamara, leerCuadros } from './camara'
import type { TipoValidacion } from './decision'
import { MotorLector, type Lectura } from './motor'
import { redDeLaApi } from './red'
import { Resultado } from './Resultado'
import { avisar } from './sonido'
import { nombreFuncion, textoConexion } from './textos'

export interface PropiedadesLector {
  dispositivo: Dispositivo
  guardado: Guardado & { sesion: SesionLector }
  alCambiarFunciones: () => void
}

const MODOS: { tipo: TipoValidacion; texto: string }[] = [
  { tipo: 'ingreso', texto: 'Ingreso' },
  { tipo: 'salida', texto: 'Salida' },
  { tipo: 'reingreso', texto: 'Reingreso' },
]

type Camara = { estado: 'abriendo' } | { estado: 'lista' } | { estado: 'error' }

export function Lector({ dispositivo, guardado, alCambiarFunciones }: PropiedadesLector) {
  const [motor] = useState(
    () =>
      new MotorLector(dispositivo, guardado, {
        red: redDeLaApi,
        persistencia: { registrarDecision, borrarPendientes, guardarManifiesto },
      }),
  )
  const foto = useSyncExternalStore(motor.suscribir, motor.instantanea)
  const [modo, setModo] = useState<TipoValidacion>('ingreso')
  // `n` distingue una lectura de la siguiente aunque digan lo mismo.
  const [lectura, setLectura] = useState<{ l: Lectura; n: number } | null>(null)
  const cuenta = useRef(0)
  const [camara, setCamara] = useState<Camara>({ estado: 'abriendo' })
  const [vuelta, setVuelta] = useState(0)
  const video = useRef<HTMLVideoElement>(null)
  const zona = useRef<HTMLDivElement>(null)

  // Lo que el bucle de la cámara necesita sin volver a crearse.
  const modoActual = useRef(modo)
  const ocupado = useRef(false)
  const ultimo = useRef<string | null>(null)
  useEffect(() => {
    modoActual.current = modo
  }, [modo])

  useEffect(() => motor.iniciar(), [motor])

  const alLeer = useCallback(
    (texto: string | null) => {
      // El mismo QR frente a la cámara no se vuelve a decidir hasta que la persona lo retire.
      if (texto === null || ocupado.current || texto === ultimo.current) {
        ultimo.current = texto
        return
      }
      ultimo.current = texto
      ocupado.current = true
      motor.procesar(texto, modoActual.current).then(
        (l) => {
          cuenta.current += 1
          setLectura({ l, n: cuenta.current })
          avisar(l.datos.resultado === 'aceptada')
        },
        () => {
          // No debería pasar (el motor no lanza); si pasa, se puede leer otra vez.
          ocupado.current = false
          ultimo.current = null
        },
      )
    },
    [motor],
  )

  useEffect(() => {
    const v = video.current
    if (!v) return
    let flujo: MediaStream | null = null
    let detener: (() => void) | null = null
    let vigente = true
    abrirCamara(v).then(
      (f) => {
        if (!vigente) {
          cerrarCamara(f, v)
          return
        }
        flujo = f
        setCamara({ estado: 'lista' })
        detener = leerCuadros(v, alLeer)
      },
      () => {
        if (vigente) setCamara({ estado: 'error' })
      },
    )
    return () => {
      vigente = false
      detener?.()
      cerrarCamara(flujo, v)
    }
  }, [alLeer, vuelta])

  const cerrarResultado = useCallback(() => {
    setLectura(null)
    ocupado.current = false
    zona.current?.focus({ preventScroll: true })
  }, [])

  const funciones = motor.funciones

  return (
    <div className="lector">
      <Titulo texto="Puerta: lector">Lector</Titulo>
      <p className={`conexion ${foto.enLinea ? 'conexion-si' : 'conexion-no'}`} role="status">
        <span aria-hidden="true">{foto.enLinea ? '●' : '○'}</span> {textoConexion(foto.enLinea, foto.pendientes)}
      </p>
      {foto.problema && (
        <p className="alerta error" role="alert">
          {foto.problema}
        </p>
      )}

      <div className="modos" role="group" aria-label="Modo del lector">
        {MODOS.map((m) => (
          <button
            key={m.tipo}
            type="button"
            className="modo"
            aria-pressed={modo === m.tipo}
            onClick={() => {
              setModo(m.tipo)
              // Al cambiar de modo, el QR que esté delante se puede leer de nuevo.
              ultimo.current = null
            }}
          >
            {m.texto}
          </button>
        ))}
      </div>

      <div className="visor" ref={zona} tabIndex={-1} role="region" aria-label={`Cámara del lector, modo ${modo}`}>
        <video ref={video} className="video" muted playsInline aria-hidden="true" />
        <div className="visor-marco" aria-hidden="true" />
        {camara.estado === 'abriendo' && <p className="visor-estado">Abriendo la cámara…</p>}
        {camara.estado === 'error' && (
          <div className="visor-estado" role="alert">
            <p>No pudimos abrir la cámara. Revisa que el navegador tenga permiso para usarla.</p>
            <button type="button" className="boton" onClick={() => setVuelta((n) => n + 1)}>
              Reintentar
            </button>
          </div>
        )}
      </div>
      <p className="meta">Apunta la cámara al código QR de la entrada.</p>

      <div className="bloque-funciones">
        <h2>Funciones de esta puerta</h2>
        <ul className="lista-gestion">
          {funciones.map((f) => (
            <li key={f.id}>
              {nombreFuncion(f)}
            </li>
          ))}
        </ul>
        <p>
          <button type="button" className="boton-enlace" onClick={alCambiarFunciones}>
            Cambiar funciones
          </button>
        </p>
      </div>

      {lectura && <Resultado key={lectura.n} datos={lectura.l.datos} alCerrar={cerrarResultado} />}
    </div>
  )
}
