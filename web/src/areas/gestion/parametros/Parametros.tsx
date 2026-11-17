// Parámetros (E12 §3; E07 §13; RF-GER-16). Todos son enteros con su mínimo y máximo (E02 §10). El
// cambio rige sin reiniciar nada y queda en auditoría, así que se confirma mostrando el valor
// actual y el nuevo. El rango lo vuelve a revisar el servidor (`VALIDACION`).
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { ParametroAdmin } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { normalizarEntero, rangoDe } from '../comun/logica'


export default function Parametros() {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/admin/parametros', { senal }), [vuelta])
  const [borradores, setBorradores] = useState<Record<string, string>>({})
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [porConfirmar, setPorConfirmar] = useState<{ p: ParametroAdmin; valor: number } | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const accion = useAccion()

  function pedirCambio(p: ParametroAdmin) {
    const valor = normalizarEntero(borradores[p.clave] ?? '', p.minimo, p.maximo)
    if (valor === null) {
      setErrores((e) => ({ ...e, [p.clave]: `Escribe un número entero ${rangoDe(p)}.` }))
      return
    }
    setErrores((e) => ({ ...e, [p.clave]: '' }))
    accion.limpiar()
    setHecho(null)
    setPorConfirmar({ p, valor })
  }

  async function cambiar() {
    if (!porConfirmar) return
    const { p, valor } = porConfirmar
    setPorConfirmar(null)
    const r = await accion.ejecutar(() =>
      api.put('/api/v1/admin/parametros/{clave}', { ruta: { clave: p.clave }, cuerpo: { valor } }),
    )
    if (r.ok) {
      setHecho(`Cambiamos ${r.valor.clave} a ${String(r.valor.valor)}. Rige desde ahora.`)
      setBorradores((b) => ({ ...b, [p.clave]: '' }))
      setVuelta((v) => v + 1)
    }
  }

  return (
    <>
      <Titulo texto="Parámetros">Parámetros</Titulo>
      <p className="meta">
        Valores con los que funciona el sistema. Un cambio rige en segundos, sin reiniciar nada, y queda en la auditoría.
      </p>
      <div role="status" aria-live="polite">
        {accion.ocupado && <p className="alerta info">Guardando…</p>}
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      {carga.estado === 'cargando' && <Esqueleto filas={3} etiqueta="Cargando los parámetros" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <Vacio titulo="No hay parámetros">
            <p>Si esperabas verlos, avisa a TI: el sistema debería traerlos de fábrica.</p>
          </Vacio>
        ) : (
          <section className="bloque-gestion" aria-labelledby="titulo-parametros">
            <h2 id="titulo-parametros">Valores</h2>
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de parámetros">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Parámetro</th>
                    <th scope="col">Valor</th>
                    <th scope="col">Rango</th>
                    <th scope="col">Nuevo valor</th>
                    <th scope="col">Cambiar</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.items.map((p) => (
                    <tr key={p.clave}>
                      <th scope="row">
                        {p.clave}
                        <br />
                        <span className="meta">{p.descripcion}</span>
                      </th>
                      <td className="cifra-gestion">{String(p.valor)}</td>
                      <td className="cifra-gestion">{rangoDe(p)}</td>
                      <td>
                        <Campo
                          id={`param-${p.clave}`}
                          etiqueta={`Nuevo valor, ${p.clave}`}
                          oculta
                          enTabla
                          modo="numeric"
                          valor={borradores[p.clave] ?? ''}
                          error={errores[p.clave] || undefined}
                          alCambiar={(v) => setBorradores((b) => ({ ...b, [p.clave]: v }))}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className="boton secundario"
                          aria-label={`Cambiar, ${p.clave}`}
                          disabled={accion.ocupado || !(borradores[p.clave] ?? '').trim()}
                          onClick={() => pedirCambio(p)}
                        >
                          Cambiar
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}
      <Confirmar
        abierto={porConfirmar !== null}
        titulo={porConfirmar ? `Cambiar ${porConfirmar.p.clave}` : 'Cambiar el parámetro'}
        textoConfirmar="Cambiar"
        textoVolver="Volver"
        alCerrar={() => setPorConfirmar(null)}
        alConfirmar={() => void cambiar()}
      >
        {porConfirmar && (
          <>
            <p>
              De <strong>{String(porConfirmar.p.valor)}</strong> a <strong>{porConfirmar.valor}</strong>.
            </p>
            <p>{porConfirmar.p.descripcion}</p>
            <p>Rige en segundos para todas las sedes y queda en la auditoría.</p>
          </>
        )}
      </Confirmar>
    </>
  )
}
