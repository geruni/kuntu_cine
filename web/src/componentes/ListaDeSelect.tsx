// Lista desplegable con el diseño de Kuntur para los <select> de los formularios (`.campo select`).
//
// La lista que abre un <select> la dibuja el sistema y no se puede estilizar en Firefox (todavía no
// soporta `appearance: base-select`). No se reemplaza el <select>: sigue siendo el control real, con su
// rol, su etiqueta, su teclado y `selectOption` en las pruebas. Solo cuando se abre con el MOUSE se
// impide la lista del sistema y se muestra esta. Con teclado y con el dedo se usa la nativa (en el
// celular la rueda del sistema es más cómoda que cualquier lista propia).
//
// Se monta una sola vez (principal.tsx) y escucha en el documento, así cubre todas las pantallas sin
// tocar cada formulario.
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

type Opcion = { valor: string; texto: string; desactivada: boolean }
type Abierta = { select: HTMLSelectElement; opciones: Opcion[]; activa: number; arriba: boolean; caja: DOMRect }

const ALTO_MAXIMO = 320

// React vigila el valor de un <select> controlado: hay que usar el setter nativo y luego avisar con un
// evento `change` para que su onChange se ejecute como si lo hubiera elegido el usuario.
function elegirEnSelect(select: HTMLSelectElement, valor: string) {
  if (select.value === valor) return
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set
  setter?.call(select, valor)
  select.dispatchEvent(new Event('input', { bubbles: true }))
  select.dispatchEvent(new Event('change', { bubbles: true }))
}

function esCandidato(el: EventTarget | null): el is HTMLSelectElement {
  return (
    el instanceof HTMLSelectElement &&
    !el.multiple &&
    el.size <= 1 &&
    !el.disabled &&
    el.closest('.campo') !== null
  )
}

