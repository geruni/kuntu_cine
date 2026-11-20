// Parámetros (E12 §3; E07 §13; RF-GER-16). Todos son enteros con su mínimo y máximo (E02 §10). El
// cambio rige sin reiniciar nada y queda en auditoría, así que se confirma mostrando el valor
// actual y el nuevo. El rango lo vuelve a revisar el servidor (`VALIDACION`).
//
// Se agrupan por tema y se muestran con nombre legible, qué controlan y su valor en la unidad que
// usa una persona (8 min, S/ 700.00), sin perder la clave ni el valor tal como se guarda. Se edita
// uno a la vez, en su propia fila, y el valor nuevo se escribe en la unidad de la API.
import { Fragment, useEffect, useState } from 'react'

import { api } from '../../../api/cliente'
import type { ParametroAdmin } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { normalizarEntero } from '../comun/logica'
import {
  GRUPOS_PARAMETROS,
  normalizarBusqueda,
  ordenDeClave,
  posicionEnRango,
  presentar,
  UNIDAD_ESCRITA,
  valorCrudo,
  valorLegible,
  type Presentacion,
} from './catalogo'

type Fila = { p: ParametroAdmin; v: Presentacion; valor: number | null }

const idGrupo = (g: string) => `param-grupo-${normalizarBusqueda(g).replace(/[^a-z]+/g, '-')}`

function rangoLegible({ p, v }: Fila): string {
  const f = (n: number) => valorLegible(n, v.unidad, v.sufijo)
  if (p.minimo !== null && p.maximo !== null) return `De ${f(p.minimo)} a ${f(p.maximo)}`
  if (p.minimo !== null) return `Desde ${f(p.minimo)}`
  if (p.maximo !== null) return `Hasta ${f(p.maximo)}`
  return 'Sin límites'
}

