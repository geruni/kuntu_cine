// Ingresar y registrarse (E12 §3, §11; E07 §3; RF-CLI-17). Sin contraseña: un código de 6
// dígitos por correo. Si el correo no tiene cuenta, el mismo código lleva al registro.
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { api, ErrorApi } from '../../api/cliente'
import type { Cuenta, DocumentoLegal } from '../../api/tipos'
import { erroresDeCampo, mensajeDeError } from '../../componentes/errores'
import { useSesion } from '../../componentes/contextoSesion'
import { admiteLlaves, crearLlave, ingresarConLlave, nombreSugerido } from '../../componentes/llaves'
import { Titulo } from '../../componentes/Titulo'
import { destinoSeguro } from './destino'

type Paso =
  | { tipo: 'correo'; aviso?: string }
  | { tipo: 'codigo'; correo: string }
  | { tipo: 'registro'; correo: string; token: string }
  | { tipo: 'ofrecer_llave'; cuenta: Cuenta }

const CLAVE_OFRECIDA = 'kc:llave-ofrecida'

/** La llave se ofrece tras ingresar con código (E10 §2.1), una vez por dispositivo. */
function convieneOfrecerLlave(cuenta: Cuenta): boolean {
  if (cuenta.tiene_passkey || !admiteLlaves()) return false
  try {
    return localStorage.getItem(CLAVE_OFRECIDA) === null
  } catch {
    return false
  }
}

function marcarOfrecida(): void {
  try {
    localStorage.setItem(CLAVE_OFRECIDA, '1')
  } catch {
    // Sin almacenamiento se volverá a ofrecer: no es grave.
  }
}

export function Ingresar() {
  const [params] = useSearchParams()
  const navegar = useNavigate()
  const { establecer } = useSesion()
  const [paso, setPaso] = useState<Paso>({ tipo: 'correo' })
  const destino = destinoSeguro(params.get('volver'))

  const terminar = (cuenta: Cuenta) => {
    establecer(cuenta)
    navegar(destino, { replace: true })
  }
  // Tras ingresar con código: la sesión ya existe; antes de seguir se ofrece crear una llave.
  const conCodigo = (cuenta: Cuenta) => {
    establecer(cuenta)
    if (convieneOfrecerLlave(cuenta)) {
      marcarOfrecida()
      setPaso({ tipo: 'ofrecer_llave', cuenta })
    } else navegar(destino, { replace: true })
  }

  if (paso.tipo === 'ofrecer_llave') {
    return <OfrecerLlave alSeguir={() => navegar(destino, { replace: true })} />
  }

  if (paso.tipo === 'registro') {
    return (
      <Registro
        correo={paso.correo}
        token={paso.token}
        alTerminar={conCodigo}
        alVencer={() =>
          setPaso({ tipo: 'correo', aviso: 'Pasó mucho tiempo desde que verificamos tu correo. Pide un código nuevo para crear tu cuenta.' })
        }
      />
    )
  }
  return (
    <>
      <Titulo texto="Ingresar">Ingresa o crea tu cuenta</Titulo>
      {paso.tipo === 'correo' ? (
        <PasoCorreo
          aviso={paso.aviso}
          alEnviar={(correo) => setPaso({ tipo: 'codigo', correo })}
          alIngresarConLlave={terminar}
        />
      ) : (
        <PasoCodigo
          correo={paso.correo}
          alCambiarCorreo={() => setPaso({ tipo: 'correo' })}
          alIngresar={conCodigo}
          alRegistrar={(token) => setPaso({ tipo: 'registro', correo: paso.correo, token })}
        />
      )}
    </>
  )
}

function Alerta({ error, id }: { error: unknown; id?: string }) {
  if (!error) return null
  return (
    <div id={id} className="alerta error" role="alert">
      {mensajeDeError(error)}
    </div>
  )
}

function PasoCorreo({
  alEnviar,
  alIngresarConLlave,
  aviso,
}: {
  alEnviar: (correo: string) => void
  alIngresarConLlave: (cuenta: Cuenta) => void
  aviso?: string
}) {
  const [correo, setCorreo] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [enviando, setEnviando] = useState(false)
  const [conLlave, setConLlave] = useState(false)

  async function usarLlave() {
    setConLlave(true)
    setError(null)
    try {
      alIngresarConLlave(await ingresarConLlave())
    } catch (err) {
      setError(err)
    } finally {
      setConLlave(false)
    }
  }

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    try {
      await api.post('/api/v1/autenticacion/codigos', { cuerpo: { correo: correo.trim() } })
      alEnviar(correo.trim())
    } catch (err) {
      setError(err)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form className="formulario" onSubmit={enviar} noValidate={false}>
      <p>Te enviaremos un código a tu correo. No necesitas contraseña.</p>
      {aviso && !error && (
        <div className="alerta info" role="status">
          {aviso}
        </div>
      )}
      <Alerta error={error} />
      <div className="campo">
        <label htmlFor="correo">Correo electrónico</label>
        <input
          id="correo"
          type="email"
          autoComplete="email webauthn"
          inputMode="email"
          required
          value={correo}
          onChange={(e) => setCorreo(e.target.value)}
        />
      </div>
      <button type="submit" className="boton ancho" disabled={enviando || conLlave}>
        {enviando ? 'Enviando…' : 'Enviarme un código'}
      </button>
      {admiteLlaves() && (
        <>
          <p className="meta" style={{ textAlign: 'center' }}>
            o, si ya creaste una llave de acceso en este dispositivo:
          </p>
          <button
            type="button"
            className="boton secundario ancho"
            disabled={enviando || conLlave}
            onClick={() => void usarLlave()}
          >
            {conLlave ? 'Esperando a tu dispositivo…' : 'Ingresar con llave de acceso'}
          </button>
        </>
      )}
    </form>
  )
}

