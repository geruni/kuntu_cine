// Ingreso del personal (E12 §3 "Ingresar (con segundo factor)", E07 §3, RF-ADM-02), compartido por
// las áreas `taquilla`, `puerta` y `gestion`. Contraseña → código TOTP; si la cuenta aún no tiene
// TOTP, se enrola con lo que da la API. Solo lo importan áreas que se cargan bajo demanda: no entra
// al paquete inicial del área cliente.
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router'

import { api } from '../../api/cliente'
import type { Cuenta } from '../../api/tipos'
import { Qr } from '../../areas/cliente/entradas/Qr'
import { useSesion } from '../contextoSesion'
import { Esqueleto } from '../Estados'
import { Titulo } from '../Titulo'
import { codigoTotpValido, mensajeIngresoPersonal, normalizarCodigo } from './logica'

/** Marco de un área del personal: encabezado con el área y la sesión, y el contenido. */
export function MarcoPersonal({ area, ancho = false, children }: { area: string; ancho?: boolean; children: ReactNode }) {
  const { cuenta, salir } = useSesion()
  return (
    <div className="app">
      <a className="saltar no-imprimir" href="#principal">
        Saltar al contenido
      </a>
      <header className="encabezado no-imprimir">
        <Link to="/" className="marca" aria-label="Kuntur Cines, ir a la cartelera">
          <img src="/iconos/icono-192.png" alt="" width={28} height={28} />
          Kuntur <span>{area}</span>
        </Link>
        {cuenta?.tipo === 'personal' && (
          <div className="cuenta">
            <span>{cuenta.nombre}</span>
            <button type="button" className="boton-enlace" onClick={() => void salir()}>
              Salir
            </button>
          </div>
        )}
      </header>
      <main id="principal" className={`contenido${ancho ? ' contenido-ancho' : ''}`}>
        {children}
      </main>
    </div>
  )
}

/**
 * Muestra `children` solo con una sesión de personal con segundo factor (GET /yo responde
 * `MFA_REQUERIDO` sin él, y la sesión queda vacía). Qué puede hacer cada rol lo decide el servidor:
 * la web no compara roles (CLAUDE.md); una ruta sin permiso responde `SIN_PERMISO`.
 */
export function AccesoPersonal({ area, children }: { area: string; children: ReactNode }) {
  const { cuenta, cargando, salir } = useSesion()
  if (cargando) return <Esqueleto filas={2} etiqueta="Revisando tu sesión" />
  if (cuenta?.tipo === 'personal') return children
  if (cuenta) {
    return (
      <div className="seccion">
        <Titulo texto={`${area}: ingresar`}>Ingresar como personal</Titulo>
        <p>
          Ingresaste con una cuenta de cliente. El área de {area.toLowerCase()} es solo para el personal de Kuntur
          Cines.
        </p>
        <p>
          <button type="button" className="boton" onClick={() => void salir()}>
            Salir e ingresar como personal
          </button>
        </p>
      </div>
    )
  }
  return <IngresoPersonal area={area} />
}

type Paso =
  | { tipo: 'contrasena' }
  | { tipo: 'codigo' }
  | { tipo: 'enrolar'; uri: string; secreto: string }

