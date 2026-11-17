// Editor de una versión de precios (E12 §3; E07 §13.1, §13.2; E09 §2.5, §2.6; RF-GER-01 a 08).
// Precios base por sede, formato y clase; reglas con sus condiciones; tope de descuento. Se guarda la
// versión completa de una vez (`PUT`, T-043), se simula sobre lo guardado y se publica con
// confirmación. Si es un cambio grande, el servidor responde `202 REQUIERE_APROBACION`: la pantalla
// lo dice solo después de la respuesta (duda 293).
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { api } from '../../../api/cliente'
import type { Sede, SimulacionPrecios, VersionPrecios } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo, Casillas } from '../comun/Campo'
import { aLocalLima, desdeLocalLima, erroresDeVersion, ESTADO_VERSION, etiquetaCon, textoEstado } from '../comun/logica'
import {
  armarPedido,
  CLASES,
  conNombresDeSede,
  DIAS,
  editable,
  esPendiente,
  formDesdeVersion,
  FORMATOS,
  hayCambios,
  nombreClase,
  proximoJueves,
  publicable,
  reglaNueva,
  textoPorcentaje,
  type FormRegla,
  type FormVersion,
} from './logica'

export default function EditorVersion() {
  const { id = '' } = useParams()
  const { carga, reintentar } = useDatos(
    async (senal) => {
      const [version, sedes] = await Promise.all([
        api.get('/api/v1/admin/versiones-precios/{version_id}', { ruta: { version_id: id }, senal }),
        api.get('/api/v1/sedes', { senal }),
      ])
      return { version, sedes: sedes.items }
    },
    [id],
  )
  return (
    <>
      <p className="no-imprimir">
        <Link to="/gestion/precios">Volver a las versiones</Link>
      </p>
      {carga.estado === 'cargando' && (
        <>
          <Titulo texto="Versión de precios">Versión de precios</Titulo>
          <Esqueleto filas={3} etiqueta="Cargando la versión" />
        </>
      )}
      {carga.estado === 'error' && (
        <>
          <Titulo texto="Versión de precios">Versión de precios</Titulo>
          <ErrorConReintento error={carga.error} reintentar={reintentar} />
        </>
      )}
      {carga.estado === 'listo' && <Editor key={id} inicial={carga.datos.version} sedes={carga.datos.sedes} />}
    </>
  )
}

type Aviso = { tipo: 'pendiente' | 'publicada' | 'guardada'; texto: string } | null

