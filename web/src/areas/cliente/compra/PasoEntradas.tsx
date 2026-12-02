// Paso 3 del flujo de compra (E12 §2): el tipo de cada entrada y el comprobante. Crea la compra
// con `POST /compras`; los precios los pone el servidor (RN-16), aquí solo se muestran.
import './compra.css'

import { useCallback, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { api, ErrorApi } from '../../../api/cliente'
import type { Apartado } from '../../../api/tipos'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { soles, solesDeCentimos } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { BarraApartado } from './BarraApartado'
import {
  COMPROBANTE_INICIAL,
  documentoDe,
  eleccionInicial,
  erroresComprobante,
  guardarEleccion,
  guardarEnCurso,
  leerEleccion,
  leerEnCurso,
  MONTO_DNI_CENTIMOS,
  nombreTipo,
  pedidoCompra,
  totalCentimos,
  type CompraEnCurso,
  type FormularioComprobante,
} from './logica'
import { Vencido } from './Vencido'

const OPERACIONES = ['GET /api/v1/apartados/{apartado_id}', 'POST /api/v1/compras'] as const

export function PasoEntradas() {
  const enCurso = leerEnCurso(sessionStorage)
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      {enCurso ? (
        <CargarApartado key={enCurso.apartadoId} enCurso={enCurso} />
      ) : (
        <>
          <Titulo texto="Entradas">Elige tus entradas</Titulo>
          <Vacio titulo="No tienes asientos apartados">
            <p>Elige una película y un horario para apartar tus asientos.</p>
            <Link to="/" className="boton">
              Ir a la cartelera
            </Link>
          </Vacio>
        </>
      )}
    </ExigeSesion>
  )
}

function CargarApartado({ enCurso }: { enCurso: CompraEnCurso }) {
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/apartados/{apartado_id}', { ruta: { apartado_id: enCurso.apartadoId }, senal }),
    [enCurso.apartadoId],
  )
  if (carga.estado === 'cargando') return <Esqueleto filas={3} etiqueta="Cargando tus asientos apartados" />
  if (carga.estado === 'error') {
    if (carga.error instanceof ErrorApi && carga.error.codigo === 'NO_ENCONTRADO') return <Vencido funcionId={enCurso.funcionId} />
    return <ErrorConReintento error={carga.error} reintentar={reintentar} />
  }
  if (carga.datos.estado !== 'activo' && !enCurso.compraId) return <Vencido funcionId={enCurso.funcionId} />
  return <Formulario apartado={carga.datos} enCurso={enCurso} />
}

