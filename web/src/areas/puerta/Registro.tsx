// Registrar el lector (E12 §3, E07 §8 `POST /ingreso/dispositivos`). El id lo genera el dispositivo
// y se guarda en IndexedDB: con un dispositivo ya registrado, esta pantalla no vuelve a salir.
// La sede la pone el servidor (la de quien registra), nunca un selector.
import { useState, type FormEvent } from 'react'

import { api } from '../../api/cliente'
import type { Dispositivo } from '../../api/tipos'
import { mensajeDeError } from '../../componentes/errores'
import { Titulo } from '../../componentes/Titulo'
import { guardarDispositivo } from './almacen'

export function Registro({ alRegistrar }: { alRegistrar: (d: Dispositivo) => void }) {
  // El mismo id en cada reintento: repetir el registro no duplica el dispositivo (duda 151).
  const [id] = useState(() => crypto.randomUUID())
  const [nombre, setNombre] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function registrar(e: FormEvent) {
    e.preventDefault()
    if (ocupado) return
    const limpio = nombre.trim()
    if (!limpio || limpio.length > 80) {
      setError('Escribe un nombre para este lector, de hasta 80 caracteres. Por ejemplo: "Puerta sala 3".')
      return
    }
    setOcupado(true)
    setError(null)
    try {
      const d = await api.post('/api/v1/ingreso/dispositivos', { cuerpo: { id, nombre: limpio } })
      const dispositivo = { id: d.id.toLowerCase(), sede_id: d.sede_id, nombre: d.nombre }
      await guardarDispositivo(dispositivo)
      alRegistrar(dispositivo)
    } catch (err) {
      setError(mensajeDeError(err))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <div className="seccion">
      <Titulo texto="Puerta: registrar el lector">Registrar este lector</Titulo>
      <p>Ponle un nombre para reconocerlo en el tablero del supervisor. Se registra una sola vez en este dispositivo.</p>
      <form className="formulario" onSubmit={registrar} noValidate>
        {error && (
          <p className="alerta error" role="alert" id="error-registro">
            {error}
          </p>
        )}
        <div className="campo">
          <label htmlFor="nombre-lector">Nombre</label>
          <input
            id="nombre-lector"
            type="text"
            maxLength={80}
            autoComplete="off"
            value={nombre}
            onChange={(e) => setNombre(e.target.value)}
            aria-describedby={error ? 'error-registro' : undefined}
          />
        </div>
        <button type="submit" className="boton ancho" disabled={ocupado}>
          {ocupado ? 'Registrando…' : 'Registrar'}
        </button>
      </form>
    </div>
  )
}