export default function Parametros() {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/admin/parametros', { senal }), [vuelta])
  const [busqueda, setBusqueda] = useState('')
  const [editando, setEditando] = useState<string | null>(null)
  const [borrador, setBorrador] = useState('')
  const [error, setError] = useState('')
  const [porConfirmar, setPorConfirmar] = useState<{ fila: Fila; valor: number } | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const accion = useAccion()

  // Al abrir la edición, el cursor va directo al campo del valor nuevo.
  useEffect(() => {
    if (editando) document.getElementById(`param-${editando}`)?.focus()
  }, [editando])

  const filas: Fila[] =
    carga.estado === 'listo'
      ? carga.datos.items
          .map((p) => ({ p, v: presentar(p), valor: typeof p.valor === 'number' ? p.valor : null }))
          .sort((a, b) => ordenDeClave(a.p.clave) - ordenDeClave(b.p.clave) || a.p.clave.localeCompare(b.p.clave))
      : []
  const q = normalizarBusqueda(busqueda.trim())
  const visibles = q
    ? filas.filter(({ p, v }) => normalizarBusqueda(`${v.titulo} ${v.ayuda} ${p.clave} ${p.descripcion} ${v.grupo}`).includes(q))
    : filas
  const grupos = GRUPOS_PARAMETROS.map((g) => ({ grupo: g, filas: visibles.filter((f) => f.v.grupo === g) })).filter(
    (g) => g.filas.length > 0,
  )

  function abrir(clave: string) {
    setEditando(clave)
    setBorrador('')
    setError('')
    setHecho(null)
    accion.limpiar()
  }

  function pedirCambio(fila: Fila) {
    const valor = normalizarEntero(borrador, fila.p.minimo, fila.p.maximo)
    if (valor === null) {
      setError(`Escribe un número entero. ${rangoLegible(fila)}.`)
      return
    }
    setError('')
    setPorConfirmar({ fila, valor })
  }

  async function cambiar() {
    if (!porConfirmar) return
    const { fila, valor } = porConfirmar
    setPorConfirmar(null)
    const r = await accion.ejecutar(() =>
      api.put('/api/v1/admin/parametros/{clave}', { ruta: { clave: fila.p.clave }, cuerpo: { valor } }),
    )
    if (r.ok) {
      const nuevo = typeof r.valor.valor === 'number' ? valorLegible(r.valor.valor, fila.v.unidad, fila.v.sufijo) : String(r.valor.valor)
      setHecho(`"${fila.v.titulo}" ahora es ${nuevo}. Rige desde ahora.`)
      setEditando(null)
      setBorrador('')
      setVuelta((v) => v + 1)
    }
  }

  return (
    <>
      <Titulo texto="Parámetros">Parámetros</Titulo>
      <p className="meta">
        Valores con los que funciona el sistema. Un cambio rige en segundos para todas las sedes, sin reiniciar nada, y
        queda en la auditoría.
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
      {carga.estado === 'listo' && filas.length === 0 && (
        <Vacio titulo="No hay parámetros">
          <p>Si esperabas verlos, avisa a TI: el sistema debería traerlos de fábrica.</p>
        </Vacio>
      )}
      {filas.length > 0 && (
        <>
          <div className="barra-parametros-gestion">
            <div className="campo buscar-parametros-gestion">
              <label htmlFor="buscar-parametro">Buscar parámetro</label>
              <input
                id="buscar-parametro"
                type="search"
                value={busqueda}
                placeholder="Por ejemplo: apartado, Yape, reembolso"
                autoComplete="off"
                onChange={(e) => setBusqueda(e.target.value)}
              />
            </div>
            <nav aria-label="Grupos de parámetros" className="saltos-parametros-gestion">
              {grupos.map((g) => (
                <a key={g.grupo} href={`#${idGrupo(g.grupo)}`}>
                  {g.grupo} <span>{g.filas.length}</span>
                </a>
              ))}
            </nav>
          </div>

          {grupos.length === 0 && (
            <Vacio titulo={`Ningún parámetro coincide con "${busqueda.trim()}"`}>
              <button type="button" className="boton secundario" onClick={() => setBusqueda('')}>
                Ver todos
              </button>
            </Vacio>
          )}

          {grupos.map(({ grupo, filas: suyas }) => (
            <section key={grupo} id={idGrupo(grupo)} className="bloque-gestion grupo-parametros-gestion" aria-labelledby={`${idGrupo(grupo)}-t`}>
              <h2 id={`${idGrupo(grupo)}-t`}>{grupo}</h2>
              <div className="desplazable-gestion" tabIndex={0} role="region" aria-label={`Parámetros: ${grupo}`}>
                <table className="tabla-gestion tabla-parametros-gestion">
                  <thead>
                    <tr>
                      <th scope="col">Parámetro</th>
                      <th scope="col">Valor actual</th>
                      <th scope="col">Rango permitido</th>
                      <th scope="col">
                        <span className="solo-lectores">Acción</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {suyas.map((fila) => {
                      const { p, v, valor } = fila
                      const abierto = editando === p.clave
                      const crudo = valor !== null ? valorCrudo(valor, v.unidad) : null
                      const pos = valor !== null ? posicionEnRango(valor, p.minimo, p.maximo) : null
                      const previo = abierto ? normalizarEntero(borrador, p.minimo, p.maximo) : null
                      return (
                        <Fragment key={p.clave}>
                          <tr className={abierto ? 'fila-abierta-gestion' : undefined}>
                            <th scope="row">
                              <span className="titulo-parametro-gestion">{v.titulo}</span>
                              {v.ayuda && <span className="ayuda-parametro-gestion">{v.ayuda}</span>}
                              <span className="clave-parametro-gestion">
                                <code>{p.clave}</code>
                                {v.ref && <span> · {v.ref}</span>}
                              </span>
                            </th>
                            <td className="cifra-gestion">
                              <strong className="valor-parametro-gestion">
                                {valor !== null ? valorLegible(valor, v.unidad, v.sufijo) : String(p.valor)}
                              </strong>
                              {crudo && <span className="crudo-parametro-gestion">{crudo}</span>}
                            </td>
                            <td>
                              <span className="rango-parametro-gestion">{rangoLegible(fila)}</span>
                              {pos !== null && (
                                <span className="riel-parametro-gestion" aria-hidden="true">
                                  <span style={{ '--pos': pos } as React.CSSProperties} />
                                </span>
                              )}
                            </td>
                            <td className="acciones-celda-gestion">
                              <button
                                type="button"
                                className="boton secundario boton-chico-gestion"
                                aria-expanded={abierto}
                                aria-controls={abierto ? `editar-${p.clave}` : undefined}
                                aria-label={`${abierto ? 'Cerrar' : 'Editar'}, ${v.titulo}`}
                                disabled={accion.ocupado}
                                onClick={() => (abierto ? setEditando(null) : abrir(p.clave))}
                              >
                                {abierto ? 'Cerrar' : 'Editar'}
                              </button>
                            </td>
                          </tr>
                          {abierto && (
                            <tr className="edicion-parametro-gestion" id={`editar-${p.clave}`}>
                              <td colSpan={4}>
                                <form
                                  className="formulario-parametro-gestion"
                                  onSubmit={(e) => {
                                    e.preventDefault()
                                    pedirCambio(fila)
                                  }}
                                >
                                  <Campo
                                    id={`param-${p.clave}`}
                                    etiqueta={`Nuevo valor${UNIDAD_ESCRITA[v.unidad] ? ` (${UNIDAD_ESCRITA[v.unidad]})` : ''}`}
                                    modo="numeric"
                                    valor={borrador}
                                    error={error || undefined}
                                    ayuda={rangoLegible(fila)}
                                    alCambiar={(t) => {
                                      setBorrador(t)
                                      setError('')
                                    }}
                                  />
                                  <p className="previo-parametro-gestion" aria-live="polite">
                                    {previo !== null && valor !== null && previo !== valor
                                      ? `${valorLegible(valor, v.unidad, v.sufijo)} → ${valorLegible(previo, v.unidad, v.sufijo)}`
                                      : ''}
                                  </p>
                                  <div className="acciones-gestion">
                                    <button type="submit" className="boton" disabled={!borrador.trim() || accion.ocupado}>
                                      Guardar
                                    </button>
                                    <button type="button" className="boton secundario" onClick={() => setEditando(null)}>
                                      Cancelar
                                    </button>
                                  </div>
                                </form>
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
        </>
      )}
      <Confirmar
        abierto={porConfirmar !== null}
        titulo={porConfirmar ? `Cambiar "${porConfirmar.fila.v.titulo}"` : 'Cambiar el parámetro'}
        textoConfirmar="Cambiar"
        textoVolver="Volver"
        alCerrar={() => setPorConfirmar(null)}
        alConfirmar={() => void cambiar()}
      >
        {porConfirmar && (
          <>
            <p>
              De{' '}
              <strong>
                {porConfirmar.fila.valor !== null
                  ? valorLegible(porConfirmar.fila.valor, porConfirmar.fila.v.unidad, porConfirmar.fila.v.sufijo)
                  : String(porConfirmar.fila.p.valor)}
              </strong>{' '}
              a <strong>{valorLegible(porConfirmar.valor, porConfirmar.fila.v.unidad, porConfirmar.fila.v.sufijo)}</strong>
              {valorCrudo(porConfirmar.valor, porConfirmar.fila.v.unidad) && (
                <> ({valorCrudo(porConfirmar.valor, porConfirmar.fila.v.unidad)})</>
              )}
              .
            </p>
            {porConfirmar.fila.v.ayuda && <p>{porConfirmar.fila.v.ayuda}</p>}
            <p>Rige en segundos para todas las sedes y queda en la auditoría.</p>
          </>
        )}
      </Confirmar>
    </>
  )
}
