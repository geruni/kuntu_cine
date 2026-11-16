// Área `taquilla` (E03 §10, E12 §3). Se carga bajo demanda (rutas.tsx): nada de esto entra en el
// paquete inicial del área cliente. Ingresar con segundo factor → abrir turno → vender, buscar
// compras y cerrar con arqueo, en una sola pantalla ancha con atajos de teclado.
import './taquilla.css'

import { useCallback, useEffect, useState } from 'react'

import { api, ErrorApi } from '../../api/cliente'
import type { Turno } from '../../api/tipos'
import { ErrorConReintento, Esqueleto } from '../../componentes/Estados'
import { AccesoPersonal } from '../../componentes/personal/AccesoPersonal'
import { MarcoPersonal } from '../../componentes/personal/Marco'
import { hora, soles } from '../../componentes/formatos'
import { Titulo } from '../../componentes/Titulo'
import { Buscar } from './Buscar'
import { ATAJOS, accionDeTecla, type AccionAtajo } from './logica'
import { AbrirTurno, PanelCierre, TurnoCerrado } from './Turno'
import { Venta } from './Venta'

export function Area() {
  return (
    <MarcoPersonal area="Taquilla" ancho>
      <AccesoPersonal area="Taquilla">
        <Taquilla />
      </AccesoPersonal>
    </MarcoPersonal>
  )
}

type EstadoTurno =
  | { tipo: 'cargando' }
  | { tipo: 'sin_turno' }
  | { tipo: 'abierto'; turno: Turno }
  | { tipo: 'cerrado'; turno: Turno }
  | { tipo: 'error'; error: unknown }

function Taquilla() {
  const [estado, setEstado] = useState<EstadoTurno>({ tipo: 'cargando' })
  const [vuelta, setVuelta] = useState(0)
  // Volver a pedir el turno no pasa por "cargando": la venta en pantalla sigue montada.
  const cargar = useCallback(() => setVuelta((v) => v + 1), [])

  useEffect(() => {
    const control = new AbortController()
    api.get('/api/v1/taquilla/turnos/actual', { senal: control.signal }).then(
      (turno) => setEstado({ tipo: 'abierto', turno }),
      (e: unknown) => {
        if (control.signal.aborted) return
        if (e instanceof ErrorApi && e.codigo === 'TURNO_CAJA_REQUERIDO') setEstado({ tipo: 'sin_turno' })
        else setEstado({ tipo: 'error', error: e })
      },
    )
    return () => control.abort()
  }, [vuelta])

  switch (estado.tipo) {
    case 'cargando':
      return <Esqueleto filas={2} etiqueta="Revisando tu turno de caja" />
    case 'error':
      return (
        <div className="seccion">
          <Titulo texto="Taquilla">Taquilla</Titulo>
          <ErrorConReintento error={estado.error} reintentar={cargar} />
        </div>
      )
    case 'sin_turno':
      return <AbrirTurno alAbrir={(turno) => setEstado({ tipo: 'abierto', turno })} />
    case 'cerrado':
      return <TurnoCerrado turno={estado.turno} alAbrirOtro={() => setEstado({ tipo: 'sin_turno' })} />
    case 'abierto':
      return (
        <PantallaVenta
          turno={estado.turno}
          // Tras una venta se actualiza el resumen del turno sin volver a "cargando".
          recargar={cargar}
          alCerrar={(turno) => setEstado({ tipo: 'cerrado', turno })}
        />
      )
  }
}

function enfocar(selector: string) {
  const el = document.querySelector<HTMLElement>(selector)
  if (!el) return false
  el.focus()
  return true
}

function PantallaVenta({ turno, recargar, alCerrar }: { turno: Turno; recargar: () => void; alCerrar: (t: Turno) => void }) {
  const [panel, setPanel] = useState<'ninguno' | 'buscar' | 'cierre'>('ninguno')

  // Atajos (E12 §3): teclas de función que solo mueven el foco o pulsan un botón visible.
  useEffect(() => {
    const alPulsar = (e: KeyboardEvent) => {
      const accion: AccionAtajo | null = accionDeTecla(e)
      if (!accion) return
      e.preventDefault()
      switch (accion) {
        case 'funcion':
          if (!enfocar('input[name="taq-funcion"]:checked')) enfocar('#taq-funcion')
          break
        case 'asientos':
          enfocar('#taq-mapa button[tabindex="0"]')
          break
        case 'monto':
          enfocar('#taq-monto')
          break
        case 'cobrar': {
          const b = document.querySelector<HTMLButtonElement>('#taq-cobrar')
          if (b && !b.disabled) {
            b.focus()
            b.click()
          }
          break
        }
        case 'buscar':
          // Al abrirse, la búsqueda pone el foco en su cuadro.
          if (!enfocar('#taq-codigo')) setPanel('buscar')
          break
      }
    }
    document.addEventListener('keydown', alPulsar)
    return () => document.removeEventListener('keydown', alPulsar)
  }, [])

  return (
    <div className="taquilla">
      <div className="cabecera-taquilla">
        <Titulo texto="Taquilla: venta">Venta en taquilla</Titulo>
        <p className="meta">
          Turno abierto desde las {hora(turno.abierto_en)} · Fondo {soles(turno.fondo_inicial)} · Ventas en efectivo{' '}
          {soles(turno.ventas.efectivo)}
        </p>
        <div className="acciones-venta">
          <button
            type="button"
            className="boton secundario"
            aria-expanded={panel === 'buscar'}
            aria-controls="panel-buscar"
            aria-keyshortcuts="F9"
            onClick={() => setPanel(panel === 'buscar' ? 'ninguno' : 'buscar')}
          >
            Buscar compra
          </button>
          <button
            type="button"
            className="boton secundario"
            aria-expanded={panel === 'cierre'}
            aria-controls="panel-cierre"
            onClick={() => setPanel(panel === 'cierre' ? 'ninguno' : 'cierre')}
          >
            Cerrar turno
          </button>
        </div>
      </div>
      <aside className="atajos no-imprimir" aria-labelledby="titulo-atajos">
        <h2 id="titulo-atajos">Atajos de teclado</h2>
        <ul>
          {ATAJOS.map((a) => (
            <li key={a.tecla}>
              <kbd>{a.tecla}</kbd> {a.texto}
            </li>
          ))}
          <li>
            <kbd>Flechas</kbd> moverse por el mapa · <kbd>Enter</kbd> elegir asiento
          </li>
        </ul>
      </aside>
      <div id="panel-cierre">{panel === 'cierre' && <PanelCierre alCerrar={alCerrar} alCancelar={() => setPanel('ninguno')} />}</div>
      <div id="panel-buscar">{panel === 'buscar' && <Buscar />}</div>
      <Venta sedeId={turno.sede_id} alVender={recargar} />
    </div>
  )
}
