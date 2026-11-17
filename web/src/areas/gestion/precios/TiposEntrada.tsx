// Tipos de entrada (E12 §3; E07 §13; RF-GER-15). Lista, alta y cambio de los tipos. El código y la
// abreviatura no cambian; un tipo nuevo nunca es revendible y, con descuento, pide documento. Las
// reglas (adulto sin descuento ni desactivado, `CO` reservada…) las valida el servidor.
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { TipoEntradaAdmin } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { normalizarPorcentaje } from '../comun/logica'

type Edicion = { tipo: 'nuevo' } | { tipo: 'cambio'; actual: TipoEntradaAdmin } | null

export default function TiposEntrada() {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/admin/tipos-entrada', { senal }), [vuelta])
  const [edicion, setEdicion] = useState<Edicion>(null)
  const [hecho, setHecho] = useState<string | null>(null)

  return (
    <>
      <Titulo texto="Tipos de entrada">Tipos de entrada</Titulo>
      <p className="meta">
        Cada tipo aplica un descuento sobre el precio adulto. Los cambios rigen para las entradas que se vendan desde
        ahora; las ya vendidas conservan su tipo y su precio.
      </p>
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando los tipos de entrada" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && (
        <section className="bloque-gestion" aria-labelledby="titulo-tipos">
          <h2 id="titulo-tipos">Tipos</h2>
          {carga.datos.items.length === 0 ? (
            <Vacio titulo="No hay tipos de entrada">
              <p>Crea el primero con "Nuevo tipo".</p>
            </Vacio>
          ) : (
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de tipos de entrada">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Nombre</th>
                    <th scope="col">Código</th>
                    <th scope="col">Descuento</th>
                    <th scope="col">Documento al ingresar</th>
                    <th scope="col">Revendible</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Cambiar</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.items.map((t) => (
                    <tr key={t.codigo}>
                      <th scope="row">{t.nombre}</th>
                      <td>
                        {t.codigo} · {t.abreviatura}
                      </td>
                      <td className="cifra-gestion">{t.descuento_pct} %</td>
                      <td>{t.requiere_documento ? t.documento_texto ?? 'Sí' : 'No'}</td>
                      <td>{t.revendible ? 'Sí' : 'No'}</td>
                      <td>
                        <span className="estado-gestion">{t.activo ? 'Activo' : 'Inactivo'}</span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="boton secundario"
                          aria-label={`Editar, ${t.nombre}`}
                          onClick={() => {
                            setHecho(null)
                            setEdicion({ tipo: 'cambio', actual: t })
                          }}
                        >
                          Editar
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="acciones-gestion">
            <button
              type="button"
              className="boton secundario"
              onClick={() => {
                setHecho(null)
                setEdicion({ tipo: 'nuevo' })
              }}
            >
              Nuevo tipo
            </button>
          </div>
        </section>
      )}
      {edicion && (
        <FormTipo
          key={edicion.tipo === 'nuevo' ? 'nuevo' : edicion.actual.codigo}
          edicion={edicion}
          alTerminar={(texto) => {
            setEdicion(null)
            setHecho(texto)
            setVuelta((v) => v + 1)
          }}
          alCancelar={() => setEdicion(null)}
        />
      )}
    </>
  )
}

function FormTipo({
  edicion,
  alTerminar,
  alCancelar,
}: {
  edicion: NonNullable<Edicion>
  alTerminar: (texto: string) => void
  alCancelar: () => void
}) {
  const actual = edicion.tipo === 'cambio' ? edicion.actual : null
  const [codigo, setCodigo] = useState('')
  const [abreviatura, setAbreviatura] = useState('')
  const [nombre, setNombre] = useState(actual?.nombre ?? '')
  const [descuento, setDescuento] = useState(actual?.descuento_pct ?? '0.00')
  const [documento, setDocumento] = useState(actual?.documento_texto ?? '')
  const [requiere, setRequiere] = useState(actual?.requiere_documento ?? false)
  const [activo, setActivo] = useState(actual?.activo ?? true)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const accion = useAccion()
  const delServidor = erroresDeCampo(accion.error)
  const error = (campo: string) => errores[campo] ?? delServidor[campo]

  async function guardar() {
    const e: Record<string, string> = {}
    const pct = normalizarPorcentaje(descuento, { conSigno: false })
    if (pct === null || Number(pct.split('.')[0]) >= 100) e.descuento_pct = 'Escribe un porcentaje de 0 a 99.99.'
    if (!nombre.trim()) e.nombre = 'Escribe el nombre que verá el cliente.'
    if (!actual) {
      if (!/^[a-z][a-z_]{2,19}$/.test(codigo.trim())) e.codigo = 'De 3 a 20 letras minúsculas o _, como "estudiante".'
      if (!/^[A-Z]{2}$/.test(abreviatura.trim().toUpperCase())) e.abreviatura = 'Dos letras, como ES.'
    }
    setErrores(e)
    if (Object.keys(e).length) return
    const doc = documento.trim() || null
    const r = await accion.ejecutar(() =>
      actual
        ? api.put('/api/v1/admin/tipos-entrada/{codigo}', {
            ruta: { codigo: actual.codigo },
            cuerpo: { nombre: nombre.trim(), descuento_pct: pct!, requiere_documento: requiere, documento_texto: doc, activo },
          })
        : api.post('/api/v1/admin/tipos-entrada', {
            cuerpo: {
              codigo: codigo.trim(),
              abreviatura: abreviatura.trim().toUpperCase(),
              nombre: nombre.trim(),
              descuento_pct: pct!,
              documento_texto: doc,
            },
          }),
    )
    if (r.ok) alTerminar(actual ? `Guardamos los cambios de "${r.valor.nombre}".` : `Creamos el tipo "${r.valor.nombre}".`)
  }

  const titulo = actual ? `Editar "${actual.nombre}"` : 'Nuevo tipo de entrada'
  return (
    <section className="bloque-gestion" aria-labelledby="titulo-form-tipo">
      <h2 id="titulo-form-tipo">{titulo}</h2>
      <div className="rejilla-gestion">
        {!actual && (
          <>
            <Campo id="tipo-codigo" etiqueta="Código" valor={codigo} alCambiar={setCodigo} error={error('codigo')} />
            <Campo
              id="tipo-abreviatura"
              etiqueta="Abreviatura"
              valor={abreviatura}
              maximo={2}
              alCambiar={setAbreviatura}
              error={error('abreviatura')}
              ayuda="Va impresa en la entrada. No puede ser CO."
            />
          </>
        )}
        <Campo id="tipo-nombre" etiqueta="Nombre" valor={nombre} maximo={60} alCambiar={setNombre} error={error('nombre')} />
        <Campo
          id="tipo-descuento"
          etiqueta="Descuento (%)"
          valor={descuento}
          modo="decimal"
          alCambiar={setDescuento}
          error={error('descuento_pct')}
        />
        <Campo
          id="tipo-documento"
          etiqueta="Documento que se muestra al ingresar"
          valor={documento}
          maximo={200}
          alCambiar={setDocumento}
          error={error('documento_texto')}
          ayuda="Obligatorio si hay descuento, p. ej. «Carné universitario vigente»."
        />
      </div>
      {actual && (
        <div className="acciones-gestion">
          <label className="casilla">
            <input type="checkbox" checked={requiere} onChange={(e) => setRequiere(e.target.checked)} />
            <span>Pide documento al ingresar</span>
          </label>
          <label className="casilla">
            <input type="checkbox" checked={activo} onChange={(e) => setActivo(e.target.checked)} />
            <span>Activo (se puede vender)</span>
          </label>
        </div>
      )}
      {!actual && <p className="meta">Un tipo nuevo no se puede revender.</p>}
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      <div className="acciones-gestion">
        <button type="button" className="boton" onClick={() => void guardar()} disabled={accion.ocupado}>
          {accion.ocupado ? 'Guardando…' : actual ? 'Guardar el tipo' : 'Crear el tipo'}
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar}>
          Cancelar
        </button>
      </div>
    </section>
  )
}
