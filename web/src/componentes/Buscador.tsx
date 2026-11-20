// Caja de búsqueda por título. Para volver a su valor inicial, quien la usa le cambia la `key`.
import { useState, type FormEvent } from 'react'

export function Buscador({ alBuscar, inicial = '' }: { alBuscar: (q: string) => void; inicial?: string }) {
  const [q, setQ] = useState(inicial)
  function enviar(e: FormEvent) {
    e.preventDefault()
    if (q.trim()) alBuscar(q.trim())
  }
  return (
    <form role="search" className="buscador" onSubmit={enviar}>
      <label htmlFor="q">Buscar película</label>
      <div className="buscador-caja">
        <svg className="buscador-lupa" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">
          <circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" strokeWidth="2.2" />
          <path d="M15.5 15.5 20 20" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
        </svg>
        <input id="q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Por ejemplo, Los Andes" />
        <button type="submit" className="boton">
          Buscar
        </button>
      </div>
    </form>
  )
}
