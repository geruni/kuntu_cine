// Conciliación (E12 §3; RF-FIN-01; E07 §14; duda 306). Diferencias entre la pasarela y el sistema:
// verlas, resolverlas con una nota y ejecutar la conciliación de un día. Una diferencia con compra
// lleva a "Reembolsos manuales" con la compra ya elegida.
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { Diferencia } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora, fechaLima, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { AreaTexto, Campo } from '../comun/Campo'
import { ayerLima, TIPO_DIFERENCIA } from './logica'

type Filtro = 'abierta' | 'resuelta' | 'todas'

export default function Conciliacion() {
  const [filtro, setFiltro] = useState<Filtro>('abierta')
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos(
    (senal) =>
      api.get('/api/v1/admin/conciliacion/diferencias', {
        consulta: filtro === 'todas' ? {} : { estado: filtro },
        senal,
      }),
    [filtro, vuelta],
  )
  const [hecho, setHecho] = useState<string | null>(null)
  const [elegida, setElegida] = useState<string | null>(null)

  return (
    <>
      <Titulo texto="Conciliación">Conciliación</Titulo>
      <p className="meta">
        Cada día a las 03:00 se compara lo que cobró y devolvió la pasarela con lo que registró el sistema. Lo que no
        cuadra aparece aquí hasta que alguien de finanzas lo resuelva.
      </p>
      <Ejecutar
        alTerminar={(texto) => {
          setHecho(texto)
          setVuelta((v) => v + 1)
        }}
      />
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      <div className="chips envuelve" role="group" aria-label="Qué diferencias ver">
        {(
          [
            ['abierta', 'Abiertas'],
            ['resuelta', 'Resueltas'],
            ['todas', 'Todas'],
          ] as const
        ).map(([valor, texto]) => (
          <button key={valor} type="button" className="chip" aria-pressed={filtro === valor} onClick={() => setFiltro(valor)}>
            {texto}
          </button>
        ))}
      </div>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las diferencias" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <Vacio titulo={filtro === 'abierta' ? 'No hay diferencias abiertas' : 'No hay diferencias'}>
            <p>Todo lo que cobró la pasarela cuadra con el sistema. Puedes conciliar otro día arriba.</p>
          </Vacio>
        ) : (
          <section className="bloque-gestion" aria-labelledby="titulo-diferencias">
            <h2 id="titulo-diferencias">Diferencias</h2>
            {carga.datos.items.length >= 500 && (
              <p className="meta">Se muestran las 500 más recientes.</p>
            )}
            <ul className="tarjetas-gestion">
              {carga.datos.items.map((d) => (
                <FilaDiferencia
                  key={d.id}
                  diferencia={d}
                  abierta={elegida === d.id}
                  alAbrir={() => setElegida(elegida === d.id ? null : d.id)}
                  alResolver={() => {
                    setElegida(null)
                    setHecho('Marcaste la diferencia como resuelta.')
                    setVuelta((v) => v + 1)
                  }}
                />
              ))}
            </ul>
          </section>
        ))}
    </>
  )
}

function Ejecutar({ alTerminar }: { alTerminar: (texto: string) => void }) {
  const [fecha, setFecha] = useState(() => ayerLima(new Date()))
  const [error, setError] = useState<string | null>(null)
  const accion = useAccion()

  async function ejecutar(e: FormEvent) {
    e.preventDefault()
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return setError('Elige el día que quieres conciliar.')
    if (fecha > fechaLima(new Date())) return setError('No se puede conciliar un día que aún no llega.')
    setError(null)
    const r = await accion.ejecutar(() => api.post('/api/v1/admin/conciliacion/ejecuciones', { cuerpo: { fecha } }))
    if (r.ok) {
      const x = r.valor
      alTerminar(
        `Conciliaste el ${diaDeFecha(x.fecha)}: ${x.cargos} cobros y ${x.reembolsos} reembolsos revisados; ${
          x.diferencias_nuevas === 0 ? 'ninguna diferencia nueva' : x.diferencias_nuevas === 1 ? '1 diferencia nueva' : `${x.diferencias_nuevas} diferencias nuevas`
        }.`,
      )
    }
  }

  return (
    <form className="bloque-gestion" noValidate onSubmit={(e) => void ejecutar(e)} aria-labelledby="titulo-ejecutar">
      <h2 id="titulo-ejecutar">Conciliar un día</h2>
      <div className="acciones-gestion alinear-abajo-gestion">
        <Campo id="conciliar-fecha" etiqueta="Día" tipo="date" valor={fecha} alCambiar={setFecha} error={error ?? undefined} />
        <button type="submit" className="boton" disabled={accion.ocupado}>
          {accion.ocupado ? 'Consultando la pasarela…' : 'Conciliar'}
        </button>
      </div>
      <p className="meta">Repetirlo no duplica nada: solo agrega lo que no se había detectado.</p>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'conciliar' })}
        </p>
      )}
    </form>
  )
}