function Formulario({ apartado, enCurso }: { apartado: Apartado; enCurso: CompraEnCurso }) {
  const navegar = useNavigate()
  const previa = leerEleccion(sessionStorage)
  const [tipos, setTipos] = useState(() => eleccionInicial(apartado, previa?.tipos))
  const [comprobante, setComprobante] = useState<FormularioComprobante>(() =>
    previa ? { ...COMPROBANTE_INICIAL, ...previa.comprobante } : COMPROBANTE_INICIAL,
  )
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<string | null>(null)
  const [dniPedido, setDniPedido] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [vencido, setVencido] = useState(false)
  const alVencer = useCallback(() => setVencido(true), [])

  const total = totalCentimos(apartado, tipos)
  const pideDni = comprobante.tipo === 'boleta' && (dniPedido || total > MONTO_DNI_CENTIMOS)

  const recordar = (t: Record<string, string>, c: FormularioComprobante) =>
    guardarEleccion(sessionStorage, {
      apartadoId: apartado.id,
      tipos: t,
      comprobante: { tipo: c.tipo, ruc: c.ruc, razonSocial: c.razonSocial },
    })

  function cambiarTipo(asientoId: string, tipo: string) {
    const t = { ...tipos, [asientoId]: tipo }
    setTipos(t)
    recordar(t, comprobante)
  }

  function cambiarComprobante(cambio: Partial<FormularioComprobante>) {
    const c = { ...comprobante, ...cambio }
    setComprobante(c)
    recordar(tipos, c)
  }

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (enviando) return
    const errs = erroresComprobante(comprobante, pideDni)
    setErrores(errs)
    setAviso(null)
    if (Object.keys(errs).length > 0) return
    setEnviando(true)
    try {
      const compra = await api.post('/api/v1/compras', { cuerpo: pedidoCompra(apartado, tipos, comprobante) })
      guardarEnCurso(sessionStorage, { ...enCurso, compraId: compra.id })
      await navegar(`/compra/${compra.id}/pago`, { state: { compra } })
    } catch (err) {
      if (err instanceof ErrorApi) {
        if (err.codigo === 'APARTADO_VENCIDO') return setVencido(true)
        if (err.codigo === 'DOCUMENTO_REQUERIDO') {
          setDniPedido(true)
          setErrores({ dni: 'Para una boleta de este monto necesitamos tu DNI.' })
          return
        }
        if (err.codigo === 'ESTADO_INVALIDO') {
          setAviso('Ya empezaste la compra de estos asientos. Revisa su estado en tu historial de compras.')
          return
        }
        if (err.codigo === 'VALIDACION') {
          const campos = erroresDeCampo(err)
          const propios: Record<string, string> = {}
          for (const [campo, texto] of Object.entries(campos)) {
            const corto = campo.split('.').pop() ?? campo
            if (['dni', 'ruc', 'razon_social'].includes(corto)) propios[corto] = texto
          }
          setErrores(propios)
        }
      }
      setAviso(mensajeDeError(err))
    } finally {
      setEnviando(false)
    }
  }

  if (vencido) return <Vencido funcionId={apartado.funcion_id} />

  if (enCurso.compraId) {
    return (
      <>
        <Cabecera enCurso={enCurso} />
        <div className="alerta info" role="status">
          <p>Ya elegiste tus entradas para estos asientos. Continúa con el pago antes de que venza el tiempo.</p>
        </div>
        <Link to={`/compra/${enCurso.compraId}/pago`} className="boton ancho">
          Ir al pago
        </Link>
      </>
    )
  }

  const listaErrores = Object.entries(errores)
  return (
    <>
      <Cabecera enCurso={enCurso} />
      <form className="formulario-compra" onSubmit={enviar} noValidate aria-describedby={listaErrores.length ? 'resumen-errores' : undefined}>
        {listaErrores.length > 0 && (
          <div id="resumen-errores" className="alerta error" role="alert">
            <p>Revisa {listaErrores.length === 1 ? 'este dato' : 'estos datos'}:</p>
            <ul>
              {listaErrores.map(([campo, texto]) => (
                <li key={campo}>
                  <a href={`#campo-${campo}`}>{texto}</a>
                </li>
              ))}
            </ul>
          </div>
        )}
        {aviso && (
          <div className="alerta error" role="alert">
            <p>{aviso}</p>
          </div>
        )}

        <section className="seccion" aria-labelledby="titulo-tipos">
          <h2 id="titulo-tipos">Tipo de cada entrada</h2>
          <ul className="lista-items">
            {apartado.asientos.map((a) => {
              const tipo = tipos[a.asiento_id] ?? a.tipos_permitidos[0] ?? 'adulto'
              const documento = documentoDe(tipo)
              const idCampo = `tipo-${a.asiento_id}`
              return (
                <li key={a.asiento_id} className="item-entrada">
                  <div className="campo">
                    <label htmlFor={idCampo}>Asiento {a.etiqueta}</label>
                    <select
                      id={idCampo}
                      value={tipo}
                      onChange={(e) => cambiarTipo(a.asiento_id, e.target.value)}
                      aria-describedby={documento ? `${idCampo}-doc` : undefined}
                    >
                      {a.tipos_permitidos.map((t) => (
                        <option key={t} value={t}>
                          {nombreTipo(t)} · {a.precios_por_tipo[t] ? soles(a.precios_por_tipo[t]) : '—'}
                        </option>
                      ))}
                    </select>
                    {documento && (
                      <span id={`${idCampo}-doc`} className="aviso-documento">
                        Deberás mostrar {documento} al ingresar.
                      </span>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        </section>

        <section className="seccion" aria-labelledby="titulo-comprobante">
          <h2 id="titulo-comprobante">Comprobante</h2>
          <p className="meta">Te enviaremos una boleta electrónica a tu correo.</p>
          <label className="casilla">
            <input
              type="checkbox"
              checked={comprobante.tipo === 'factura'}
              onChange={(e) => cambiarComprobante({ tipo: e.target.checked ? 'factura' : 'boleta' })}
            />
            <span>Necesito factura</span>
          </label>
          {comprobante.tipo === 'factura' ? (
            <>
              <Campo id="ruc" etiqueta="RUC" valor={comprobante.ruc} error={errores.ruc} modo="numeric" largo={11}
                cambiar={(v) => cambiarComprobante({ ruc: v })} />
              <Campo id="razon_social" etiqueta="Razón social" valor={comprobante.razonSocial} error={errores.razon_social}
                autocompletar="organization" cambiar={(v) => cambiarComprobante({ razonSocial: v })} />
            </>
          ) : (
            pideDni && (
              <Campo id="dni" etiqueta="DNI" ayuda="Lo pide SUNAT para boletas de más de S/ 700." valor={comprobante.dni}
                error={errores.dni} modo="numeric" largo={8} cambiar={(v) => cambiarComprobante({ dni: v })} />
            )
          )}
        </section>

        <button type="submit" className="boton ancho" aria-disabled={enviando || undefined}>
          {enviando ? 'Guardando tus entradas…' : 'Continuar al pago'}
        </button>
      </form>
      <BarraApartado venceEn={apartado.vence_en} desfaseMs={enCurso.desfaseMs} total={solesDeCentimos(total)} alVencer={alVencer} />
    </>
  )
}

function Cabecera({ enCurso }: { enCurso: CompraEnCurso }) {
  return (
    <>
      <p className="meta">
        <Link to={`/funcion/${enCurso.funcionId}/asientos`}>‹ Asientos</Link> · Paso 3 de 5
      </p>
      <Titulo texto="Entradas">Elige tus entradas</Titulo>
      {enCurso.titulo && <p className="meta">{enCurso.titulo}</p>}
    </>
  )
}

function Campo({
  id,
  etiqueta,
  valor,
  error,
  ayuda,
  modo,
  largo,
  autocompletar = 'off',
  cambiar,
}: {
  id: string
  etiqueta: string
  valor: string
  error?: string
  ayuda?: string
  modo?: 'numeric'
  largo?: number
  autocompletar?: string
  cambiar: (v: string) => void
}) {
  const describe = [ayuda ? `campo-${id}-ayuda` : null, error ? `campo-${id}-error` : null].filter(Boolean).join(' ')
  return (
    <div className="campo">
      <label htmlFor={`campo-${id}`}>{etiqueta}</label>
      {ayuda && (
        <span id={`campo-${id}-ayuda`} className="ayuda">
          {ayuda}
        </span>
      )}
      <input
        id={`campo-${id}`}
        value={valor}
        inputMode={modo}
        maxLength={largo}
        autoComplete={autocompletar}
        aria-invalid={error ? true : undefined}
        aria-describedby={describe || undefined}
        onChange={(e) => cambiar(e.target.value)}
      />
      {error && (
        <span id={`campo-${id}-error`} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}
