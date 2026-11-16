// Cobro en taquilla (E12 §3; E07 §6.3; RF-TAQ-02): efectivo, Yape o tarjeta. El cuerpo lleva solo
// el medio y el monto recibido (o el token): el total y el vuelto los calcula el servidor. Cada
// cobro usa la `Idempotency-Key` guardada para su compra; un reintento manda la misma.
import { useEffect, useId, useState, type FormEvent } from 'react'

import { api } from '../../api/cliente'
import { tokenizar } from '../../api/pasarela'
import type { Compra, CompraPagada } from '../../api/tipos'
import { MENSAJE_PAGO_EN_PROCESO } from '../../componentes/errores'
import { soles } from '../../componentes/formatos'
import { datosParaTokenizar, erroresPago, esFinal, PAGO_INICIAL, vistaCompra, type FormularioPago } from '../cliente/compra/logica'
import {
  cobroPendiente,
  desenlaceCobro,
  fijarCuerpo,
  mensajeCobro,
  mensajeVenta,
  ErrorMostrado,
  normalizarMonto,
  olvidarCobro,
  renovarCobro,
  soltarCuerpo,
  tokenReutilizable,
  type CuerpoCobro,
} from './logica'

type Medio = 'efectivo' | 'yape' | 'tarjeta'

export interface PropsCobro {
  /** La compra ya creada, o null si `preparar` la creará al cobrar. */
  compra: Compra | null
  /** Deja lista la compra (apartar y crearla si hace falta) y la devuelve. */
  preparar: () => Promise<Compra>
  alCompletar: (c: CompraPagada) => void
  /** La compra terminó sin entradas (rechazo definitivo, vencida, devolución): otra venta. */
  alTerminar: (mensaje: string) => void
  /** Prefijo de los id; la venta usa "taq" para que los atajos F7 y F8 los encuentren. */
  prefijo?: string
  atajos?: boolean
  deshabilitado?: boolean
}

const nuevaClave = () => crypto.randomUUID()

