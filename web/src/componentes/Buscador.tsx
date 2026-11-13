// Caja de búsqueda por título. Para volver a su valor inicial, quien la usa le cambia la `key`.
import { useState, type FormEvent } from 'react'

export function Buscador({ alBuscar, inicial = '' }: { alBuscar: (q: string) => void; inicial?: string }) {
  const [q, setQ] = useState(inicial)
  function enviar(e: FormEvent) {
    e.preventDefault()
    if (q.trim()) alBuscar(q.trim())
  }
  return (
    <form role="search" className="busqueda" onSubmit={enviar}>
      <div className="campo">
        <label htmlFor="q">Buscar película</label>
        <input id="q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Por ejemplo, Los Andes" />
      </div>
      <button type="submit" className="boton">
        Buscar
      </button>
    </form>
  )
}
