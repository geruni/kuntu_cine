// Entradas para mostrar o imprimir (E12 §3 "Imprimir o mostrar QR"). Al imprimir, la hoja muestra
// solo este bloque (taquilla.css, @media print): el código de la compra, cada entrada y su QR. Sin
// datos personales: ni correo de entrega, ni documento, ni el nombre del cajero.
import { useRef } from 'react'

import type { Compra } from '../../api/tipos'
import { diaYHora } from '../../componentes/formatos'
import { nombreTipo } from '../cliente/compra/logica'
import { Qr } from '../cliente/entradas/Qr'
import { nombreQr } from './logica'

const ESTADOS: Record<string, string> = {
  usada: 'ya se usó',
  anulada: 'anulada',
  vencida: 'vencida',
  en_reventa: 'en reventa',
}

export function EntradasImprimibles({ compra, titulo }: { compra: Compra; titulo: string }) {
  const f = 'pelicula' in compra.funcion ? compra.funcion : null
  const bloque = useRef<HTMLElement>(null)
  // Si en pantalla hay dos compras (la venta y una búsqueda), se imprime solo la del botón.
  const imprimir = () => {
    const el = bloque.current
    if (!el) return
    el.classList.add('imprimir-esto')
    document.body.classList.add('imprimiendo')
    const limpiar = () => {
      el.classList.remove('imprimir-esto')
      document.body.classList.remove('imprimiendo')
      window.removeEventListener('afterprint', limpiar)
    }
    window.addEventListener('afterprint', limpiar)
    window.print()
  }
  return (
    <section ref={bloque} className="imprimible" aria-labelledby={`imp-${compra.id}`}>
      <h3 id={`imp-${compra.id}`}>
        {titulo} <span className="codigo-compra">{compra.codigo}</span>
      </h3>
      {f && (
        <p className="meta-impresion">
          {f.pelicula.titulo} · {diaYHora(f.inicia_en)} · {f.sede.nombre} · Sala {f.sala.numero}
        </p>
      )}
      <ul className="entradas-impresas">
        {compra.entradas.map((e) => (
          <li key={e.id} className="entrada-impresa">
            <p>
              <strong>Asiento {e.asiento_etiqueta}</strong> · {nombreTipo(e.tipo_entrada)}
              {e.requiere_documento && e.documento_texto ? ` · Presentar: ${e.documento_texto}` : ''}
            </p>
            {e.token_qr ? (
              <Qr texto={e.token_qr} etiqueta={nombreQr(e.asiento_etiqueta)} />
            ) : (
              <p className="meta">Sin QR: la entrada está {ESTADOS[e.estado] ?? e.estado}.</p>
            )}
          </li>
        ))}
      </ul>
      <p className="no-imprimir">
        <button type="button" className="boton secundario" onClick={imprimir}>
          Imprimir entradas
        </button>
      </p>
    </section>
  )
}