export function Cobro({ compra, preparar, alCompletar, alTerminar, prefijo, atajos = false, deshabilitado = false }: PropsCobro) {
  const propio = useId().replace(/:/g, '')
  const id = prefijo ?? `cobro-${propio}`
  const [medio, setMedio] = useState<Medio>('efectivo')
  const [monto, setMonto] = useState('')
  const [pago, setPago] = useState<FormularioPago>(PAGO_INICIAL)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<{ clase: 'error' | 'info'; texto: string } | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [confirmando, setConfirmando] = useState<Compra | null>(null)

  // 202 o pago en proceso: el canal `compra:<id>` es solo del cliente dueño (E08 §3.1), así que la
  // taquilla consulta la compra cada 3 s hasta que el resultado llegue. Nunca se da por rechazado.
  useEffect(() => {
    if (!confirmando) return
    let vigente = true
    const vuelta = setInterval(() => {
      api.get('/api/v1/compras/{compra_id}', { ruta: { compra_id: confirmando.id } }).then(
        (c) => {
          if (vigente && esFinal(vistaCompra(c))) {
            setConfirmando(null)
            atender(c)
          }
        },
        () => {
          // Sin respuesta: se vuelve a consultar en la próxima vuelta.
        },
      )
    }, 3000)
    return () => {
      vigente = false
      clearInterval(vuelta)
    }
    // `atender` usa las props del momento; basta con reaccionar a la compra que se espera.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [confirmando])

  function atender(r: CompraPagada) {
    switch (vistaCompra(r)) {
      case 'completada':
        olvidarCobro(sessionStorage, r.id)
        setAviso(null)
        setMonto('')
        setPago(PAGO_INICIAL)
        alCompletar(r)
        return
      case 'confirmando':
        setAviso({ clase: 'info', texto: MENSAJE_PAGO_EN_PROCESO })
        setConfirmando(r)
        return
      case 'por_pagar':
        setAviso({ clase: 'error', texto: 'El cobro no quedó registrado. Los asientos siguen apartados. Vuelve a cobrar.' })
        return
      case 'reembolsando':
      case 'reembolsada':
        olvidarCobro(sessionStorage, r.id)
        alTerminar(
          'El pago se aprobó, pero no se pudieron emitir las entradas. El dinero se devolverá por el mismo medio y los asientos quedaron libres.',
        )
        return
      case 'fallida':
      case 'expirada':
        olvidarCobro(sessionStorage, r.id)
        alTerminar('La compra ya no se puede cobrar. No se cobró nada y los asientos quedaron libres. Empieza otra venta.')
        return
    }
  }

  async function cobrar(e?: FormEvent) {
    e?.preventDefault()
    if (ocupado || confirmando || deshabilitado) return
    const recibido = medio === 'efectivo' ? normalizarMonto(monto) : null
    const errs: Record<string, string> =
      medio === 'efectivo'
        ? recibido
          ? {}
          : { monto: 'Escribe el monto recibido, por ejemplo 50.00.' }
        : erroresPago({ ...pago, medio }, new Date())
    setErrores(errs)
    if (Object.keys(errs).length > 0) {
      setAviso({ clase: 'error', texto: 'Revisa los datos marcados. No se cobró nada.' })
      return
    }
    setOcupado(true)
    setAviso(null)
    let lista: Compra
    try {
      lista = await preparar()
    } catch (err) {
      setAviso({ clase: 'error', texto: err instanceof ErrorMostrado ? err.message : mensajeVenta(err) })
      setOcupado(false)
      return
    }
    try {
      let p = cobroPendiente(sessionStorage, lista.id, nuevaClave)
      let cuerpo: CuerpoCobro
      if (medio === 'efectivo') cuerpo = { medio, monto_recibido: recibido! }
      else {
        // Los datos del medio van solo a la pasarela; aquí queda el token (E08 §5.1).
        const token = tokenReutilizable(p, medio) ?? (await tokenizar(datosParaTokenizar({ ...pago, medio }))).token
        cuerpo = { medio, token }
      }
      p = fijarCuerpo(sessionStorage, lista.id, p, cuerpo)
      const r = await api.post('/api/v1/compras/{compra_id}/pagos', {
        ruta: { compra_id: lista.id },
        cuerpo,
        cabeceras: { 'Idempotency-Key': p.clave },
      })
      atender(r)
    } catch (err) {
      const d = desenlaceCobro(err)
      const texto = mensajeCobro(d, err, lista)
      switch (d.tipo) {
        case 'corregir':
          soltarCuerpo(sessionStorage, lista.id, cobroPendiente(sessionStorage, lista.id, nuevaClave))
          if (d.campo === 'monto_recibido') setErrores({ monto: 'No alcanza el total.' })
          setAviso({ clase: 'error', texto })
          break
        case 'rechazo':
          if (d.reintentable) {
            renovarCobro(sessionStorage, lista.id, nuevaClave)
            setAviso({ clase: 'error', texto })
          } else {
            olvidarCobro(sessionStorage, lista.id)
            alTerminar(texto)
          }
          break
        case 'vencido':
          olvidarCobro(sessionStorage, lista.id)
          alTerminar(texto)
          break
        case 'ver_compra':
          try {
            atender(await api.get('/api/v1/compras/{compra_id}', { ruta: { compra_id: lista.id } }))
          } catch {
            setAviso({ clase: 'error', texto })
          }
          break
        default:
          setAviso({ clase: 'error', texto })
      }
    } finally {
      setOcupado(false)
    }
  }

  const campo = (nombre: keyof FormularioPago, etiqueta: string, extra: Record<string, string> = {}) => (
    <div className="campo">
      <label htmlFor={`${id}-${nombre}`}>{etiqueta}</label>
      <input
        id={`${id}-${nombre}`}
        value={pago[nombre]}
        onChange={(ev) => setPago({ ...pago, [nombre]: ev.target.value })}
        aria-invalid={errores[nombre] ? true : undefined}
        aria-describedby={errores[nombre] ? `${id}-${nombre}-error` : undefined}
        autoComplete="off"
        {...extra}
      />
      {errores[nombre] && (
        <p className="error-campo" id={`${id}-${nombre}-error`}>
          {errores[nombre]}
        </p>
      )}
    </div>
  )

  const bloqueado = ocupado || confirmando !== null
  return (
    <form className="cobro" onSubmit={(ev) => void cobrar(ev)} noValidate aria-labelledby={`${id}-titulo`}>
      <h3 id={`${id}-titulo`}>Cobro</h3>
      <p className="total-cobro" aria-live="polite">
        {compra ? (
          <>
            Total a cobrar: <strong className="precio">{soles(compra.total)}</strong>
          </>
        ) : (
          'El total aparece al apartar los asientos y elegir sus tipos.'
        )}
      </p>
      <fieldset className="medios-taquilla">
        <legend>Medio de pago</legend>
        {(
          [
            ['efectivo', 'Efectivo'],
            ['yape', 'Yape'],
            ['tarjeta', 'Tarjeta'],
          ] as const
        ).map(([valor, texto]) => (
          <label key={valor} className="opcion">
            <input
              type="radio"
              name={`${id}-medio`}
              value={valor}
              checked={medio === valor}
              onChange={() => {
                setMedio(valor)
                setErrores({})
              }}
              disabled={bloqueado}
            />
            {texto}
          </label>
        ))}
      </fieldset>
      {medio === 'efectivo' && (
        <div className="campo">
          <label htmlFor={`${id}-monto`}>Monto recibido</label>
          <input
            id={`${id}-monto`}
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={monto}
            onChange={(ev) => setMonto(ev.target.value)}
            aria-invalid={errores.monto ? true : undefined}
            aria-describedby={`${id}-monto-ayuda${errores.monto ? ` ${id}-monto-error` : ''}`}
            aria-keyshortcuts={atajos ? 'F7' : undefined}
            disabled={bloqueado}
          />
          <p className="ayuda" id={`${id}-monto-ayuda`}>
            El vuelto lo calcula el sistema al cobrar.
          </p>
          {errores.monto && (
            <p className="error-campo" id={`${id}-monto-error`}>
              {errores.monto}
            </p>
          )}
        </div>
      )}
      {medio === 'yape' && (
        <>
          {campo('celular', 'Celular de Yape', { inputMode: 'numeric' })}
          {campo('codigo', 'Código de aprobación de Yape', { inputMode: 'numeric' })}
        </>
      )}
      {medio === 'tarjeta' && (
        <>
          {campo('numero', 'Número de la tarjeta', { inputMode: 'numeric' })}
          {campo('vencimiento', 'Vencimiento (MM/AA)', { inputMode: 'numeric' })}
          {campo('cvv', 'Código de seguridad', { inputMode: 'numeric' })}
          {campo('titular', 'Titular de la tarjeta')}
        </>
      )}
      {aviso && (
        <p className={`alerta ${aviso.clase}`} role={aviso.clase === 'error' ? 'alert' : 'status'}>
          {aviso.texto}
        </p>
      )}
      <button
        type="submit"
        id={`${id}-cobrar`}
        className="boton ancho"
        disabled={bloqueado || deshabilitado}
        aria-keyshortcuts={atajos ? 'F8' : undefined}
      >
        {ocupado ? 'Cobrando…' : confirmando ? 'Esperando la confirmación…' : 'Cobrar'}
      </button>
    </form>
  )
}