function IngresoPersonal({ area }: { area: string }) {
  const { establecer } = useSesion()
  const [paso, setPaso] = useState<Paso>({ tipo: 'contrasena' })
  const [correo, setCorreo] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [codigo, setCodigo] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function conContrasena(e: FormEvent) {
    e.preventDefault()
    if (ocupado) return
    if (!correo.trim() || !contrasena) {
      setError('Escribe tu correo y tu contraseña.')
      return
    }
    setOcupado(true)
    setError(null)
    try {
      const r = await api.post('/api/v1/autenticacion/personal/sesiones', {
        cuerpo: { correo: correo.trim(), contrasena },
      })
      // La contraseña no se guarda en ningún lado después de enviarla.
      setContrasena('')
      if (r.mfa === 'enrolar') {
        const en = await api.post('/api/v1/autenticacion/personal/totp/enrolamiento')
        setPaso({ tipo: 'enrolar', uri: en.uri_otpauth, secreto: en.secreto })
      } else setPaso({ tipo: 'codigo' })
    } catch (err) {
      setError(mensajeIngresoPersonal(err, 'contrasena'))
    } finally {
      setOcupado(false)
    }
  }

  async function conCodigo(e: FormEvent) {
    e.preventDefault()
    if (ocupado) return
    const limpio = normalizarCodigo(codigo)
    if (!codigoTotpValido(limpio)) {
      setError('El código tiene 6 dígitos. Escríbelo tal como lo muestra tu aplicación.')
      return
    }
    setOcupado(true)
    setError(null)
    try {
      const cuenta: Cuenta = await api.post('/api/v1/autenticacion/personal/totp/verificacion', {
        cuerpo: { codigo: limpio },
      })
      establecer(cuenta)
    } catch (err) {
      setError(mensajeIngresoPersonal(err, 'codigo'))
      setCodigo('')
    } finally {
      setOcupado(false)
    }
  }

  const resumen = error && (
    <p className="alerta error" role="alert" id="error-ingreso">
      {error}
    </p>
  )

  if (paso.tipo === 'contrasena') {
    return (
      <div className="seccion">
        <Titulo texto={`${area}: ingresar`}>Ingresar al área de {area.toLowerCase()}</Titulo>
        <form className="formulario" onSubmit={conContrasena} noValidate>
          {resumen}
          <div className="campo">
            <label htmlFor="correo-personal">Correo</label>
            <input
              id="correo-personal"
              type="email"
              autoComplete="username"
              value={correo}
              onChange={(e) => setCorreo(e.target.value)}
              aria-describedby={error ? 'error-ingreso' : undefined}
            />
          </div>
          <div className="campo">
            <label htmlFor="contrasena-personal">Contraseña</label>
            <input
              id="contrasena-personal"
              type="password"
              autoComplete="current-password"
              value={contrasena}
              onChange={(e) => setContrasena(e.target.value)}
              aria-describedby={error ? 'error-ingreso' : undefined}
            />
          </div>
          <button type="submit" className="boton ancho" disabled={ocupado}>
            {ocupado ? 'Ingresando…' : 'Continuar'}
          </button>
        </form>
      </div>
    )
  }

  return (
    <div className="seccion">
      <Titulo texto={`${area}: segundo factor`}>
        {paso.tipo === 'enrolar' ? 'Configura tu segundo factor' : 'Escribe tu código de verificación'}
      </Titulo>
      <form className="formulario" onSubmit={conCodigo} noValidate>
        {resumen}
        {paso.tipo === 'enrolar' && (
          <div className="seccion">
            <p>
              Tu cuenta todavía no tiene segundo factor. Abre tu aplicación de autenticación (por ejemplo, Google
              Authenticator o FreeOTP), escanea este código y escribe el número de 6 dígitos que aparece.
            </p>
            <Qr texto={paso.uri} etiqueta="Código QR para configurar tu aplicación de autenticación" />
            <p>
              Si no puedes escanearlo, escribe esta clave en la aplicación: <code className="secreto">{paso.secreto}</code>
            </p>
          </div>
        )}
        <div className="campo">
          <label htmlFor="codigo-totp">Código de 6 dígitos</label>
          <input
            id="codigo-totp"
            className="codigo-input"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={7}
            value={codigo}
            onChange={(e) => setCodigo(e.target.value)}
            aria-describedby={error ? 'error-ingreso' : undefined}
          />
        </div>
        <button type="submit" className="boton ancho" disabled={ocupado}>
          {ocupado ? 'Verificando…' : 'Ingresar'}
        </button>
        <button
          type="button"
          className="boton-enlace"
          onClick={() => {
            setPaso({ tipo: 'contrasena' })
            setError(null)
            setCodigo('')
          }}
        >
          Volver a la contraseña
        </button>
      </form>
    </div>
  )
}
