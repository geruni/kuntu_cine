// Pronóstico (E12 §3; RF-OPE-04; RNF-DAT-01; E07 §14; dudas 337, 340 y 342). Por semana de cine
// (jueves a miércoles): entradas y ocupación esperadas por función, dulcería por día, y las
// corridas del modelo con sus métricas. Pedir una corrida responde `202` con la corrida pendiente:
// la pantalla vuelve a pedir la lista hasta que pase a `completada` o `fallida`. Una corrida que no
// supera a la línea base se señala (E09 §15.3 paso 4).
import { useEffect, useRef, useState } from 'react'

import { api } from '../../../api/cliente'
import type { CorridaPronostico } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { semanaActual, semanaSiguiente, sumarDias } from '../panel/logica'
import { ESTADO_CORRIDA, porcentajeMetrica, porcentajeOcupacion, sondearCorrida, veredicto, type Sondeo } from './logica'

const sumarSemanas = (jueves: string, n: number) => sumarDias(jueves, n * 7)

export default function Pronostico() {
  const { cuenta } = useSesion()
  const [semana, setSemana] = useState(() => semanaSiguiente(new Date()).desde)
  // Operaciones (sede) ve la suya; gerencia elige o ve todas (duda 340 c).
  const [sedeId, setSedeId] = useState('')
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const [vueltaCorridas, setVueltaCorridas] = useState(0)

  const opcionesSemana = [-1, 0, 1, 2].map((n) => sumarSemanas(semanaActual(new Date()).desde, n))
  const conSede = Boolean(cuenta?.sede_id)

  return (
    <>
      <Titulo texto="Pronóstico">Pronóstico</Titulo>
      <p className="meta">
        Demanda esperada por el modelo para una semana de cine (de jueves a miércoles). Sirve para programar funciones,
        personal y compras de dulcería.
      </p>
      <section className="bloque-gestion" aria-labelledby="titulo-semana">
        <h2 id="titulo-semana">Semana</h2>
        <div className="rejilla-gestion">
          <div className="campo">
            <label htmlFor="pronostico-semana">Semana de cine</label>
            <select id="pronostico-semana" value={semana} onChange={(e) => setSemana(e.target.value)}>
              {opcionesSemana.map((j) => (
                <option key={j} value={j}>
                  Del {diaDeFecha(j)} al {diaDeFecha(sumarDias(j, 6))}
                  {j === semanaActual(new Date()).desde ? ' (en curso)' : j === semanaSiguiente(new Date()).desde ? ' (siguiente)' : ''}
                </option>
              ))}
            </select>
          </div>
          {!conSede && (
            <div className="campo">
              <label htmlFor="pronostico-sede">Sede</label>
              <select id="pronostico-sede" value={sedeId} onChange={(e) => setSedeId(e.target.value)}>
                <option value="">Todas las sedes</option>
                {sedes.carga.estado === 'listo' &&
                  sedes.carga.datos.items.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.nombre}
                    </option>
                  ))}
              </select>
            </div>
          )}
        </div>
      </section>
      <PorFuncion semana={semana} sedeId={sedeId} vuelta={vueltaCorridas} />
      <Dulceria semana={semana} sedeId={sedeId} vuelta={vueltaCorridas} />
      <Corridas semana={semana} alTerminar={() => setVueltaCorridas((v) => v + 1)} />
    </>
  )
}

function AvisoCorrida({ corrida }: { corrida: CorridaPronostico | null }) {
  if (!corrida) return null
  const sinSuperar = corrida.supera_linea_base === false
  return (
    <p className={sinSuperar ? 'alerta aviso-gestion' : 'meta'} role={sinSuperar ? 'note' : undefined}>
      Corrida del {diaYHora(corrida.ejecutada_en)}. {veredicto(corrida)}
    </p>
  )
}

function PorFuncion({ semana, sedeId, vuelta }: { semana: string; sedeId: string; vuelta: number }) {
  const { carga, reintentar } = useDatos(
    (senal) =>
      api.get('/api/v1/admin/pronosticos/funciones', {
        consulta: { semana_inicio: semana, sede_id: sedeId || undefined },
        senal,
      }),
    [semana, sedeId, vuelta],
  )
  return (
    <section className="bloque-gestion" aria-labelledby="titulo-por-funcion">
      <h2 id="titulo-por-funcion">Por función</h2>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando el pronóstico por función" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.corrida === null || carga.datos.items.length === 0 ? (
          <Vacio titulo="No hay pronóstico para esta semana">
            <p>
              Todavía no hay una corrida completada de esta semana (o no tiene funciones programadas). Puedes pedir una
              corrida abajo.
            </p>
          </Vacio>
        ) : (
          <>
            <AvisoCorrida corrida={carga.datos.corrida} />
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla del pronóstico por función">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Función</th>
                    <th scope="col">Capacidad</th>
                    <th scope="col">Entradas esperadas</th>
                    <th scope="col">Ocupación esperada</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.items.map((f) => (
                    <tr key={f.funcion_id}>
                      <th scope="row">
                        {f.pelicula_titulo}
                        <span className="meta"> · {diaYHora(f.inicia_en)}</span>
                      </th>
                      <td className="cifra-gestion">{f.capacidad}</td>
                      <td className="cifra-gestion">{f.entradas_esperadas}</td>
                      <td className="cifra-gestion">{porcentajeOcupacion(f.ocupacion_esperada)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ))}
    </section>
  )
}

