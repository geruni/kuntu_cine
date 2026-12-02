// Paso 4 del flujo de compra (E12 §2): Yape o tarjeta. El navegador tokeniza en la pasarela
// (E08 §5.1) y manda solo el token con `POST /compras/{id}/pagos` e `Idempotency-Key`.
//
// La clave se genera al entrar y se guarda en sessionStorage con el token: un reintento tras un
// error de red o una recarga manda exactamente lo mismo, así que nunca cobra dos veces. Solo un
// rechazo trae una clave nueva. Un `202` lleva a "Estamos confirmando tu pago" (paso 5), que
// nunca vuelve a mostrar el botón de pagar.
import './compra.css'

import { useCallback, useRef, useState, type FormEvent, type InputHTMLAttributes } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router'

import { api, ErrorApi, SinConexion } from '../../../api/cliente'
import { tokenizar } from '../../../api/pasarela'
import type { Compra } from '../../../api/tipos'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { hora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { agregarEntradas } from '../../../sin_conexion/entradas'
import { BarraApartado } from './BarraApartado'
import {
  CAMPOS_PAGO,
  datosParaTokenizar,
  desenlaceDeError,
  erroresPago,
  guardarToken,
  leerEnCurso,
  olvidarPago,
  PAGO_INICIAL,
  pagoPendiente,
  renovarPago,
  vistaCompra,
  type FormularioPago,
  type PagoPendiente,
} from './logica'
import { Vencido } from './Vencido'

const OPERACIONES = ['GET /api/v1/compras/{compra_id}', 'POST /api/v1/compras/{compra_id}/pagos'] as const

const nuevaClave = () => crypto.randomUUID()
const esperar = (ms: number) => new Promise((r) => setTimeout(r, ms))

export function PasoPago() {
  const { id = '' } = useParams()
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <CargarCompra key={id} compraId={id} />
    </ExigeSesion>
  )
}

function CargarCompra({ compraId }: { compraId: string }) {
  // Se pide siempre al servidor: lo que trae la navegación puede estar viejo.
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/compras/{compra_id}', { ruta: { compra_id: compraId }, senal }),
    [compraId],
  )
  if (carga.estado === 'cargando') return <Esqueleto filas={3} etiqueta="Cargando tu compra" />
  if (carga.estado === 'error') return <ErrorConReintento error={carga.error} reintentar={reintentar} />
  // Pagada, en proceso o terminada: el paso 5 muestra el estado (y nunca el botón de pagar).
  if (vistaCompra(carga.datos) !== 'por_pagar') return <Navigate to={`/compra/${compraId}`} replace />
  return <Pago compra={carga.datos} />
}

interface Aviso {
  clase: 'error' | 'info'
  texto: string
}

