// Confirmación dentro de la página para toda acción irreversible (cancelar, retirar, elegir
// reembolso). Es un <dialog> nativo abierto con showModal(): el navegador atrapa el foco, lo
// devuelve al cerrar y cierra con Esc, sin código propio. Muestra los montos que dio el servidor.
import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'

export function Confirmar({
  abierto,
  titulo,
  children,
  textoConfirmar,
  textoVolver,
  ocupado = false,
  peligro = false,
  alConfirmar,
  alCerrar,
}: {
  abierto: boolean
  titulo: string
  children: ReactNode
  textoConfirmar: string
  textoVolver: string
  ocupado?: boolean
  peligro?: boolean
  alConfirmar: () => void
  alCerrar: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()

  // Antes de pintar: al terminar el clic que lo abre, el diálogo ya está abierto.
  useLayoutEffect(() => {
    const d = ref.current
    if (!d) return
    if (abierto && !d.open) d.showModal()
    if (!abierto && d.open) d.close()
  }, [abierto])

  return (
    <dialog
      ref={ref}
      className="dialogo"
      aria-labelledby={`${id}-titulo`}
      aria-describedby={`${id}-texto`}
      // Esc o el botón de volver: el estado de React manda.
      onClose={() => {
        if (abierto) alCerrar()
      }}
    >
      <h2 id={`${id}-titulo`}>{titulo}</h2>
      <div id={`${id}-texto`} className="dialogo-texto">
        {children}
      </div>
      <div className="dialogo-acciones">
        <button type="button" className="boton secundario" onClick={alCerrar} disabled={ocupado}>
          {textoVolver}
        </button>
        <button
          type="button"
          className={peligro ? 'boton peligro' : 'boton'}
          onClick={alConfirmar}
          disabled={ocupado}
          aria-describedby={`${id}-texto`}
        >
          {textoConfirmar}
        </button>
      </div>
    </dialog>
  )
}
