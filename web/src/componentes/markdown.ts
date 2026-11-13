// Lector del Markdown simple de los documentos legales: títulos, párrafos y listas.

export type Bloque =
  | { tipo: 'titulo'; nivel: number; texto: string }
  | { tipo: 'parrafo'; texto: string }
  | { tipo: 'lista'; ordenada: boolean; items: string[] }

export function leerMarkdown(md: string): Bloque[] {
  const bloques: Bloque[] = []
  for (const trozo of md.replace(/\r\n/g, '\n').split(/\n\s*\n/)) {
    const lineas = trozo.split('\n').filter((l) => l.trim() !== '')
    if (lineas.length === 0) continue
    const titulo = /^(#{1,3})\s+(.*)$/.exec(lineas[0]!)
    if (titulo && lineas.length === 1) {
      bloques.push({ tipo: 'titulo', nivel: titulo[1]!.length, texto: titulo[2]! })
      continue
    }
    const item = /^(\d+\.|[-*])\s+/
    if (item.test(lineas[0]!)) {
      const ordenada = /^\d+\./.test(lineas[0]!)
      const items: string[] = []
      for (const l of lineas) {
        if (item.test(l)) items.push(l.replace(item, '').trim())
        else if (items.length > 0) items[items.length - 1] += ` ${l.trim()}`
      }
      bloques.push({ tipo: 'lista', ordenada, items })
      continue
    }
    bloques.push({ tipo: 'parrafo', texto: lineas.map((l) => l.trim()).join(' ') })
  }
  return bloques
}
