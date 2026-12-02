// Panel de gerencia (E12 §3; RF-GER-12; E07 §14; dudas 342 y 346 a 350). Siempre con un rango de
// fechas: por omisión, la semana de cine siguiente (la que tiene pronóstico). Ventas, medios y tipos
// van por fecha de venta; ocupación y pronóstico, por fecha de la función. Las gráficas son CSS
// propio con su tabla (la gráfica es decorativa para lectores de pantalla: la tabla tiene los datos).
import { useState, type FormEvent } from 'react'

import { api } from '../../../api/cliente'
import type { Panel as DatosPanel } from '../../../api/tipos'
import { useDatos } from '../../../componentes/datos'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import {
  anchoBarra,
  corridasSinSuperar,
  decimas,
  enSoles,
  errorDeRango,
  mayoresDiferencias,
  milesimas,
  nombreMedio,
  nombreTipoEntrada,
  ocupacionTotal,
  porcentaje,
  pronosticoPorDia,
  rellenarDias,
  semanaActual,
  semanaSiguiente,
  textoDecimas,
  totalesVentas,
} from './logica'

interface Filtro {
  desde: string
  hasta: string
  sedeId: string
}

export default function Panel() {
  const [inicial] = useState(() => semanaSiguiente(new Date()))
  const [borrador, setBorrador] = useState<Filtro>({ ...inicial, sedeId: '' })
  const [filtro, setFiltro] = useState<Filtro>({ ...inicial, sedeId: '' })
  const [errorFiltro, setErrorFiltro] = useState<string | null>(null)
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const { carga, reintentar } = useDatos(
    (senal) =>
      api.get('/api/v1/admin/panel', {
        consulta: { desde: filtro.desde, hasta: filtro.hasta, sede_id: filtro.sedeId || undefined },
        senal,
      }),
    [filtro.desde, filtro.hasta, filtro.sedeId],
  )

  function aplicar(f: Filtro) {
    const error = errorDeRango(f.desde, f.hasta)
    setErrorFiltro(error)
    if (!error) setFiltro(f)
  }

  function enviar(e: FormEvent) {
    e.preventDefault()
    aplicar(borrador)
  }

  function atajo(rango: { desde: string; hasta: string }) {
    const f = { ...borrador, ...rango }
    setBorrador(f)
    aplicar(f)
  }

  const nombreSede =
    filtro.sedeId && sedes.carga.estado === 'listo'
      ? (sedes.carga.datos.items.find((s) => s.id === filtro.sedeId)?.nombre ?? 'una sede')
      : 'todas las sedes'

  return (
    <>
      <Titulo texto="Panel">Panel</Titulo>
      <form className="bloque-gestion filtros-panel-gestion" noValidate onSubmit={enviar} aria-labelledby="titulo-filtros-panel">
        <h2 id="titulo-filtros-panel">Periodo</h2>
        <div className="chips envuelve" role="group" aria-label="Periodos rápidos">
          <button type="button" className="chip" aria-pressed={filtro.desde === inicial.desde && filtro.hasta === inicial.hasta} onClick={() => atajo(semanaSiguiente(new Date()))}>
            Semana de cine siguiente
          </button>
          <button
            type="button"
            className="chip"
            aria-pressed={filtro.desde === semanaActual(new Date()).desde && filtro.hasta === semanaActual(new Date()).hasta}
            onClick={() => atajo(semanaActual(new Date()))}
          >
            Semana en curso
          </button>
        </div>
        <div className="rejilla-gestion">
          <Campo id="panel-desde" etiqueta="Desde" tipo="date" valor={borrador.desde} alCambiar={(v) => setBorrador({ ...borrador, desde: v })} />
          <Campo id="panel-hasta" etiqueta="Hasta" tipo="date" valor={borrador.hasta} alCambiar={(v) => setBorrador({ ...borrador, hasta: v })} />
          <div className="campo">
            <label htmlFor="panel-sede">Sede</label>
            <select id="panel-sede" value={borrador.sedeId} onChange={(e) => setBorrador({ ...borrador, sedeId: e.target.value })}>
              <option value="">Todas las sedes</option>
              {sedes.carga.estado === 'listo' &&
                sedes.carga.datos.items.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.nombre}
                  </option>
                ))}
            </select>
          </div>
        </div>
        {errorFiltro && (
          <p className="alerta error" role="alert">
            {errorFiltro}
          </p>
        )}
        <div className="acciones-gestion">
          <button type="submit" className="boton">
            Ver el panel
          </button>
          <span className="meta">
            Ventas por fecha de compra; ocupación y pronóstico por fecha de la función. Fechas en hora de Lima.
          </span>
        </div>
      </form>

      <p className="meta" role="status" aria-live="polite">
        Del {diaDeFecha(filtro.desde)} al {diaDeFecha(filtro.hasta)}, {nombreSede}.
      </p>
      {carga.estado === 'cargando' && <Esqueleto filas={3} etiqueta="Cargando el panel" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && <Contenido datos={carga.datos} desde={filtro.desde} hasta={filtro.hasta} />}
    </>
  )
}

