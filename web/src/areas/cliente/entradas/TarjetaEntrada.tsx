// Una entrada con su QR (E12 §2 paso 5 y Mis entradas). La comparten la confirmación de la
// compra y Mis entradas, también sin conexión.
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import type { Entrada, FuncionResumen } from '../../../api/tipos'
import { diaYHora, soles } from '../../../componentes/formatos'
import { documentoDe, nombreTipo } from '../compra/logica'
import { Qr } from './Qr'

const ESTADOS: Record<string, string> = {
  vigente: 'Vigente',
  usada: 'Usada',
  anulada: 'Anulada',
  en_reventa: 'En reventa',
  revendida: 'Revendida',
  vencida: 'Vencida',
  reembolsada: 'Devuelta',
}

const conDatos = (f: Entrada['funcion']): f is FuncionResumen => 'pelicula' in f

export function TarjetaEntrada({
  entrada,
  sinConexion = false,
  conEnlace = false,
  children,
}: {
  entrada: Entrada
  sinConexion?: boolean
  /** En listas: el título lleva al detalle de la entrada. */
  conEnlace?: boolean
  /** Acciones de la entrada (revender, retirar), dentro de su tarjeta. */
  children?: ReactNode
}) {
  const f = entrada.funcion
  const documento = entrada.requiere_documento ? (entrada.documento_texto ?? documentoDe(entrada.tipo_entrada)) : null
  const titulo = `${conDatos(f) ? f.pelicula.titulo : 'Entrada'} · Asiento ${entrada.asiento_etiqueta}`
  const qr = entrada.estado === 'vigente' && entrada.token_qr ? entrada.token_qr : null
  return (
    <article className="tarjeta-entrada" aria-labelledby={`entrada-${entrada.id}`}>
      <div className="datos-entrada">
        <h3 id={`entrada-${entrada.id}`}>
          {conEnlace ? <Link to={`/entradas/${entrada.id}`}>{titulo}</Link> : titulo}
        </h3>
        {conDatos(f) && (
          <p className="meta">
            {diaYHora(f.inicia_en)} · {f.sede.nombre} · Sala {f.sala.numero}
          </p>
        )}
        <p>
          {nombreTipo(entrada.tipo_entrada)}
          {entrada.es_cortesia ? ' · Cortesía' : ` · ${soles(entrada.precio)}`} ·{' '}
          <span className={`estado-entrada ${entrada.estado}`}>{ESTADOS[entrada.estado] ?? entrada.estado}</span>
        </p>
        {entrada.codigo_compra && <p className="meta">Compra {entrada.codigo_compra}</p>}
        {documento && <p className="aviso-documento">Deberás mostrar {documento} al ingresar.</p>}
        {sinConexion && (
          <p className="meta">Mostrada sin conexión: su estado puede haber cambiado desde la última actualización.</p>
        )}
        {children}
      </div>
      {qr ? (
        <div className="marco-qr">
          <Qr texto={qr} etiqueta={`Código QR de la entrada, asiento ${entrada.asiento_etiqueta}`} />
          <p className="meta">Muestra este código en la puerta. Sube el brillo de la pantalla.</p>
        </div>
      ) : (
        entrada.estado === 'en_reventa' && <p className="meta">Mientras esté en reventa, la entrada no muestra su QR.</p>
      )}
    </article>
  )
}
