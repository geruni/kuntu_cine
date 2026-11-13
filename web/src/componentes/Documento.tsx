// Muestra el Markdown simple de los documentos legales sin insertar HTML: todo pasa por
// React como texto.
import type { ReactNode } from 'react'

import type { Bloque } from './markdown'

export function TextoMarkdown({ bloques }: { bloques: Bloque[] }): ReactNode {
  return bloques.map((b, i) => {
    if (b.tipo === 'titulo') return b.nivel <= 2 ? <h2 key={i}>{b.texto}</h2> : <h3 key={i}>{b.texto}</h3>
    if (b.tipo === 'parrafo') return <p key={i}>{b.texto}</p>
    const Lista = b.ordenada ? 'ol' : 'ul'
    return (
      <Lista key={i}>
        {b.items.map((t, j) => (
          <li key={j}>{t}</li>
        ))}
      </Lista>
    )
  })
}
