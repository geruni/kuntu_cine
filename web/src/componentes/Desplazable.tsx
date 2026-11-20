// Carril horizontal que también se usa con mouse. Con touchpad o en el celular se desliza solo, pero
// con un mouse de rueda no hay forma evidente de moverlo: por eso lleva flechas en los bordes (solo
// si queda contenido hacia ese lado) y se puede arrastrar. No se convierte la rueda vertical en
// horizontal: secuestraría el desplazamiento de la página.
import { useCallback, useEffect, useRef, useState, type HTMLAttributes, type ReactNode } from 'react'

type Props = HTMLAttributes<HTMLDivElement> & { children: ReactNode }

const UMBRAL_ARRASTRE = 6 // px: menos que esto es un clic, no un arrastre

export function Desplazable({ className = '', children, ...resto }: Props) {
  const carril = useRef<HTMLDivElement>(null)
  const [atras, setAtras] = useState(false)
  const [adelante, setAdelante] = useState(false)

  const medir = useCallback(() => {
    const el = carril.current
    if (!el) return
    setAtras(el.scrollLeft > 2)
    setAdelante(el.scrollLeft + el.clientWidth < el.scrollWidth - 2)
  }, [])

  useEffect(() => {
    const el = carril.current
    if (!el) return
    medir()
    el.addEventListener('scroll', medir, { passive: true })
    const ro = new ResizeObserver(medir)
    ro.observe(el)
    // Al cambiar los hijos (otra sede, otros días) cambia el ancho del contenido.
    const mo = new MutationObserver(medir)
    mo.observe(el, { childList: true, subtree: true })
    return () => {
      el.removeEventListener('scroll', medir)
      ro.disconnect()
      mo.disconnect()
    }
  }, [medir])

  // Lo elegido debe verse: si el día activo quedó fuera del carril, se trae a la vista.
  useEffect(() => {
    const el = carril.current
    const activo = el?.querySelector<HTMLElement>('[aria-pressed="true"], [aria-current="true"]')
    if (!el || !activo) return
    const izq = activo.offsetLeft - el.offsetLeft
    if (izq < el.scrollLeft || izq + activo.offsetWidth > el.scrollLeft + el.clientWidth) {
      el.scrollLeft = izq - 8
    }
  }, [children])

  function mover(sentido: 1 | -1) {
    const el = carril.current
    if (!el) return
    const reducir = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollBy({ left: sentido * el.clientWidth * 0.8, behavior: reducir ? 'auto' : 'smooth' })
  }

  // Arrastre con mouse (el tacto ya desliza de forma nativa).
  const arrastre = useRef<{ x: number; inicio: number; activo: boolean; id: number } | null>(null)
  function alPresionar(e: React.PointerEvent<HTMLDivElement>) {
    if (e.pointerType !== 'mouse' || e.button !== 0) return
    arrastre.current = { x: e.clientX, inicio: e.currentTarget.scrollLeft, activo: false, id: e.pointerId }
  }
  function alMover(e: React.PointerEvent<HTMLDivElement>) {
    const a = arrastre.current
    if (!a) return
    const dx = e.clientX - a.x
    if (!a.activo && Math.abs(dx) < UMBRAL_ARRASTRE) return
    if (!a.activo) {
      a.activo = true
      e.currentTarget.setPointerCapture(a.id)
      e.currentTarget.classList.add('arrastrando')
    }
    e.currentTarget.scrollLeft = a.inicio - dx
  }
  function alSoltar(e: React.PointerEvent<HTMLDivElement>) {
    const a = arrastre.current
    arrastre.current = null
    if (!a?.activo) return
    e.currentTarget.classList.remove('arrastrando')
    // El clic que sigue al arrastre no debe elegir el chip sobre el que se soltó.
    const el = e.currentTarget
    const anular = (ev: MouseEvent) => {
      ev.preventDefault()
      ev.stopPropagation()
    }
    el.addEventListener('click', anular, { capture: true, once: true })
    setTimeout(() => el.removeEventListener('click', anular, { capture: true }), 0)
  }

  const bordes = `${atras ? ' hay-atras' : ''}${adelante ? ' hay-adelante' : ''}`
  return (
    <div className={`desplazable${bordes}`}>
      {/* Ayuda solo para mouse: con teclado se recorre con Tab y el foco ya desplaza el carril. */}
      <button type="button" className="desplazable-flecha atras" tabIndex={-1} aria-hidden="true" hidden={!atras} onClick={() => mover(-1)}>
        <svg viewBox="0 0 24 24" width="18" height="18"><path d="M15 5l-7 7 7 7" /></svg>
      </button>
      <div
        ref={carril}
        className={className}
        onPointerDown={alPresionar}
        onPointerMove={alMover}
        onPointerUp={alSoltar}
        onPointerCancel={alSoltar}
        {...resto}
      >
        {children}
      </div>
      <button type="button" className="desplazable-flecha adelante" tabIndex={-1} aria-hidden="true" hidden={!adelante} onClick={() => mover(1)}>
        <svg viewBox="0 0 24 24" width="18" height="18"><path d="M9 5l7 7-7 7" /></svg>
      </button>
    </div>
  )
}