function OfrecerLlave({ alSeguir }: { alSeguir: () => void }) {
  const [error, setError] = useState<unknown>(null)
  const [ocupado, setOcupado] = useState(false)

  async function crear() {
    setOcupado(true)
    setError(null)
    try {
      await crearLlave(nombreSugerido())
      alSeguir()
    } catch (err) {
      setError(err)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <>
      <Titulo texto="Llave de acceso">¿Quieres ingresar más rápido la próxima vez?</Titulo>
      <div className="formulario">
        <p>
          Crea una llave de acceso: ingresarás con la huella, el rostro o el bloqueo de pantalla de este dispositivo,
          sin esperar un código. Puedes quitarla cuando quieras en Mi cuenta.
        </p>
        <Alerta error={error} />
        <button type="button" className="boton ancho" disabled={ocupado} onClick={() => void crear()}>
          {ocupado ? 'Esperando a tu dispositivo…' : 'Crear llave de acceso'}
        </button>
        <button type="button" className="boton secundario ancho" disabled={ocupado} onClick={alSeguir}>
          Ahora no
        </button>
      </div>
    </>
  )
}

function PasoCodigo({
  correo,
  alCambiarCorreo,
  alIngresar,
  alRegistrar,
}: {
  correo: string
  alCambiarCorreo: () => void
  alIngresar: (cuenta: Cuenta) => void
  alRegistrar: (token: string) => void
}) {
  const [codigo, setCodigo] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  async function verificar(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    setAviso(null)
    try {
      const r = await api.post('/api/v1/autenticacion/sesiones', { cuerpo: { correo, codigo: codigo.trim() } })
      if ('registro_pendiente' in r) alRegistrar(r.token_registro)
      else alIngresar(r)
    } catch (err) {
      setError(err)
    } finally {
      setEnviando(false)
    }
  }

  async function reenviar() {
    setError(null)
    try {
      await api.post('/api/v1/autenticacion/codigos', { cuerpo: { correo } })
      setAviso('Te enviamos un código nuevo. El anterior ya no sirve.')
    } catch (err) {
      setError(err)
    }
  }

  return (
    <form className="formulario" onSubmit={verificar}>
      <p role="status">
        Enviamos un código a <strong>{correo}</strong>. Revisa también la carpeta de correo no deseado.
      </p>
      <Alerta error={error} id="error-codigo" />
      {aviso && (
        <div className="alerta info" role="status">
          {aviso}
        </div>
      )}
      <div className="campo">
        <label htmlFor="codigo">Código de 6 dígitos</label>
        <input
          id="codigo"
          className="codigo-input"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\d{6}"
          maxLength={6}
          required
          value={codigo}
          aria-invalid={error instanceof ErrorApi && error.codigo === 'CODIGO_INVALIDO'}
          aria-describedby={error ? 'error-codigo' : undefined}
          onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ''))}
        />
      </div>
      <button type="submit" className="boton ancho" disabled={enviando}>
        {enviando ? 'Verificando…' : 'Ingresar'}
      </button>
      <div className="chips envuelve">
        <button type="button" className="boton-enlace" onClick={() => void reenviar()}>
          Reenviar el código
        </button>
        <button type="button" className="boton-enlace" onClick={alCambiarCorreo}>
          Usar otro correo
        </button>
      </div>
    </form>
  )
}

interface Casillas {
  terminos: boolean
  privacidad: boolean
  marketing: boolean
  mayor: boolean
}

