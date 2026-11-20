// Auditoría (E12 §3; RF-FIN-04; RF-ADM-03; E07 §14; duda 310). Consulta paginada con `cursor`, del
// registro más reciente al más antiguo, con filtros; y verificación de la cadena de hashes. Los
// `datos` de cada registro no traen datos personales (E09 §12): se muestran tal cual.
import { useEffect, useState, type FormEvent } from 'react'

import { api } from '../../../api/cliente'
import type { RegistroAuditoria, VerificacionAuditoria } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { consultaAuditoria, errorDeFiltros, FILTROS_VACIOS, type FiltrosAuditoria } from './logica'

type Filtros = FiltrosAuditoria
const VACIOS = FILTROS_VACIOS
const consulta = consultaAuditoria

type Estado =
  | { estado: 'cargando' }
  | { estado: 'error'; error: unknown }
  | { estado: 'listo'; items: RegistroAuditoria[]; cursor: string | null; masCargando: boolean; errorMas: unknown }

export default function Auditoria() {
  const [borrador, setBorrador] = useState<Filtros>(VACIOS)
  const [filtros, setFiltros] = useState<Filtros>(VACIOS)
  const [errorFiltros, setErrorFiltros] = useState<string | null>(null)
  const [vuelta, setVuelta] = useState(0)
  const [estado, setEstado] = useState<Estado>({ estado: 'cargando' })

  useEffect(() => {
    const control = new AbortController()
    api.get('/api/v1/admin/auditoria', { consulta: consulta(filtros), senal: control.signal }).then(
      (r) => setEstado({ estado: 'listo', items: r.items, cursor: r.cursor_siguiente, masCargando: false, errorMas: null }),
      (error: unknown) => {
        if (!control.signal.aborted) setEstado({ estado: 'error', error })
      },
    )
    return () => control.abort()
  }, [filtros, vuelta])

  async function mas() {
    if (estado.estado !== 'listo' || !estado.cursor) return
    setEstado({ ...estado, masCargando: true, errorMas: null })
    try {
      const r = await api.get('/api/v1/admin/auditoria', { consulta: consulta(filtros, estado.cursor) })
      setEstado({ estado: 'listo', items: [...estado.items, ...r.items], cursor: r.cursor_siguiente, masCargando: false, errorMas: null })
    } catch (error) {
      setEstado({ ...estado, masCargando: false, errorMas: error })
    }
  }

  function aplicar(e: FormEvent) {
    e.preventDefault()
    const error = errorDeFiltros(borrador)
    setErrorFiltros(error)
    if (error) return
    setEstado({ estado: 'cargando' })
    setFiltros({ ...borrador })
  }

  return (
    <>
      <Titulo texto="Auditoría">Auditoría</Titulo>
      <Verificacion />
      <form className="bloque-gestion" noValidate onSubmit={aplicar} aria-labelledby="titulo-filtros-auditoria">
        <h2 id="titulo-filtros-auditoria">Buscar registros</h2>
        <div className="rejilla-gestion">
          <Campo id="aud-entidad" etiqueta="Entidad" valor={borrador.entidad} alCambiar={(v) => setBorrador({ ...borrador, entidad: v })} ayuda="Por ejemplo: compra, reembolso, version_precios." />
          <Campo id="aud-accion" etiqueta="Acción" valor={borrador.accion} alCambiar={(v) => setBorrador({ ...borrador, accion: v })} ayuda="Por ejemplo: reembolso.creado." />
          <Campo id="aud-actor" etiqueta="Actor (id)" valor={borrador.actorId} alCambiar={(v) => setBorrador({ ...borrador, actorId: v })} />
          <Campo id="aud-desde" etiqueta="Desde" tipo="date" valor={borrador.desde} alCambiar={(v) => setBorrador({ ...borrador, desde: v })} />
          <Campo id="aud-hasta" etiqueta="Hasta" tipo="date" valor={borrador.hasta} alCambiar={(v) => setBorrador({ ...borrador, hasta: v })} />
        </div>
        {errorFiltros && (
          <p className="alerta error" role="alert">
            {errorFiltros}
          </p>
        )}
        <div className="acciones-gestion">
          <button type="submit" className="boton">
            Buscar
          </button>
          <button
            type="button"
            className="boton secundario"
            onClick={() => {
              setBorrador(VACIOS)
              setErrorFiltros(null)
              setEstado({ estado: 'cargando' })
              setFiltros(VACIOS)
              setVuelta((v) => v + 1)
            }}
          >
            Quitar filtros
          </button>
        </div>
      </form>

      {estado.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando los registros" />}
      {estado.estado === 'error' && (
        <ErrorConReintento
          error={estado.error}
          reintentar={() => {
            setEstado({ estado: 'cargando' })
            setVuelta((v) => v + 1)
          }}
        />
      )}
      {estado.estado === 'listo' &&
        (estado.items.length === 0 ? (
          <Vacio titulo="No hay registros">
            <p>Con estos filtros no hay registros. Quita algún filtro o amplía las fechas.</p>
          </Vacio>
        ) : (
          <section className="bloque-gestion" aria-labelledby="titulo-registros">
            <h2 id="titulo-registros">Registros, del más reciente</h2>
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de registros de auditoría">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">N.º</th>
                    <th scope="col">Cuándo</th>
                    <th scope="col">Acción</th>
                    <th scope="col">Entidad</th>
                    <th scope="col">Quién</th>
                    <th scope="col">Datos</th>
                  </tr>
                </thead>
                <tbody>
                  {estado.items.map((r) => (
                    <tr key={r.seq}>
                      <th scope="row" className="cifra-gestion">
                        {r.seq}
                      </th>
                      <td className="cifra-gestion">{diaYHora(r.ocurrido_en)}</td>
                      <td>{r.accion}</td>
                      <td>
                        {r.entidad}
                        {r.entidad_id && <span className="meta cifra-gestion"> · {r.entidad_id.slice(0, 8)}</span>}
                      </td>
                      <td>{r.actor_rol ?? 'sistema'}</td>
                      <td>
                        <details>
                          <summary>Ver</summary>
                          <pre className="datos-gestion">{JSON.stringify(r.datos, null, 2)}</pre>
                          <p className="meta texto-largo-gestion">Hash: {r.hash}</p>
                        </details>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="meta">{estado.items.length} registros cargados.</p>
            {estado.errorMas !== null && (
              <p className="alerta error" role="alert">
                {mensajeDeError(estado.errorMas)}
              </p>
            )}
            {estado.cursor && (
              <div>
                <button type="button" className="boton secundario" disabled={estado.masCargando} onClick={() => void mas()}>
                  {estado.masCargando ? 'Cargando…' : 'Cargar registros anteriores'}
                </button>
              </div>
            )}
          </section>
        ))}
    </>
  )
}

function Verificacion() {
  const accion = useAccion()
  const [resultado, setResultado] = useState<VerificacionAuditoria | null>(null)

  async function verificar() {
    setResultado(null)
    const r = await accion.ejecutar(() => api.get('/api/v1/admin/auditoria/verificacion'))
    if (r.ok) setResultado(r.valor)
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-verificacion">
      <h2 id="titulo-verificacion">Integridad de la cadena</h2>
      <p className="meta">
        Cada registro guarda el hash del anterior, y cada día se publica un ancla. Verificar recorre toda la cadena y la
        compara con las anclas.
      </p>
      <div className="acciones-gestion">
        <button type="button" className="boton secundario" disabled={accion.ocupado} onClick={() => void verificar()}>
          {accion.ocupado ? 'Verificando…' : 'Verificar la cadena'}
        </button>
      </div>
      <div role="status" aria-live="polite">
        {resultado?.integra === true && (
          <p className="alerta info">
            La cadena está íntegra: {resultado.registros} registros sin alteraciones.
            {resultado.ultimo_hash && <span className="texto-largo-gestion"> Último hash: {resultado.ultimo_hash}</span>}
          </p>
        )}
      </div>
      {resultado?.integra === false && (
        <p className="alerta error" role="alert">
          La cadena fue alterada a partir del registro N.º {resultado.primer_seq_alterado}. Avisa a TI y a finanzas: no
          borres ni cambies nada.
        </p>
      )}
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error)}
        </p>
      )}
    </section>
  )
}
