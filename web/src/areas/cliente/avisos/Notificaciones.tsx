// Notificaciones (E12 §3; RF-CLI-14; E07 §10). La bandeja de la cuenta, de la más nueva a la más
// antigua. Un aviso nuevo aparece sin recargar: el marco escucha `notificacion.nueva` y sube la
// "vuelta" (contexto.ts). Marcar como leída espera la respuesta del servidor (E12 §1.5).
// Dentro de <main> el único elemento de lista es cada aviso (duda 97 de la verificadora).
import { useState } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { Notificacion } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { limiteDeBandeja, MAXIMO, POR_PAGINA, useAvisos } from './contexto'

const OPERACIONES = ['GET /api/v1/yo/notificaciones', 'POST /api/v1/yo/notificaciones/{notificacion_id}/lectura'] as const

export function Notificaciones() {
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <Bandeja />
    </ExigeSesion>
  )
}

function Bandeja() {
  const { vuelta, refrescar } = useAvisos()
  const [cuantos, setCuantos] = useState(POR_PAGINA)
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/yo/notificaciones', { consulta: { limite: limiteDeBandeja(cuantos) }, senal }),
    [vuelta, cuantos],
  )
  const accion = useAccion()
  const [hecho, setHecho] = useState<string | null>(null)

  async function marcar(n: Notificacion) {
    setHecho(null)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/yo/notificaciones/{notificacion_id}/lectura', { ruta: { notificacion_id: n.id } }),
    )
    if (r.ok) {
      setHecho(`Marcaste como leída: ${n.titulo}`)
      refrescar()
    }
  }

  return (
    <>
      <Titulo texto="Notificaciones">Notificaciones</Titulo>
      <div role="status" aria-live="polite" className="solo-lectores">
        {hecho}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error)}
        </p>
      )}
      {carga.estado === 'cargando' && <Esqueleto filas={3} etiqueta="Cargando tus notificaciones" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <Vacio titulo="No tienes notificaciones">
            <p>Aquí verás tus compras, reembolsos, reventas y cambios en tus funciones.</p>
            <Link className="boton secundario" to="/">
              Ver la cartelera
            </Link>
          </Vacio>
        ) : (
          <>
            <p className="meta">
              {carga.datos.no_leidas === 0
                ? 'Leíste todas tus notificaciones.'
                : carga.datos.no_leidas === 1
                  ? 'Tienes 1 notificación sin leer.'
                  : `Tienes ${carga.datos.no_leidas} notificaciones sin leer.`}
            </p>
            <ul className="lista-avisos" aria-label="Tus notificaciones">
              {carga.datos.items.map((n) => (
                <Aviso key={n.id} aviso={n} ocupado={accion.ocupado} alMarcar={() => void marcar(n)} />
              ))}
            </ul>
            {carga.datos.cursor_siguiente && cuantos < MAXIMO && (
              <button type="button" className="boton secundario" onClick={() => setCuantos((c) => c + POR_PAGINA)}>
                Ver notificaciones anteriores
              </button>
            )}
          </>
        ))}
    </>
  )
}

function Aviso({ aviso, ocupado, alMarcar }: { aviso: Notificacion; ocupado: boolean; alMarcar: () => void }) {
  const nueva = aviso.leida_en === null
  const compraId = typeof aviso.datos.compra_id === 'string' ? aviso.datos.compra_id : null
  return (
    <li className={nueva ? 'aviso-avisos nueva-avisos' : 'aviso-avisos'}>
      <div className="cabeza-avisos">
        <h2>{aviso.titulo}</h2>
        {nueva && <span className="marca-nueva-avisos">Sin leer</span>}
      </div>
      {aviso.cuerpo && <p>{aviso.cuerpo}</p>}
      <p className="meta">{diaYHora(aviso.creado_en)}</p>
      <div className="acciones-avisos">
        {compraId && (
          <Link to={`/compra/${compraId}`} className="boton-enlace">
            Ver la compra
          </Link>
        )}
        {nueva && (
          <button type="button" className="boton secundario" disabled={ocupado} onClick={alMarcar}>
            Marcar como leída
          </button>
        )}
      </div>
    </li>
  )
}