function Registro({
  correo,
  token,
  alTerminar,
  alVencer,
}: {
  correo: string
  token: string
  alTerminar: (cuenta: Cuenta) => void
  alVencer: () => void
}) {
  const [nombre, setNombre] = useState('')
  // E12 §11: casillas separadas y sin marcar por defecto.
  const [casillas, setCasillas] = useState<Casillas>({ terminos: false, privacidad: false, marketing: false, mayor: false })
  const [faltan, setFaltan] = useState<Record<string, string>>({})
  const [error, setError] = useState<unknown>(null)
  const [enviando, setEnviando] = useState(false)

  const marcar = (clave: keyof Casillas) => (e: { target: { checked: boolean } }) =>
    setCasillas((c) => ({ ...c, [clave]: e.target.checked }))

  async function crear(e: FormEvent) {
    e.preventDefault()
    const pendientes: Record<string, string> = {}
    if (!nombre.trim()) pendientes.nombre = 'Escribe tu nombre.'
    if (!casillas.terminos) pendientes.terminos = 'Debes aceptar los términos y condiciones.'
    if (!casillas.privacidad) pendientes.privacidad = 'Debes aceptar la política de privacidad.'
    if (!casillas.mayor) pendientes.mayor = 'Para crear una cuenta debes ser mayor de 18 años.'
    setFaltan(pendientes)
    setError(null)
    if (Object.keys(pendientes).length > 0) {
      document.getElementById('resumen-registro')?.focus()
      return
    }
    setEnviando(true)
    try {
      // Se acepta la versión vigente que se muestra en los enlaces (RF-CLI-21).
      const [terminos, privacidad] = await Promise.all(
        (['terminos', 'privacidad'] as const).map((tipo) =>
          api.get('/api/v1/documentos-legales/{tipo}', { ruta: { tipo } }) as Promise<DocumentoLegal>,
        ),
      )
      const cuenta = await api.post('/api/v1/cuentas', {
        cuerpo: {
          token_registro: token,
          nombre: nombre.trim(),
          declara_mayor_edad: true,
          consentimientos: { terminos: terminos!.version, privacidad: privacidad!.version, marketing: casillas.marketing },
        },
      })
      alTerminar(cuenta)
    } catch (err) {
      if ('token_registro' in erroresDeCampo(err)) {
        alVencer()
        return
      }
      setFaltan(erroresDeCampo(err))
      setError(err)
    } finally {
      setEnviando(false)
    }
  }

  const listaFaltan = Object.values(faltan)
  return (
    <>
      <Titulo texto="Crear cuenta">Crea tu cuenta</Titulo>
      <form className="formulario" onSubmit={crear} noValidate>
        <p>
          <strong>{correo}</strong> · verificado
        </p>
        <p className="meta">
          No te pedimos DNI. Solo lo pediremos si una compra supera S/ 700.00 o si eliges una tarifa con descuento.
        </p>
        {(listaFaltan.length > 0 || error !== null) && (
          <div id="resumen-registro" className="alerta error" role="alert" tabIndex={-1}>
            {listaFaltan.length > 0 ? (
              <ul>
                {listaFaltan.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            ) : (
              mensajeDeError(error)
            )}
          </div>
        )}
        <div className="campo">
          <label htmlFor="nombre">Nombre</label>
          <input
            id="nombre"
            autoComplete="name"
            value={nombre}
            aria-invalid={Boolean(faltan.nombre)}
            aria-describedby={faltan.nombre ? 'error-nombre' : undefined}
            onChange={(e) => setNombre(e.target.value)}
          />
          {faltan.nombre && (
            <span id="error-nombre" className="error-campo">
              {faltan.nombre}
            </span>
          )}
        </div>
        <Casilla id="terminos" marcada={casillas.terminos} alCambiar={marcar('terminos')} error={faltan.terminos}
          enlace={<Link to="/legal/terminos" target="_blank">Leer los términos y condiciones</Link>}>
          Acepto los términos y condiciones
        </Casilla>
        <Casilla id="privacidad" marcada={casillas.privacidad} alCambiar={marcar('privacidad')} error={faltan.privacidad}
          enlace={<Link to="/legal/privacidad" target="_blank">Leer la política de privacidad</Link>}>
          Acepto la política de privacidad
        </Casilla>
        <Casilla id="marketing" marcada={casillas.marketing} alCambiar={marcar('marketing')}>
          Quiero recibir estrenos y promociones por correo (opcional)
        </Casilla>
        <Casilla id="mayor" marcada={casillas.mayor} alCambiar={marcar('mayor')} error={faltan.mayor}>
          Soy mayor de 18 años
        </Casilla>
        <button type="submit" className="boton ancho" disabled={enviando}>
          {enviando ? 'Creando tu cuenta…' : 'Crear cuenta'}
        </button>
      </form>
    </>
  )
}

function Casilla({
  id,
  marcada,
  alCambiar,
  error,
  enlace,
  children,
}: {
  id: string
  marcada: boolean
  alCambiar: (e: { target: { checked: boolean } }) => void
  error?: string
  enlace?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="casilla">
      <input
        id={id}
        type="checkbox"
        checked={marcada}
        onChange={alCambiar}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `error-${id}` : undefined}
      />
      <label htmlFor={id}>{children}</label>
      {enlace && <span className="enlace-doc">{enlace}</span>}
      {error && (
        <span id={`error-${id}`} className="error-campo enlace-doc">
          {error}
        </span>
      )}
    </div>
  )
}