function Dulceria({ semana, sedeId, vuelta }: { semana: string; sedeId: string; vuelta: number }) {
  const { carga, reintentar } = useDatos(
    (senal) =>
      api.get('/api/v1/admin/pronosticos/dulceria', {
        consulta: { semana_inicio: semana, sede_id: sedeId || undefined },
        senal,
      }),
    [semana, sedeId, vuelta],
  )
  return (
    <section className="bloque-gestion" aria-labelledby="titulo-dulceria">
      <h2 id="titulo-dulceria">Dulcería</h2>
      {carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando el pronóstico de dulcería" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <p>No hay pronóstico de dulcería para esta semana.</p>
        ) : (
          <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla del pronóstico de dulcería">
            <table className="tabla-gestion">
              <thead>
                <tr>
                  <th scope="col">Día</th>
                  <th scope="col">Producto</th>
                  <th scope="col">Unidades esperadas</th>
                </tr>
              </thead>
              <tbody>
                {carga.datos.items.map((d) => (
                  <tr key={`${d.sede_id}-${d.fecha}-${d.producto}`}>
                    <th scope="row">{diaDeFecha(d.fecha)}</th>
                    <td>{d.producto}</td>
                    <td className="cifra-gestion">{d.unidades_esperadas}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
    </section>
  )
}

function Corridas({ semana, alTerminar }: { semana: string; alTerminar: () => void }) {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/admin/pronosticos/corridas', { senal }), [vuelta])
  const accion = useAccion()
  const [enCurso, setEnCurso] = useState<CorridaPronostico | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const sondeo = useRef<Sondeo | null>(null)

  useEffect(() => () => sondeo.current?.cancelar(), [])

  async function pedir() {
    setAviso(null)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/pronosticos/corridas', { cuerpo: { semana_inicio: semana } }),
    )
    if (!r.ok) return
    const corrida = r.valor.corrida
    setEnCurso(corrida)
    sondeo.current?.cancelar()
    sondeo.current = sondearCorrida({
      id: corrida.id,
      pedir: async () => (await api.get('/api/v1/admin/pronosticos/corridas')).items,
      alCambiar: (c) => {
        if (c) setEnCurso(c)
      },
      alTerminar: (motivo) => {
        setAviso(
          motivo === 'final'
            ? 'La corrida terminó. Abajo ves su resultado.'
            : 'La corrida sigue en cálculo. Vuelve a esta pantalla en unos minutos para ver el resultado.',
        )
        setVuelta((v) => v + 1)
        alTerminar()
      },
    })
  }

  const calculando = enCurso !== null && enCurso.estado === 'pendiente'

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-corridas">
      <h2 id="titulo-corridas">Corridas del modelo</h2>
      <p className="meta">
        Cada lunes a las 03:00 se calcula la semana siguiente. Puedes pedir otra corrida de la semana elegida, por ejemplo
        después de programar funciones nuevas.
      </p>
      <div className="acciones-gestion">
        <button type="button" className="boton" disabled={accion.ocupado || calculando} onClick={() => void pedir()}>
          Calcular la semana del {diaDeFecha(semana)}
        </button>
      </div>
      <div role="status" aria-live="polite">
        {calculando && (
          <p className="alerta info calculando-gestion">
            Calculando la semana del {diaDeFecha(enCurso.semana_inicio)}… Suele tardar unos segundos; puedes seguir
            trabajando.
          </p>
        )}
        {enCurso && !calculando && (
          <p className={enCurso.estado === 'fallida' || enCurso.supera_linea_base === false ? 'alerta aviso-gestion' : 'alerta info'}>
            Corrida de la semana del {diaDeFecha(enCurso.semana_inicio)}: {ESTADO_CORRIDA[enCurso.estado] ?? enCurso.estado}.{' '}
            {veredicto(enCurso)}
          </p>
        )}
        {aviso && <p className="meta">{aviso}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      {carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando las corridas" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <p>Todavía no hay corridas.</p>
        ) : (
          <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de corridas">
            <table className="tabla-gestion">
              <thead>
                <tr>
                  <th scope="col">Semana</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Error del modelo (MAPE)</th>
                  <th scope="col">Error de la línea base</th>
                  <th scope="col">¿Supera la línea base?</th>
                </tr>
              </thead>
              <tbody>
                {carga.datos.items.map((c) => (
                  <tr key={c.id}>
                    <th scope="row">
                      {diaDeFecha(c.semana_inicio)}
                      <span className="meta"> · {diaYHora(c.ejecutada_en)}</span>
                    </th>
                    <td>
                      <span className="estado-gestion">{ESTADO_CORRIDA[c.estado] ?? c.estado}</span>
                    </td>
                    <td className="cifra-gestion">{porcentajeMetrica(c.metricas?.mape_modelo)}</td>
                    <td className="cifra-gestion">{porcentajeMetrica(c.metricas?.mape_linea_base)}</td>
                    <td>
                      {c.estado !== 'completada' ? (
                        '—'
                      ) : c.supera_linea_base === false ? (
                        <span className="estado-gestion atencion-gestion">No</span>
                      ) : (
                        <span className="estado-gestion vigente-gestion">Sí</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
    </section>
  )
}
