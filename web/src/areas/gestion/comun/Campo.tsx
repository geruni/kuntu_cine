// Campo de formulario de gestión con la clase `.campo` de base.css: etiqueta (`<label>`), ayuda y el
// error junto al campo con `aria-describedby` (E12 §5, 3.3.1). La etiqueta puede quedar solo para
// lectores de pantalla dentro de una tabla, donde el encabezado de la columna ya la muestra.
import type { HTMLInputTypeAttribute } from 'react'

export function Campo({
  id,
  etiqueta,
  valor,
  alCambiar,
  error,
  ayuda,
  tipo = 'text',
  modo,
  oculta = false,
  enTabla = false,
  deshabilitado = false,
  requerido = false,
  maximo,
  autocompletar = 'off',
  paso,
}: {
  id: string
  etiqueta: string
  valor: string
  alCambiar: (valor: string) => void
  error?: string
  ayuda?: string
  tipo?: HTMLInputTypeAttribute
  modo?: 'decimal' | 'numeric' | 'email' | 'text'
  oculta?: boolean
  enTabla?: boolean
  deshabilitado?: boolean
  requerido?: boolean
  maximo?: number
  autocompletar?: string
  /** `step` de un campo de fecha u hora (1 = con segundos). */
  paso?: number
}) {
  const describe = [error ? `${id}-error` : null, ayuda ? `${id}-ayuda` : null].filter(Boolean).join(' ') || undefined
  return (
    <div className={enTabla ? 'campo campo-tabla-gestion' : 'campo'}>
      <label htmlFor={id} className={oculta ? 'solo-lectores' : undefined}>
        {etiqueta}
      </label>
      <input
        id={id}
        type={tipo}
        inputMode={modo}
        value={valor}
        onChange={(e) => alCambiar(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describe}
        disabled={deshabilitado}
        required={requerido}
        maxLength={maximo}
        autoComplete={autocompletar}
        step={paso}
      />
      {ayuda && (
        <span id={`${id}-ayuda`} className="ayuda">
          {ayuda}
        </span>
      )}
      {error && (
        <span id={`${id}-error`} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}

export function AreaTexto({
  id,
  etiqueta,
  valor,
  alCambiar,
  error,
  ayuda,
  maximo,
}: {
  id: string
  etiqueta: string
  valor: string
  alCambiar: (valor: string) => void
  error?: string
  ayuda?: string
  maximo?: number
}) {
  const describe = [error ? `${id}-error` : null, ayuda ? `${id}-ayuda` : null].filter(Boolean).join(' ') || undefined
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <textarea
        id={id}
        value={valor}
        maxLength={maximo}
        onChange={(e) => alCambiar(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describe}
      />
      {ayuda && (
        <span id={`${id}-ayuda`} className="ayuda">
          {ayuda}
        </span>
      )}
      {error && (
        <span id={`${id}-error`} className="error-campo">
          {error}
        </span>
      )}
    </div>
  )
}

/** Grupo de casillas (días, sedes, formatos) con su leyenda. */
export function Casillas<T extends string | number>({
  leyenda,
  opciones,
  elegidas,
  alCambiar,
  ayuda,
  deshabilitado = false,
}: {
  leyenda: string
  opciones: { valor: T; texto: string }[]
  elegidas: T[]
  alCambiar: (elegidas: T[]) => void
  ayuda?: string
  deshabilitado?: boolean
}) {
  return (
    <fieldset className="casillas-gestion" disabled={deshabilitado}>
      <legend>{leyenda}</legend>
      {ayuda && <p className="meta">{ayuda}</p>}
      <div className="opciones-gestion">
        {opciones.map((o) => (
          <label key={String(o.valor)}>
            <input
              type="checkbox"
              checked={elegidas.includes(o.valor)}
              onChange={(e) =>
                alCambiar(e.target.checked ? [...elegidas, o.valor] : elegidas.filter((x) => x !== o.valor))
              }
            />
            {o.texto}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