function FilaDiferencia({
  diferencia: d,
  abierta,
  alAbrir,
  alResolver,
}: {
  diferencia: Diferencia
  abierta: boolean
  alAbrir: () => void
  alResolver: () => void
}) {
  const [nota, setNota] = useState('')
  const [error, setError] = useState<string | null>(null)
  const accion = useAccion()

  async function resolver(e: FormEvent) {
    e.preventDefault()
    if (!nota.trim()) return setError('Escribe qué se hizo para resolverla.')
    setError(null)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/conciliacion/diferencias/{diferencia_id}/resolucion', {
        ruta: { diferencia_id: d.id },
        cuerpo: { resolucion: nota.trim() },
      }),
    )
    if (r.ok) alResolver()
  }

  return (
    <li className="tarjeta-gestion">
      <div className="cabeza-tarjeta-gestion">
        <strong>{TIPO_DIFERENCIA[d.tipo] ?? d.tipo}</strong>
        <span className={d.estado === 'abierta' ? 'estado-gestion atencion-gestion' : 'estado-gestion'}>
          {d.estado === 'abierta' ? 'Abierta' : 'Resuelta'}
        </span>
      </div>
      <dl className="resumen-gestion">
        <div>
          <dt>Detectada</dt>
          <dd>{diaYHora(d.detectada_en)}</dd>
        </div>
        <div>
          <dt>En la pasarela</dt>
          <dd>{d.monto_pasarela ? soles(d.monto_pasarela) : '—'}</dd>
        </div>
        <div>
          <dt>En el sistema</dt>
          <dd>{d.monto_sistema ? soles(d.monto_sistema) : '—'}</dd>
        </div>
        <div>
          <dt>Referencia</dt>
          <dd className="texto-largo-gestion">
            {d.pasarela} · {d.referencia_pasarela ?? 'sin referencia'}
          </dd>
        </div>
      </dl>
      {d.resolucion && (
        <p>
          <strong>Resolución{d.resuelta_en ? ` (${diaYHora(d.resuelta_en)})` : ''}:</strong> {d.resolucion}
        </p>
      )}
      <div className="acciones-gestion">
        {d.compra_id && (
          <Link className="boton-enlace" to={`/gestion/reembolsos?compra=${encodeURIComponent(d.compra_id)}`}>
            Reembolsar esta compra
          </Link>
        )}
        {d.estado === 'abierta' && (
          <button type="button" className="boton secundario" aria-expanded={abierta} onClick={alAbrir}>
            {abierta ? 'Cancelar' : 'Resolver'}
          </button>
        )}
      </div>
      {abierta && (
        <form className="formulario-gestion" noValidate onSubmit={(e) => void resolver(e)}>
          <AreaTexto
            id={`resolucion-${d.id}`}
            etiqueta="Cómo se resolvió"
            valor={nota}
            alCambiar={setNota}
            error={error ?? undefined}
            maximo={1000}
            ayuda="Por ejemplo: se reembolsó a mano, la pasarela corrigió el monto. No escribas datos de tarjetas."
          />
          {accion.error !== null && (
            <p className="alerta error" role="alert">
              {mensajeDeError(accion.error, { accion: 'conciliar' })}
            </p>
          )}
          <div className="acciones-gestion">
            <button type="submit" className="boton" disabled={accion.ocupado}>
              Marcar como resuelta
            </button>
          </div>
        </form>
      )}
    </li>
  )
}