function Contenido({ datos, desde, hasta }: { datos: DatosPanel; desde: string; hasta: string }) {
  return (
    <div className="rejilla-panel-gestion">
      <Ventas datos={datos} desde={desde} hasta={hasta} />
      <Ocupacion sedes={datos.ocupacion_por_sede} />
      <Reparto
        id="medios"
        titulo="Medios de pago"
        filas={datos.por_medio_de_pago.map((m) => ({ clave: m.medio, nombre: nombreMedio(m.medio), cantidad: m.compras, total: m.total }))}
        unidad="compras"
      />
      <Reparto
        id="tipos"
        titulo="Tipos de entrada"
        filas={datos.por_tipo_entrada.map((t) => ({
          clave: t.tipo_entrada,
          nombre: nombreTipoEntrada(t.tipo_entrada),
          cantidad: t.entradas,
          total: t.total,
        }))}
        unidad="entradas"
      />
      <PronosticoVsReal parte={datos.pronostico_vs_real} />
    </div>
  )
}

function Ventas({ datos, desde, hasta }: { datos: DatosPanel; desde: string; hasta: string }) {
  const dias = rellenarDias(datos.ventas_por_dia, desde, hasta)
  const total = totalesVentas(dias)
  const mayor = Math.max(0, ...dias.map((d) => d.centimos))
  const mejor = dias.find((d) => d.centimos === mayor && mayor > 0)
  return (
    <section className="bloque-gestion ancho-panel-gestion" aria-labelledby="titulo-ventas">
      <h2 id="titulo-ventas">Ventas por día</h2>
      <dl className="resumen-gestion">
        <div>
          <dt>Total vendido</dt>
          <dd>{enSoles(total.centimos)}</dd>
        </div>
        <div>
          <dt>Compras</dt>
          <dd>{total.compras}</dd>
        </div>
        <div>
          <dt>Entradas</dt>
          <dd>{total.entradas}</dd>
        </div>
        <div>
          <dt>Mejor día</dt>
          <dd>{mejor ? `${diaDeFecha(mejor.fecha)} · ${enSoles(mejor.centimos)}` : 'Sin ventas'}</dd>
        </div>
      </dl>
      {total.compras === 0 ? (
        <Vacio titulo="Sin ventas en estas fechas">
          <p>Prueba con la semana en curso o un periodo anterior.</p>
        </Vacio>
      ) : (
        <>
          <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Gráfica de ventas por día; las cifras están en «Ver las ventas día por día»">
            <div className="columnas-panel-gestion" aria-hidden="true" style={{ minWidth: `${dias.length * 1.75}rem` }}>
              {dias.map((d) => (
                <div key={d.fecha} className="columna-panel-gestion" title={`${diaDeFecha(d.fecha)}: ${enSoles(d.centimos)}`}>
                  <span className="valor-columna-panel-gestion" style={{ height: `${anchoBarra(d.centimos, mayor)}%` }} />
                  <span className="dia-columna-panel-gestion">{d.fecha.slice(8)}</span>
                </div>
              ))}
            </div>
          </div>
          <details className="tabla-plegable-gestion">
            <summary>Ver las ventas día por día</summary>
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de ventas por día">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Día</th>
                    <th scope="col">Compras</th>
                    <th scope="col">Entradas</th>
                    <th scope="col">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {dias.map((d) => (
                    <tr key={d.fecha}>
                      <th scope="row">{diaDeFecha(d.fecha)}</th>
                      <td className="cifra-gestion">{d.compras}</td>
                      <td className="cifra-gestion">{d.entradas}</td>
                      <td className="cifra-gestion">{enSoles(d.centimos)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </section>
  )
}

function Ocupacion({ sedes }: { sedes: DatosPanel['ocupacion_por_sede'] }) {
  const total = ocupacionTotal(sedes)
  return (
    <section className="bloque-gestion" aria-labelledby="titulo-ocupacion">
      <h2 id="titulo-ocupacion">Ocupación por sede</h2>
      {sedes.length === 0 ? (
        <p>No hay funciones en estas fechas.</p>
      ) : (
        <>
          <p className="meta">
            Asientos vendidos sobre la capacidad de las funciones no canceladas (sin contar apartados). En total:{' '}
            <strong>{porcentaje(total.fraccion)}</strong> ({total.vendidas} de {total.capacidad}).
          </p>
          <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de ocupación por sede">
          <table className="tabla-gestion tabla-barras-gestion">
            <thead>
              <tr>
                <th scope="col">Sede</th>
                <th scope="col">Ocupación</th>
                <th scope="col">Vendidas / capacidad</th>
              </tr>
            </thead>
            <tbody>
              {sedes.map((s) => (
                <tr key={s.sede_id}>
                  <th scope="row">{s.sede_codigo}</th>
                  <td>
                    <Barra ancho={Math.min(100, Math.round(milesimas(s.ocupacion) / 10))} texto={porcentaje(s.ocupacion)} />
                  </td>
                  <td className="cifra-gestion">
                    {s.vendidas} / {s.capacidad}
                    <span className="meta"> · {s.funciones} funciones</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </>
      )}
    </section>
  )
}

function Reparto({
  id,
  titulo,
  filas,
  unidad,
}: {
  id: string
  titulo: string
  filas: { clave: string; nombre: string; cantidad: number; total: string }[]
  unidad: string
}) {
  const mayor = Math.max(0, ...filas.map((f) => f.cantidad))
  return (
    <section className="bloque-gestion" aria-labelledby={`titulo-${id}`}>
      <h2 id={`titulo-${id}`}>{titulo}</h2>
      {filas.length === 0 ? (
        <p>Sin ventas en estas fechas.</p>
      ) : (
        <div className="desplazable-gestion" tabIndex={0} role="region" aria-label={`Tabla de ${titulo.toLowerCase()}`}>
        <table className="tabla-gestion tabla-barras-gestion">
          <thead>
            <tr>
              <th scope="col">{titulo.split(' ')[0]}</th>
              <th scope="col">{unidad.charAt(0).toUpperCase() + unidad.slice(1)}</th>
              <th scope="col">Total</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.clave}>
                <th scope="row">{f.nombre}</th>
                <td>
                  <Barra ancho={anchoBarra(f.cantidad, mayor)} texto={String(f.cantidad)} />
                </td>
                <td className="cifra-gestion">{soles(f.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </section>
  )
}

function PronosticoVsReal({ parte }: { parte: DatosPanel['pronostico_vs_real'] }) {
  const dias = pronosticoPorDia(parte.items)
  const sinSuperar = corridasSinSuperar(parte.corridas)
  const mayor = Math.max(0, ...dias.flatMap((d) => [d.esperadasDecimas, d.vendidas * 10]))
  return (
    <section className="bloque-gestion ancho-panel-gestion" aria-labelledby="titulo-pronostico-real">
      <h2 id="titulo-pronostico-real">Pronóstico frente a lo vendido</h2>
      {sinSuperar.length > 0 && (
        <p className="alerta aviso-gestion" role="note">
          {sinSuperar.length === 1 ? 'La corrida' : 'Las corridas'} de{' '}
          {sinSuperar.map((c) => `la semana del ${diaDeFecha(c.semana_inicio)}`).join(', ')}{' '}
          {sinSuperar.length === 1 ? 'no supera' : 'no superan'} a la línea base (el promedio de las 4 semanas anteriores).
          Tómalas con cuidado: los precios no las usan.
        </p>
      )}
      {dias.length === 0 ? (
        <Vacio titulo="No hay pronóstico para estas fechas">
          <p>
            El modelo pronostica la semana de cine siguiente (de jueves a miércoles); para días pasados no hay pronóstico
            salvo que se haya pedido una corrida de esa semana. Elige "Semana de cine siguiente".
          </p>
        </Vacio>
      ) : (
        <>
          <p className="meta">Entradas esperadas por el modelo y entradas vendidas, por día de la función.</p>
          <div className="leyenda-panel-gestion" aria-hidden="true">
            <span className="muestra-esperadas-gestion">Esperadas</span>
            <span className="muestra-vendidas-gestion">Vendidas</span>
          </div>
          <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de pronóstico frente a lo vendido">
            <table className="tabla-gestion tabla-barras-gestion">
              <thead>
                <tr>
                  <th scope="col">Día</th>
                  <th scope="col">Funciones</th>
                  <th scope="col">Esperadas</th>
                  <th scope="col">Vendidas</th>
                  <th scope="col">Diferencia</th>
                </tr>
              </thead>
              <tbody>
                {dias.map((d) => (
                  <tr key={d.fecha}>
                    <th scope="row">{diaDeFecha(d.fecha)}</th>
                    <td className="cifra-gestion">{d.funciones}</td>
                    <td>
                      <Barra ancho={anchoBarra(d.esperadasDecimas, mayor)} texto={textoDecimas(d.esperadasDecimas)} clase="esperadas" />
                    </td>
                    <td>
                      <Barra ancho={anchoBarra(d.vendidas * 10, mayor)} texto={String(d.vendidas)} clase="vendidas" />
                    </td>
                    <td className="cifra-gestion">{textoDecimas(d.vendidas * 10 - d.esperadasDecimas, { signo: true })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="tabla-plegable-gestion">
            <summary>Funciones con la mayor diferencia</summary>
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Funciones con la mayor diferencia">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Función</th>
                    <th scope="col">Sede</th>
                    <th scope="col">Esperadas</th>
                    <th scope="col">Vendidas</th>
                    <th scope="col">Diferencia</th>
                  </tr>
                </thead>
                <tbody>
                  {mayoresDiferencias(parte.items).map((f) => (
                    <tr key={f.funcion_id}>
                      <th scope="row">
                        {f.pelicula_titulo}
                        <span className="meta"> · {diaYHora(f.inicia_en)}</span>
                        {f.supera_linea_base === false && <span className="meta"> · sin superar la línea base</span>}
                      </th>
                      <td>{f.sede_codigo}</td>
                      <td className="cifra-gestion">{f.entradas_esperadas}</td>
                      <td className="cifra-gestion">{f.entradas_vendidas}</td>
                      <td className="cifra-gestion">{textoDecimas(decimas(f.diferencia), { signo: true })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </section>
  )
}

/** Barra horizontal con su cifra: la cifra es el dato; la barra, solo apoyo visual. */
function Barra({ ancho, texto, clase }: { ancho: number; texto: string; clase?: 'esperadas' | 'vendidas' }) {
  return (
    <span className="barra-panel-gestion">
      <span className="riel-panel-gestion" aria-hidden="true">
        <span className={`relleno-panel-gestion${clase ? ` ${clase}-panel-gestion` : ''}`} style={{ width: `${ancho}%` }} />
      </span>
      <span className="cifra-gestion">{texto}</span>
    </span>
  )
}