export function ListaDeSelect() {
  const [abierta, setAbierta] = useState<Abierta | null>(null)
  const ultimoPuntero = useRef<string>('mouse')
  const lista = useRef<HTMLUListElement>(null)

  const cerrar = useCallback((devolverFoco = true) => {
    setAbierta((a) => {
      if (a && devolverFoco) a.select.focus({ preventScroll: true })
      return null
    })
  }, [])

  // Abrir: solo con el botón principal del mouse.
  useEffect(() => {
    function alPuntero(e: PointerEvent) {
      ultimoPuntero.current = e.pointerType
    }
    function alPresionar(e: MouseEvent) {
      if (e.button !== 0 || ultimoPuntero.current !== 'mouse' || !esCandidato(e.target)) return
      const select = e.target
      e.preventDefault() // sin esto se abre también la lista del sistema
      setAbierta((a) => {
        if (a?.select === select) return null // segundo clic: cierra
        select.focus({ preventScroll: true })
        const opciones = Array.from(select.options).map((o) => ({ valor: o.value, texto: o.text, desactivada: o.disabled }))
        const caja = select.getBoundingClientRect()
        const abajo = window.innerHeight - caja.bottom
        const alto = Math.min(ALTO_MAXIMO, opciones.length * 48 + 16)
        return {
          select,
          opciones,
          activa: Math.max(0, select.selectedIndex),
          arriba: abajo < alto + 12 && caja.top > abajo,
          caja,
        }
      })
    }
    document.addEventListener('pointerdown', alPuntero, true)
    document.addEventListener('mousedown', alPresionar, true)
    return () => {
      document.removeEventListener('pointerdown', alPuntero, true)
      document.removeEventListener('mousedown', alPresionar, true)
    }
  }, [])

  // Mientras está abierta: teclado, clic fuera, desplazamiento y cambio de tamaño.
  useEffect(() => {
    if (!abierta) return
    const { select } = abierta
    function mover(paso: number, desde?: number) {
      setAbierta((a) => {
        if (!a) return a
        let i = desde ?? a.activa
        for (let n = 0; n < a.opciones.length; n++) {
          i = Math.min(a.opciones.length - 1, Math.max(0, i + paso))
          if (!a.opciones[i]?.desactivada) break
        }
        return { ...a, activa: i }
      })
    }
    function alTecla(e: KeyboardEvent) {
      const teclas: Record<string, () => void> = {
        ArrowDown: () => mover(1),
        ArrowUp: () => mover(-1),
        Home: () => mover(1, -1),
        End: () => mover(-1, abierta!.opciones.length),
        Escape: () => cerrar(),
        Enter: () => elegir(),
        ' ': () => elegir(),
      }
      if (e.key === 'Tab') return cerrar(false)
      const accion = teclas[e.key]
      if (!accion) return
      e.preventDefault()
      e.stopPropagation()
      accion()
    }
    function elegir() {
      setAbierta((a) => {
        if (a) {
          const o = a.opciones[a.activa]
          if (o && !o.desactivada) elegirEnSelect(a.select, o.valor)
          a.select.focus({ preventScroll: true })
        }
        return null
      })
    }
    function alClicFuera(e: MouseEvent) {
      const t = e.target as Node
      if (t === select || lista.current?.contains(t)) return
      cerrar(false)
    }
    // Si la página se mueve, la lista acompaña a su control (va en `position: fixed`). Solo se cierra si
    // el control sale de la pantalla.
    function alDesplazar(e: Event) {
      if (lista.current?.contains(e.target as Node)) return
      const caja = select.getBoundingClientRect()
      if (caja.bottom < 0 || caja.top > window.innerHeight) return cerrar(false)
      setAbierta((a) => (a ? { ...a, caja } : a))
    }
    const alRedimensionar = () => cerrar(false)
    document.addEventListener('keydown', alTecla, true)
    document.addEventListener('mousedown', alClicFuera, true)
    window.addEventListener('scroll', alDesplazar, true)
    window.addEventListener('resize', alRedimensionar)
    return () => {
      document.removeEventListener('keydown', alTecla, true)
      document.removeEventListener('mousedown', alClicFuera, true)
      window.removeEventListener('scroll', alDesplazar, true)
      window.removeEventListener('resize', alRedimensionar)
    }
  }, [abierta, cerrar])

  // La opción activa siempre a la vista.
  // Se mueve solo la lista: scrollIntoView también movería la página, y eso la cerraría.
  useEffect(() => {
    const ul = lista.current
    const li = ul?.querySelector<HTMLElement>('[data-activa="true"]')
    if (!ul || !li) return
    if (li.offsetTop < ul.scrollTop) ul.scrollTop = li.offsetTop - 8
    else if (li.offsetTop + li.offsetHeight > ul.scrollTop + ul.clientHeight) {
      ul.scrollTop = li.offsetTop + li.offsetHeight - ul.clientHeight + 8
    }
  }, [abierta?.activa])

  if (!abierta) return null
  const { caja, arriba, opciones, activa, select } = abierta
  const ancho = Math.max(caja.width, 220)
  const izquierda = Math.min(caja.left, window.innerWidth - ancho - 8)
  const estilo: React.CSSProperties = arriba
    ? { left: izquierda, width: ancho, bottom: window.innerHeight - caja.top + 8 }
    : { left: izquierda, width: ancho, top: caja.bottom + 8 }

  return createPortal(
    <ul
      ref={lista}
      className={`lista-select${arriba ? ' arriba' : ''}`}
      style={estilo}
      // Solo visual: el control accesible sigue siendo el <select> (que conserva el foco). Si esta lista
      // también expusiera opciones, el lector de pantalla las anunciaría dos veces.
      aria-hidden="true"
    >
      {opciones.map((o, i) => (
        <li
          key={`${o.valor}-${i}`}
          data-elegida={o.valor === select.value}
          data-desactivada={o.desactivada}
          data-activa={i === activa}
          className="lista-select-opcion"
          onMouseEnter={() => !o.desactivada && setAbierta((a) => (a ? { ...a, activa: i } : a))}
          onMouseDown={(e) => e.preventDefault()} // el foco se queda en el <select>
          onClick={() => {
            if (o.desactivada) return
            elegirEnSelect(select, o.valor)
            cerrar()
          }}
        >
          {o.texto}
        </li>
      ))}
    </ul>,
    document.body,
  )
}
