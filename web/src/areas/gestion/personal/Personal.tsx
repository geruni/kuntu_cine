// Personal (E12 §3; RF-ADM-01, 02; E07 §3). Lista paginada, alta, cambio de rol, sede o estado
// (revoca las sesiones del afectado) y restablecer el segundo factor. Qué rol lleva sede lo valida
// el servidor (`VALIDACION` en `sede_id`): aquí no se repite esa regla.
import { useEffect, useState, type FormEvent } from 'react'

import { api, ErrorApi } from '../../../api/cliente'
import type { PersonalAdmin } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { erroresDePersonal, NOMBRE_ROL, ROLES } from './logica'

type Lista = { items: PersonalAdmin[]; cursor: string | null }

export default function Personal() {
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const nombreSede = (id: string | null) =>
    id === null ? 'Todas' : sedes.carga.estado === 'listo' ? (sedes.carga.datos.items.find((s) => s.id === id)?.nombre ?? 'Sede') : 'Sede'
  const opcionesSede = sedes.carga.estado === 'listo' ? sedes.carga.datos.items : []

  const [vuelta, setVuelta] = useState(0)
  const [lista, setLista] = useState<{ vuelta: number; datos: Lista } | { vuelta: number; error: unknown } | null>(null)
  const [mas, setMas] = useState<{ ocupado: boolean; error: unknown }>({ ocupado: false, error: null })
  const [hecho, setHecho] = useState<string | null>(null)
  const [editando, setEditando] = useState<string | null>(null)

  useEffect(() => {
    const control = new AbortController()
    api.get('/api/v1/admin/personal', { consulta: { limite: 50 }, senal: control.signal }).then(
      (r) => setLista({ vuelta, datos: { items: r.items, cursor: r.cursor_siguiente } }),
      (error: unknown) => {
        if (!control.signal.aborted) setLista({ vuelta, error })
      },
    )
    return () => control.abort()
  }, [vuelta])

  const actual = lista && lista.vuelta === vuelta ? lista : null

  async function cargarMas() {
    if (!actual || !('datos' in actual) || !actual.datos.cursor) return
    setMas({ ocupado: true, error: null })
    try {
      const r = await api.get('/api/v1/admin/personal', { consulta: { limite: 50, cursor: actual.datos.cursor } })
      setLista({ vuelta, datos: { items: [...actual.datos.items, ...r.items], cursor: r.cursor_siguiente } })
      setMas({ ocupado: false, error: null })
    } catch (error) {
      setMas({ ocupado: false, error })
    }
  }

  function cambiado(texto: string) {
    setHecho(texto)
    setEditando(null)
    setVuelta((v) => v + 1)
  }

  return (
    <>
      <Titulo texto="Personal">Personal</Titulo>
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      <Alta sedes={opcionesSede} alCrear={(p) => cambiado(`Creaste la cuenta de ${p.nombre}. Al ingresar deberá cambiar la contraseña y configurar su segundo factor.`)} />
      <section className="bloque-gestion" aria-labelledby="titulo-personal">
        <h2 id="titulo-personal">Cuentas del personal</h2>
        {!actual && <Esqueleto filas={2} etiqueta="Cargando el personal" />}
        {actual && 'error' in actual && <ErrorConReintento error={actual.error} reintentar={() => setVuelta((v) => v + 1)} />}
        {actual && 'datos' in actual &&
          (actual.datos.items.length === 0 ? (
            <Vacio titulo="No hay cuentas del personal">
              <p>Crea la primera con el formulario de arriba.</p>
            </Vacio>
          ) : (
            <>
              <ul className="tarjetas-gestion">
                {actual.datos.items.map((p) => (
                  <li key={p.id} className="tarjeta-gestion">
                    <div className="cabeza-tarjeta-gestion">
                      <strong>{p.nombre}</strong>
                      <span className={p.activo ? 'estado-gestion' : 'estado-gestion atencion-gestion'}>
                        {p.activo ? 'Activa' : 'Desactivada'}
                      </span>
                    </div>
                    <p className="meta texto-largo-gestion">{p.correo}</p>
                    <dl className="resumen-gestion">
                      <div>
                        <dt>Rol</dt>
                        <dd>{NOMBRE_ROL[p.rol] ?? p.rol}</dd>
                      </div>
                      <div>
                        <dt>Sede</dt>
                        <dd>{nombreSede(p.sede_id)}</dd>
                      </div>
                      <div>
                        <dt>Segundo factor</dt>
                        <dd>{p.mfa_enrolado ? 'Configurado' : 'Pendiente'}</dd>
                      </div>
                      <div>
                        <dt>Último acceso</dt>
                        <dd>{p.ultimo_acceso_en ? diaYHora(p.ultimo_acceso_en) : 'Nunca'}</dd>
                      </div>
                    </dl>
                    {editando === p.id ? (
                      <Edicion persona={p} sedes={opcionesSede} alTerminar={cambiado} alCancelar={() => setEditando(null)} />
                    ) : (
                      <div className="acciones-gestion">
                        <button type="button" className="boton secundario" aria-label={`Editar, ${p.nombre}`} onClick={() => setEditando(p.id)}>
                          Editar
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              {mas.error !== null && (
                <p className="alerta error" role="alert">
                  {mensajeDeError(mas.error)}
                </p>
              )}
              {actual.datos.cursor && (
                <div>
                  <button type="button" className="boton secundario" disabled={mas.ocupado} onClick={() => void cargarMas()}>
                    {mas.ocupado ? 'Cargando…' : 'Ver más cuentas'}
                  </button>
                </div>
              )}
            </>
          ))}
      </section>
    </>
  )
}

function SelectRol({ id, valor, alCambiar }: { id: string; valor: string; alCambiar: (v: string) => void }) {
  return (
    <div className="campo">
      <label htmlFor={id}>Rol</label>
      <select id={id} value={valor} onChange={(e) => alCambiar(e.target.value)}>
        {ROLES.map((r) => (
          <option key={r} value={r}>
            {NOMBRE_ROL[r]}
          </option>
        ))}
      </select>
    </div>
  )
}

function SelectSede({
  id,
  valor,
  sedes,
  error,
  alCambiar,
}: {
  id: string
  valor: string
  sedes: { id: string; nombre: string }[]
  error?: string
  alCambiar: (v: string) => void
}) {
  return (
    <div className="campo">
      <label htmlFor={id}>Sede</label>
      <select
        id={id}
        value={valor}
        onChange={(e) => alCambiar(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-ayuda${error ? ` ${id}-error` : ''}`}
      >
        <option value="">Sin sede (todas)</option>
        {sedes.map((s) => (
          <option key={s.id} value={s.id}>
            {s.nombre}
          </option>
        ))}
      </select>
      <span id={`${id}-ayuda`} className="ayuda">
        Cajero, personal de ingreso, supervisor y operaciones trabajan en una sede; los demás roles, en todas.
      </span>
      {error && (
        <span id={`${id}-error`} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}

function Alta({ sedes, alCrear }: { sedes: { id: string; nombre: string }[]; alCrear: (p: PersonalAdmin) => void }) {
  const [abierto, setAbierto] = useState(false)
  const [datos, setDatos] = useState({ correo: '', nombre: '', rol: 'cajero', sedeId: '', contrasena: '' })
  const accion = useAccion()
  const errores = erroresDePersonal(accion.error)

  async function crear(e: FormEvent) {
    e.preventDefault()
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/personal', {
        cuerpo: {
          correo: datos.correo.trim(),
          nombre: datos.nombre.trim(),
          rol: datos.rol,
          sede_id: datos.sedeId || null,
          contrasena_inicial: datos.contrasena,
        },
      }),
    )
    if (r.ok) {
      setDatos({ correo: '', nombre: '', rol: 'cajero', sedeId: '', contrasena: '' })
      setAbierto(false)
      alCrear(r.valor)
    }
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-alta">
      <h2 id="titulo-alta">Nueva cuenta</h2>
      {!abierto ? (
        <div>
          <button type="button" className="boton" onClick={() => setAbierto(true)}>
            Crear una cuenta del personal
          </button>
        </div>
      ) : (
        <form className="formulario-gestion" noValidate onSubmit={(e) => void crear(e)}>
          <div className="rejilla-gestion">
            <Campo id="alta-nombre" etiqueta="Nombre" valor={datos.nombre} alCambiar={(v) => setDatos({ ...datos, nombre: v })} error={errores.nombre} autocompletar="off" />
            <Campo id="alta-correo" etiqueta="Correo" tipo="email" valor={datos.correo} alCambiar={(v) => setDatos({ ...datos, correo: v })} error={errores.correo} />
            <SelectRol id="alta-rol" valor={datos.rol} alCambiar={(v) => setDatos({ ...datos, rol: v })} />
            <SelectSede id="alta-sede" valor={datos.sedeId} sedes={sedes} error={errores.sede_id} alCambiar={(v) => setDatos({ ...datos, sedeId: v })} />
            <Campo
              id="alta-contrasena"
              etiqueta="Contraseña inicial"
              tipo="password"
              valor={datos.contrasena}
              alCambiar={(v) => setDatos({ ...datos, contrasena: v })}
              error={errores.contrasena_inicial}
              autocompletar="new-password"
              ayuda="Al menos 12 caracteres. La persona deberá cambiarla al ingresar. Entrégasela por un canal seguro."
            />
          </div>
          {accion.error !== null && Object.keys(errores).length === 0 && (
            <p className="alerta error" role="alert">
              {mensajeDeError(accion.error, { accion: 'gestion' })}
            </p>
          )}
          {Object.keys(errores).length > 0 && (
            <p className="alerta error" role="alert">
              Revisa los datos marcados. No se creó la cuenta.
            </p>
          )}
          <div className="acciones-gestion">
            <button type="submit" className="boton" disabled={accion.ocupado}>
              Crear cuenta
            </button>
            <button type="button" className="boton secundario" onClick={() => setAbierto(false)}>
              Cancelar
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

function Edicion({
  persona,
  sedes,
  alTerminar,
  alCancelar,
}: {
  persona: PersonalAdmin
  sedes: { id: string; nombre: string }[]
  alTerminar: (texto: string) => void
  alCancelar: () => void
}) {
  const [rol, setRol] = useState(persona.rol)
  const [sedeId, setSedeId] = useState(persona.sede_id ?? '')
  const [activo, setActivo] = useState(persona.activo)
  const [confirmarMfa, setConfirmarMfa] = useState(false)
  const accion = useAccion()
  const errores = erroresDePersonal(accion.error)

  async function guardar(e: FormEvent) {
    e.preventDefault()
    const cuerpo: { rol?: string; sede_id?: string | null; activo?: boolean } = {}
    if (rol !== persona.rol) cuerpo.rol = rol
    if ((sedeId || null) !== persona.sede_id) cuerpo.sede_id = sedeId || null
    if (activo !== persona.activo) cuerpo.activo = activo
    if (Object.keys(cuerpo).length === 0) return alCancelar()
    const r = await accion.ejecutar(() =>
      api.patch('/api/v1/admin/personal/{cuenta_id}', { ruta: { cuenta_id: persona.id }, cuerpo }),
    )
    if (r.ok) alTerminar(`Guardaste los cambios de ${persona.nombre}. Sus sesiones abiertas se cerraron.`)
  }

  async function restablecer() {
    setConfirmarMfa(false)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/personal/{cuenta_id}/restablecimiento-mfa', { ruta: { cuenta_id: persona.id } }),
    )
    if (r.ok) alTerminar(`Restableciste el segundo factor de ${persona.nombre}: al ingresar deberá configurarlo de nuevo.`)
  }

  return (
    <form className="formulario-gestion" noValidate onSubmit={(e) => void guardar(e)} aria-label={`Editar a ${persona.nombre}`}>
      <div className="rejilla-gestion">
        <SelectRol id={`rol-${persona.id}`} valor={rol} alCambiar={setRol} />
        <SelectSede id={`sede-${persona.id}`} valor={sedeId} sedes={sedes} error={errores.sede_id} alCambiar={setSedeId} />
      </div>
      <label className="casilla" htmlFor={`activo-${persona.id}`}>
        <input id={`activo-${persona.id}`} type="checkbox" checked={activo} onChange={(e) => setActivo(e.target.checked)} />
        <span>Cuenta activa (si la desactivas, no podrá ingresar)</span>
      </label>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {accion.error instanceof ErrorApi && accion.error.codigo === 'VALIDACION'
            ? 'Revisa los datos marcados. No se guardó nada.'
            : mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      <div className="acciones-gestion">
        <button type="submit" className="boton" disabled={accion.ocupado}>
          Guardar cambios
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar}>
          Cancelar
        </button>
        <button type="button" className="boton-enlace" disabled={accion.ocupado} onClick={() => setConfirmarMfa(true)}>
          Restablecer segundo factor
        </button>
      </div>
      <Confirmar
        abierto={confirmarMfa}
        titulo="¿Restablecer el segundo factor?"
        textoConfirmar="Sí, restablecer"
        textoVolver="No, dejarlo"
        peligro
        ocupado={accion.ocupado}
        alConfirmar={() => void restablecer()}
        alCerrar={() => setConfirmarMfa(false)}
      >
        <p>
          {persona.nombre} tendrá que configurar de nuevo su aplicación de códigos al ingresar. Hazlo solo si perdió el
          celular o sospechas que alguien más tiene sus códigos.
        </p>
      </Confirmar>
    </form>
  )
}