function Pago({ compra }: { compra: Compra }) {
  const navegar = useNavigate()
  const enCurso = leerEnCurso(sessionStorage)
  const desfaseMs = enCurso?.compraId === compra.id ? enCurso.desfaseMs : 0
  const funcionId = enCurso?.funcionId ?? compra.funcion.id
  // E12 §2: la clave se genera al entrar a la pantalla (o se recupera si ya existía).
  const [pendiente, setPendiente] = useState<PagoPendiente>(() => pagoPendiente(sessionStorage, compra.id, nuevaClave))
  const [form, setForm] = useState<FormularioPago>(PAGO_INICIAL)
  const [errores, setErrores] = useState<Record<string, string>>({})
  // Un pago anterior sin respuesta: se avisa, y "Pagar" reenvía lo mismo.
  const [aviso, setAviso] = useState<Aviso | null>(() =>
    pendiente.token
      ? {
          clase: 'info',
          texto: `Tu intento anterior no terminó de confirmarse. Pulsa “Pagar ${soles(compra.total)}” para reintentarlo con los mismos datos: no se cobrará dos veces.`,
        }
      : null,
  )
  const [definitivo, setDefinitivo] = useState(false)
  const [pagando, setPagando] = useState(false)
  const [vencido, setVencido] = useState(false)
  const enVuelo = useRef(false)
  const alVencer = useCallback(() => setVencido(true), [])
  const total = soles(compra.total)
  const contexto = { apartadoHasta: compra.vence_en }
  // Una compra de reventa no pasó por el mapa ni por el paso 3: se vuelve a las ofertas.
  const deReventa = compra.origen === 'reventa'
  const volver = deReventa
    ? { a: `/funcion/${funcionId}/reventa`, texto: 'Ofertas de reventa', otraVez: 'Volver a las ofertas de reventa' }
    : { a: '/compra/entradas', texto: 'Entradas', otraVez: 'Volver a elegir asientos' }

  const cambiar = (cambio: Partial<FormularioPago>) => setForm((f) => ({ ...f, ...cambio }))

  async function enviarPago(p: PagoPendiente & { medio: NonNullable<PagoPendiente['medio']>; token: string }): Promise<void> {
    for (let vuelta = 0; ; vuelta++) {
      try {
        const r = await api.post('/api/v1/compras/{compra_id}/pagos', {
          ruta: { compra_id: compra.id },
          cabeceras: { 'Idempotency-Key': p.clave },
          cuerpo: { medio: p.medio, token: p.token },
        })
        // 200 (completada o reembolsando) o 202 (en proceso): el paso 5 sigue desde aquí. La
        // clave ya quedó registrada en el servidor; si el pago se rechaza después, habrá otra.
        olvidarPago(sessionStorage, compra.id)
        void agregarEntradas(r.entradas ?? []).catch(() => undefined)
        await navegar(`/compra/${compra.id}`, { state: { compra: r } })
        return
      } catch (e) {
        const d = desenlaceDeError(e)
        // Dos peticiones con la misma clave se cruzaron: se espera 1 s y se repite la misma.
        if (d.tipo === 'en_curso' && vuelta < 5) {
          await esperar(1000)
          continue
        }
        if (d.tipo === 'en_curso' || d.tipo === 'ver_compra') {
          await navegar(`/compra/${compra.id}`, { replace: true })
          return
        }
        if (d.tipo === 'vencido') return setVencido(true)
        if (d.tipo === 'rechazo') {
          if (d.reintentable) {
            setPendiente(renovarPago(sessionStorage, compra.id, nuevaClave))
            cambiar({ codigo: '', cvv: '' })
          } else {
            olvidarPago(sessionStorage, compra.id)
            setDefinitivo(true)
          }
          const rechazo = new ErrorApi(402, 'PAGO_RECHAZADO', null, {})
          setAviso({
            clase: 'error',
            texto: mensajeDeError(rechazo, {
              ...contexto,
              reintentable: d.reintentable,
              motivoPago: d.motivo,
              intentosRestantes: d.reintentable ? d.intentosRestantes : undefined,
            }),
          })
          return
        }
        if (d.tipo === 'misma_clave') {
          // No se sabe si llegó (o no se envió): la clave y el token se conservan.
          setAviso({ clase: 'error', texto: mensajeSinRespuesta(d.error, compra.vence_en) })
          return
        }
        setAviso({ clase: 'error', texto: mensajeDeError(e, contexto) })
        return
      }
    }
  }

  async function pagar(e: FormEvent) {
    e.preventDefault()
    if (enVuelo.current || definitivo) return
    let p = pendiente
    if (!p.token) {
      const errs = erroresPago(form, new Date())
      setErrores(errs)
      if (Object.keys(errs).length > 0) {
        setAviso({ clase: 'error', texto: 'Revisa los datos marcados e inténtalo de nuevo.' })
        // El foco va al primer campo con error: su mensaje se lee por aria-describedby (E12 §5, 3.3.1).
        const primero = CAMPOS_PAGO.find((c) => errs[c])
        if (primero) requestAnimationFrame(() => document.getElementById(`pago-${primero}`)?.focus())
        return
      }
    }
    enVuelo.current = true
    setPagando(true)
    setAviso(null)
    try {
      if (!p.token) {
        try {
          const t = await tokenizar(datosParaTokenizar(form))
          p = guardarToken(sessionStorage, compra.id, p, t.medio, t.token, t.ultimos4)
          setPendiente(p)
        } catch (err) {
          const d = desenlaceDeError(err)
          if (d.tipo === 'datos') {
            setAviso({
              clase: 'error',
              texto:
                form.medio === 'yape'
                  ? 'Yape no aceptó el celular o el código. No se hizo ningún cobro. Revísalos e inténtalo de nuevo.'
                  : 'El banco no aceptó los datos de la tarjeta. No se hizo ningún cobro. Revísalos e inténtalo de nuevo.',
            })
          } else {
            // Aún no se envió ningún pago: el mensaje del sistema de pagos caído (E12 §6).
            setAviso({ clase: 'error', texto: mensajeDeError(new ErrorApi(503, 'PASARELA_NO_DISPONIBLE', null, {}), contexto) })
          }
          return
        }
      }
      if (p.medio && p.token) await enviarPago({ ...p, medio: p.medio, token: p.token })
    } finally {
      enVuelo.current = false
      setPagando(false)
    }
  }

  if (vencido) return <Vencido funcionId={funcionId} />

  const conToken = Boolean(pendiente.token)
  const describe = (campo: string) => (errores[campo] ? `pago-${campo}-error` : undefined)
  const campo = (id: keyof FormularioPago, etiqueta: string, extra: Partial<InputHTMLAttributes<HTMLInputElement>> = {}) => (
    <div className="campo">
      <label htmlFor={`pago-${id}`}>{etiqueta}</label>
      <input
        id={`pago-${id}`}
        value={form[id]}
        aria-invalid={errores[id] ? true : undefined}
        aria-describedby={describe(id)}
        onChange={(ev) => cambiar({ [id]: ev.target.value })}
        {...extra}
      />
      {errores[id] && (
        <span id={`pago-${id}-error`} className="error-campo">
          {errores[id]}
        </span>
      )}
    </div>
  )

  return (
    <>
      <p className="meta">
        <Link to={volver.a}>‹ {volver.texto}</Link> · Paso 4 de 5
      </p>
      <Titulo texto="Pago">Paga tu compra</Titulo>
      <p className="meta">
        {'pelicula' in compra.funcion ? `${compra.funcion.pelicula.titulo} · ` : ''}
        {compra.items.map((i) => i.etiqueta).join(', ')} · Compra {compra.codigo}
      </p>

      {aviso && (
        <div className={`alerta ${aviso.clase}`} role={aviso.clase === 'error' ? 'alert' : 'status'}>
          <p>{aviso.texto}</p>
        </div>
      )}

      {definitivo ? (
        <Link to={deReventa ? volver.a : `/funcion/${funcionId}/asientos`} className="boton ancho">
          {volver.otraVez}
        </Link>
      ) : (
        <form className="formulario-compra" onSubmit={pagar} noValidate>
          {conToken ? (
            <p className="alerta info">
              Reintento con {pendiente.medio === 'yape' ? 'Yape' : `la tarjeta terminada en ${pendiente.ultimos4 ?? '····'}`}.
            </p>
          ) : (
            <>
              <fieldset className="campo medios">
                <legend>Medio de pago</legend>
                <label className="opcion-medio">
                  <input type="radio" name="medio" value="yape" checked={form.medio === 'yape'} onChange={() => cambiar({ medio: 'yape' })} />
                  Yape
                </label>
                <label className="opcion-medio">
                  <input type="radio" name="medio" value="tarjeta" checked={form.medio === 'tarjeta'} onChange={() => cambiar({ medio: 'tarjeta' })} />
                  Tarjeta de crédito o débito
                </label>
              </fieldset>
              {form.medio === 'yape' ? (
                <>
                  {campo('celular', 'Celular de Yape', { inputMode: 'numeric', autoComplete: 'tel-national', maxLength: 11 })}
                  {campo('codigo', 'Código de aprobación', { inputMode: 'numeric', autoComplete: 'one-time-code', maxLength: 6 })}
                  <p className="meta">Genera el código de aprobación en tu app de Yape.</p>
                </>
              ) : (
                <>
                  {campo('numero', 'Número de tarjeta', { inputMode: 'numeric', autoComplete: 'cc-number', maxLength: 23 })}
                  <div className="dos-columnas">
                    {campo('vencimiento', 'Vencimiento (MM/AA)', { inputMode: 'numeric', autoComplete: 'cc-exp', maxLength: 5, placeholder: 'MM/AA' })}
                    {campo('cvv', 'Código de seguridad', { inputMode: 'numeric', autoComplete: 'cc-csc', maxLength: 4 })}
                  </div>
                  {campo('titular', 'Nombre del titular', { autoComplete: 'cc-name' })}
                </>
              )}
              <p className="meta">Tus datos van directo a la pasarela de pagos; Kuntur Cines no los guarda.</p>
            </>
          )}
          {/* aria-disabled y no disabled: un botón desactivado pierde el foco y, si el pago falla,
              quien usa el teclado volvería al inicio de la página. `enVuelo` evita el doble envío. */}
          <button type="submit" className="boton ancho" aria-disabled={pagando || undefined} aria-describedby="estado-pago">
            Pagar {total}
          </button>
          <p id="estado-pago" role="status" className={pagando ? 'meta' : 'solo-lectores'}>
            {pagando ? 'Procesando tu pago. No cierres esta pantalla.' : ''}
          </p>
        </form>
      )}
      <BarraApartado venceEn={compra.vence_en} desfaseMs={desfaseMs} total={total} alVencer={alVencer} />
    </>
  )
}

/** Sin respuesta (red, 5xx o pasarela caída): qué pasó, qué pasa con los asientos y qué hacer. */
function mensajeSinRespuesta(error: unknown, venceEn: string): string {
  if (error instanceof SinConexion) {
    return `No hay conexión y no sabemos si tu pago llegó. Tus asientos siguen apartados hasta las ${hora(venceEn)} Cuando vuelva la conexión, pulsa “Pagar” otra vez: usaremos el mismo intento, así que no se cobrará dos veces.`
  }
  return mensajeDeError(error, { apartadoHasta: venceEn })
}
