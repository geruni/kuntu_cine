// Encabezado de pantalla. Al cambiar de pantalla el foco va al encabezado (E12 §5, 2.4.3) y el
// título de la pestaña lo repite.
import { useEffect, useRef, type ReactNode } from 'react'

export function Titulo({ children, texto }: { children: ReactNode; texto: string }) {
  const ref = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    document.title = `${texto} · Kuntur Cines`
    ref.current?.focus({ preventScroll: true })
  }, [texto])
  return (
    <h1 ref={ref} tabIndex={-1}>
      {children}
    </h1>
  )
}