function Editor({ inicial, sedes }: { inicial: VersionPrecios; sedes: Sede[] }) {
  const nombres = new Map(sedes.map((s) => [s.id, s.nombre]))
  const nombreSede = (sedeId: string) => nombres.get(sedeId) ?? 'Sede sin nombre'
  const [version, setVersion] = useState(inicial)
  const [guardado, setGuardado] = useState<FormVersion>(() => formDesdeVersion(inicial, nombreSede))
  const [form, setForm] = useState<FormVersion>(guardado)
  const [erroresLocales, setErroresLocales] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<Aviso>(null)
  const [publicando, setPublicando] = useState(false)
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [errorFechas, setErrorFechas] = useState<string | null>(null)
  const guardar = useAccion()
  const publicar = useAccion()

  const puedeEditar = editable(version.estado)
  const cambios = hayCambios(form, guardado)
  const delServidor = erroresDeVersion(guardar.error ?? publicar.error)
  const errores = { ...delServidor.porCampo, ...erroresLocales }
  const ocupado = guardar.ocupado || publicar.ocupado

  function cambiar(f: (actual: FormVersion) => FormVersion) {
    setForm((actual) => f(actual))
    setAviso(null)
  }

  async function alGuardar() {
    const pedido = armarPedido(form)
    if (!pedido.ok) {
      setErroresLocales(pedido.errores)
      return
    }
    setErroresLocales({})
    setAviso(null)
    const r = await guardar.ejecutar(() =>
      api.put('/api/v1/admin/versiones-precios/{version_id}', {
        ruta: { version_id: version.id },
        cuerpo: { ...pedido.cuerpo, id: version.id },
      }),
    )
    if (r.ok) {
      const nuevo = formDesdeVersion(r.valor, nombreSede)
      setVersion(r.valor)
      setGuardado(nuevo)
      setForm(nuevo)
      setAviso({ tipo: 'guardada', texto: 'Cambios guardados.' })
    }
  }

  function abrirPublicar() {
    // Lo propuesto: desde este instante, con segundos (rige ya). Se puede cambiar en el diálogo.
    setDesde(aLocalLima(new Date(), { segundos: true }))
    setHasta('')
    setErrorFechas(null)
    publicar.limpiar()
    setPublicando(true)
  }

  async function alPublicar() {
    const vigenteDesde = desdeLocalLima(desde)
    const vigenteHasta = hasta ? desdeLocalLima(hasta) : null
    if (!vigenteDesde || (hasta && !vigenteHasta)) {
      setErrorFechas('Escribe la fecha y la hora completas.')
      return
    }
    // El diálogo se cierra antes de la respuesta: nada de lo que se ve ahora parece un resultado.
    setPublicando(false)
    setAviso(null)
    const r = await publicar.ejecutar(() =>
      api.post('/api/v1/admin/versiones-precios/{version_id}/publicacion', {
        ruta: { version_id: version.id },
        cuerpo: { vigente_desde: vigenteDesde, vigente_hasta: vigenteHasta },
      }),
    )
    if (!r.ok) return
    if (esPendiente(r.valor)) {
      setAviso({
        tipo: 'pendiente',
        texto: `La versión ${version.numero} quedó pendiente de aprobación: es un cambio grande y requiere aprobación de otro gerente antes de regir. La verá en Aprobaciones.`,
      })
      setVersion({ ...version, estado: 'pendiente_aprobacion', vigente_desde: vigenteDesde, vigente_hasta: vigenteHasta })
    } else {
      setVersion(r.valor)
      setAviso({
        tipo: 'publicada',
        texto: `La versión ${r.valor.numero} quedó publicada: rige desde el ${diaYHora(r.valor.vigente_desde ?? vigenteDesde)}`,
      })
    }
  }

  return (
    <>
      <Titulo texto={`Versión ${version.numero} de precios`}>Versión {version.numero} de precios</Titulo>
      <p className="acciones-gestion">
        <span className="estado-gestion">{textoEstado(ESTADO_VERSION, version.estado)}</span>
        {version.vigente_desde && (
          <span className="meta">
            Rige desde {diaYHora(version.vigente_desde)}
            {version.vigente_hasta ? ` hasta ${diaYHora(version.vigente_hasta)}` : ''}
          </span>
        )}
      </p>
      {!puedeEditar && (
        <p className="alerta info">
          Esta versión ya no se edita. Para cambiar precios, crea un borrador basado en ella desde{' '}
          <Link to="/gestion/precios">las versiones</Link>.
        </p>
      )}

      <div role="status" aria-live="polite">
        {publicar.ocupado && <p className="alerta info">Publicando…</p>}
        {guardar.ocupado && <p className="alerta info">Guardando…</p>}
        {aviso && (
          <p className={aviso.tipo === 'pendiente' ? 'alerta aviso-gestion' : 'alerta info'}>
            {aviso.texto}
            {aviso.tipo === 'pendiente' && (
              <>
                {' '}
                <Link to="/gestion/aprobaciones">Ir a Aprobaciones</Link>
              </>
            )}
          </p>
        )}
      </div>
      {(guardar.error !== null || publicar.error !== null) && (
        <div className="alerta error" role="alert">
          <p>
            {mensajeDeError(guardar.error ?? publicar.error, {
              accion: guardar.error !== null ? 'guardar_version' : 'publicar_version',
            })}
          </p>
          {delServidor.generales.length > 0 && (
            <ul>
              {[...new Set(delServidor.generales)].map((g) => (
                <li key={g}>{g}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {Object.keys(erroresLocales).length > 0 && (
        <p className="alerta error" role="alert">
          Hay {Object.keys(erroresLocales).length === 1 ? 'un dato' : `${Object.keys(erroresLocales).length} datos`} por
          corregir. No se guardó nada. Revisa los campos marcados.
        </p>
      )}

      <section className="bloque-gestion" aria-labelledby="titulo-generales">
        <h2 id="titulo-generales">Datos de la versión</h2>
        <div className="rejilla-gestion">
          <Campo
            id="nota"
            etiqueta="Nota"
            valor={form.nota}
            maximo={500}
            deshabilitado={!puedeEditar}
            alCambiar={(v) => cambiar((f) => ({ ...f, nota: v }))}
          />
          <Campo
            id="tope"
            etiqueta="Tope de descuento (%)"
            valor={form.tope_descuento_pct}
            modo="decimal"
            deshabilitado={!puedeEditar}
            error={errores.tope_descuento_pct}
            ayuda="Ninguna combinación de reglas baja el precio más que esto."
            alCambiar={(v) => cambiar((f) => ({ ...f, tope_descuento_pct: v }))}
          />
        </div>
      </section>

      <section className="bloque-gestion" aria-labelledby="titulo-base">
        <h2 id="titulo-base">Precios base</h2>
        <p className="meta">
          Precio adulto por sede, formato y clase de asiento, con el piso y el techo que ninguna regla puede pasar. Montos
          en soles, múltiplos de 0.50.
        </p>
        <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de precios base">
          <table className="tabla-gestion">
            <thead>
              <tr>
                <th scope="col">Sede</th>
                <th scope="col">Formato</th>
                <th scope="col">Clase</th>
                <th scope="col">Monto (S/)</th>
                <th scope="col">Piso (S/)</th>
                <th scope="col">Techo (S/)</th>
              </tr>
            </thead>
            <tbody>
              {form.precios.map((p, i) => {
                const contexto = `${nombreSede(p.sede_id)} ${p.formato} ${nombreClase(p.clase_precio)}`
                return (
                  <tr key={`${p.sede_id}-${p.formato}-${p.clase_precio}`}>
                    <th scope="row">{nombreSede(p.sede_id)}</th>
                    <td>{p.formato}</td>
                    <td>{nombreClase(p.clase_precio)}</td>
                    {(['monto', 'piso', 'techo'] as const).map((campo) => (
                      <td key={campo}>
                        <Campo
                          id={`precio-${i}-${campo}`}
                          etiqueta={etiquetaCon(campo === 'monto' ? 'Monto' : campo === 'piso' ? 'Piso' : 'Techo', contexto)}
                          oculta
                          enTabla
                          modo="decimal"
                          valor={p[campo]}
                          deshabilitado={!puedeEditar}
                          error={errores[`precios_base[${i}].${campo}`] ?? (campo === 'monto' ? errores[`precios_base[${i}]`] : undefined)}
                          alCambiar={(v) =>
                            cambiar((f) => ({
                              ...f,
                              precios: f.precios.map((x, j) => (j === i ? { ...x, [campo]: v } : x)),
                            }))
                          }
                        />
                      </td>
                    ))}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bloque-gestion" aria-labelledby="titulo-reglas">
        <h2 id="titulo-reglas">Reglas</h2>
        <p className="meta">
          Cada regla activa ajusta el precio base cuando se cumplen todas sus condiciones; una condición vacía no restringe.
          Varias reglas se multiplican, en orden de prioridad.
        </p>
        {form.reglas.length === 0 && <p className="vacio">Esta versión no tiene reglas: rige el precio base.</p>}
        {form.reglas.map((r, i) => (
          <EditorRegla
            key={r.clave}
            regla={r}
            indice={i}
            sedes={sedes}
            errores={errores}
            deshabilitado={!puedeEditar}
            alCambiar={(nueva) => cambiar((f) => ({ ...f, reglas: f.reglas.map((x, j) => (j === i ? nueva : x)) }))}
            alQuitar={() => cambiar((f) => ({ ...f, reglas: f.reglas.filter((_, j) => j !== i) }))}
          />
        ))}
        {puedeEditar && (
          <div className="acciones-gestion">
            <button
              type="button"
              className="boton secundario"
              onClick={() =>
                cambiar((f) => ({
                  ...f,
                  reglas: [...f.reglas, reglaNueva(10 * (f.reglas.length + 1))],
                }))
              }
            >
              Agregar regla
            </button>
          </div>
        )}
      </section>

      <section className="bloque-gestion" aria-labelledby="titulo-acciones">
        <h2 id="titulo-acciones">Guardar y publicar</h2>
        {cambios && puedeEditar && (
          <p className="meta" id="ayuda-publicar">
            Tienes cambios sin guardar: guárdalos antes de simular o publicar.
          </p>
        )}
        <div className="acciones-gestion">
          <button
            type="button"
            className="boton"
            onClick={() => void alGuardar()}
            disabled={!puedeEditar || !cambios || ocupado}
          >
            {guardar.ocupado ? 'Guardando…' : 'Guardar cambios'}
          </button>
          <button
            type="button"
            className="boton secundario"
            onClick={abrirPublicar}
            disabled={!publicable(version.estado) || cambios || ocupado}
            aria-describedby={cambios ? 'ayuda-publicar' : undefined}
          >
            Publicar…
          </button>
        </div>
      </section>

      <Simulacion versionId={version.id} deshabilitada={cambios} nombreSede={(sid) => nombres.get(sid)} />

      <Confirmar
        abierto={publicando}
        titulo={`Publicar la versión ${version.numero}`}
        textoConfirmar="Publicar"
        textoVolver="Volver"
        alCerrar={() => setPublicando(false)}
        alConfirmar={() => void alPublicar()}
      >
        <p>
          Los precios de esta versión se usarán en toda venta desde el momento que indiques. Si cambia mucho un precio
          base o una regla, esperará la revisión de un segundo gerente.
        </p>
        <Campo
          id="vigente-desde"
          etiqueta="Rige desde (hora de Lima)"
          tipo="datetime-local"
          paso={1}
          valor={desde}
          requerido
          error={errorFechas ?? undefined}
          alCambiar={setDesde}
        />
        <Campo
          id="vigente-hasta"
          etiqueta="Hasta (opcional, hora de Lima)"
          tipo="datetime-local"
          paso={1}
          valor={hasta}
          ayuda="Vacío: rige hasta que se publique otra."
          alCambiar={setHasta}
        />
      </Confirmar>
    </>
  )
}

function EditorRegla({
  regla,
  indice,
  sedes,
  errores,
  deshabilitado,
  alCambiar,
  alQuitar,
}: {
  regla: FormRegla
  indice: number
  sedes: Sede[]
  errores: Record<string, string>
  deshabilitado: boolean
  alCambiar: (r: FormRegla) => void
  alQuitar: () => void
}) {
  const campo = `reglas[${indice}]`
  const id = (sufijo: string) => `regla-${regla.clave}-${sufijo}`
  const poner = <K extends keyof FormRegla>(clave: K, valor: FormRegla[K]) => alCambiar({ ...regla, [clave]: valor })
  const texto = (clave: keyof FormRegla, etiqueta: string, extra: { modo?: 'decimal' | 'numeric'; tipo?: string; ayuda?: string } = {}) => (
    <Campo
      id={id(String(clave))}
      etiqueta={etiqueta}
      valor={regla[clave] as string}
      modo={extra.modo}
      tipo={extra.tipo}
      ayuda={extra.ayuda}
      deshabilitado={deshabilitado}
      error={errores[`${campo}.${String(clave)}`] ?? errores[`${campo}.condiciones.${String(clave)}`]}
      alCambiar={(v) => poner(clave, v as never)}
    />
  )
  return (
    <fieldset className="regla-gestion" disabled={deshabilitado}>
      <legend>
        Regla {indice + 1}
        {regla.nombre ? `: ${regla.nombre}` : ''}
      </legend>
      <div className="rejilla-gestion">
        {texto('nombre', 'Nombre')}
        {texto('prioridad', 'Prioridad', { modo: 'numeric', ayuda: 'Menor número, se aplica antes.' })}
        {texto('ajuste_pct', 'Ajuste (%)', { modo: 'decimal', ayuda: 'Negativo es descuento; positivo, recargo.' })}
        <label className="casilla">
          <input type="checkbox" checked={regla.activa} onChange={(e) => poner('activa', e.target.checked)} />
          <span>Activa</span>
        </label>
      </div>
      {errores[`${campo}.condiciones`] && <p className="error-campo">{errores[`${campo}.condiciones`]}</p>}
      <Casillas
        leyenda="Días de la semana"
        opciones={DIAS.map((d) => ({ valor: d.n, texto: d.largo }))}
        elegidas={regla.dias_semana}
        alCambiar={(v) => poner('dias_semana', v)}
        ayuda="Sin marcar: todos los días."
        deshabilitado={deshabilitado}
      />
      <div className="rejilla-gestion">
        {texto('hora_desde', 'Desde la hora', { tipo: 'time' })}
        {texto('hora_hasta', 'Hasta la hora (sin incluirla)', { tipo: 'time' })}
        {texto('ocupacion_actual_min', 'Ocupación actual mínima (0 a 1)', { modo: 'decimal' })}
        {texto('ocupacion_actual_max', 'Ocupación actual máxima (0 a 1)', { modo: 'decimal' })}
        {texto('ocupacion_esperada_min', 'Ocupación esperada mínima (0 a 1)', { modo: 'decimal' })}
        {texto('ocupacion_esperada_max', 'Ocupación esperada máxima (0 a 1)', {
          modo: 'decimal',
          ayuda: 'Sin pronóstico, una regla con ocupación esperada no aplica.',
        })}
      </div>
      <Casillas
        leyenda="Sedes"
        opciones={sedes.map((s) => ({ valor: s.id, texto: s.nombre }))}
        elegidas={regla.sede_ids}
        alCambiar={(v) => poner('sede_ids', v)}
        ayuda="Sin marcar: todas."
        deshabilitado={deshabilitado}
      />
      <div className="rejilla-gestion">
        <Casillas
          leyenda="Formatos"
          opciones={FORMATOS.map((f) => ({ valor: f as string, texto: f }))}
          elegidas={regla.formatos}
          alCambiar={(v) => poner('formatos', v)}
          deshabilitado={deshabilitado}
        />
        <Casillas
          leyenda="Clases de asiento"
          opciones={CLASES.map((c) => ({ valor: c as string, texto: c }))}
          elegidas={regla.clases_precio}
          alCambiar={(v) => poner('clases_precio', v)}
          deshabilitado={deshabilitado}
        />
      </div>
      {!deshabilitado && (
        <div className="acciones-gestion">
          <button type="button" className="boton secundario" onClick={alQuitar}>
            Quitar la regla {indice + 1}
          </button>
        </div>
      )}
    </fieldset>
  )
}

/** Simulación de la semana (E07 §13.2): lo que calcula el servidor con lo guardado, sin cambiar nada. */
function Simulacion({
  versionId,
  deshabilitada,
  nombreSede,
}: {
  versionId: string
  deshabilitada: boolean
  nombreSede: (id: string) => string | undefined
}) {
  const [semana, setSemana] = useState(() => proximoJueves(new Date()))
  const [resultado, setResultado] = useState<SimulacionPrecios | null>(null)
  const accion = useAccion()

  async function simular() {
    setResultado(null)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/versiones-precios/{version_id}/simulacion', {
        ruta: { version_id: versionId },
        cuerpo: { semana_inicio: semana },
      }),
    )
    if (r.ok) setResultado(r.valor)
  }

  const conTope = resultado?.detalle.filter((d) => d.tope_aplicado).length ?? 0
  const enPiso = resultado?.detalle.filter((d) => d.limite_aplicado === 'piso').length ?? 0
  const enTecho = resultado?.detalle.filter((d) => d.limite_aplicado === 'techo').length ?? 0
  const monto = (m: string | null) => (m === null ? '—' : soles(m))

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-simulacion">
      <h2 id="titulo-simulacion">Simulación</h2>
      <p className="meta">
        Calcula, sin cambiar nada, el precio adulto de cada función de la semana con lo guardado de esta versión y con la
        vigente.
      </p>
      <div className="rejilla-gestion">
        <Campo
          id="semana"
          etiqueta="Semana desde"
          tipo="date"
          valor={semana}
          ayuda={semana ? `Siete días desde el ${diaDeFecha(semana)}.` : undefined}
          alCambiar={setSemana}
        />
      </div>
      <div className="acciones-gestion">
        <button
          type="button"
          className="boton secundario"
          onClick={() => void simular()}
          disabled={deshabilitada || accion.ocupado || !semana}
        >
          {accion.ocupado ? 'Simulando…' : 'Simular'}
        </button>
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'simular' })}
        </p>
      )}
      <div role="status" aria-live="polite">
        {resultado && (
          <div className="seccion">
            <dl className="resumen-gestion">
              <div>
                <dt>Funciones evaluadas</dt>
                <dd>{resultado.funciones_evaluadas}</dd>
              </div>
              <div>
                <dt>Precio adulto promedio, vigente</dt>
                <dd>{monto(resultado.resumen.precio_adulto_promedio_actual)}</dd>
              </div>
              <div>
                <dt>Precio adulto promedio, esta versión</dt>
                <dd>{monto(resultado.resumen.precio_adulto_promedio_nuevo)}</dd>
              </div>
              <div>
                <dt>Ingreso esperado, vigente</dt>
                <dd>{monto(resultado.resumen.ingreso_esperado_actual)}</dd>
              </div>
              <div>
                <dt>Ingreso esperado, esta versión</dt>
                <dd>{monto(resultado.resumen.ingreso_esperado_nuevo)}</dd>
              </div>
              <div>
                <dt>Con tope de descuento / en piso / en techo</dt>
                <dd>
                  {conTope} / {enPiso} / {enTecho}
                </dd>
              </div>
            </dl>
            {resultado.errores.length > 0 && (
              <p className="alerta error">
                {resultado.errores.length === 1 ? 'Una función queda' : `${resultado.errores.length} funciones quedan`} sin
                precio válido con esta versión: así no se puede publicar. Revisa los precios base y los pisos.
              </p>
            )}
            {resultado.cambios_grandes.length > 0 ? (
              <>
                <p className="alerta aviso-gestion">
                  Es un cambio grande: al publicarla, un segundo gerente tendrá que revisarla antes de que rija.
                </p>
                <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Cambios grandes">
                  <table className="tabla-gestion">
                    <caption>Cambios grandes</caption>
                    <thead>
                      <tr>
                        <th scope="col">Qué cambia</th>
                        <th scope="col">Cambio</th>
                      </tr>
                    </thead>
                    <tbody>
                      {resultado.cambios_grandes.map((c, i) => (
                        <tr key={i}>
                          <th scope="row">
                            {c.tipo === 'regla' ? 'Regla ' : 'Precio base '}
                            {conNombresDeSede(String(c.nombre ?? ''), nombreSede)}
                          </th>
                          <td className="cifra-gestion">
                            {textoPorcentaje(c.cambio_pct)}
                            {c.tipo === 'regla' ? ' (puntos)' : ''}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <p className="meta">Ningún cambio supera el umbral: al publicarla, rige sin una segunda revisión.</p>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
