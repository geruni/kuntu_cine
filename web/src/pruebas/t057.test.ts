// T-057: accesibilidad (E12 §5: "paleta verificada", 1.4.3 y 1.4.11; 3.3.1 errores).
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { CAMPOS_PAGO, erroresPago, PAGO_INICIAL } from '../areas/cliente/compra/logica'

const css = readFileSync(fileURLToPath(new URL('../estilos/base.css', import.meta.url)), 'utf-8')

/** Los tokens de color de `:root` (solo los hex de 6 cifras; los demás son alias o sombras). */
function tokens(): Record<string, string> {
  const inicio = css.indexOf(':root {')
  const raiz = css.slice(inicio, css.indexOf('}', inicio))
  return Object.fromEntries([...raiz.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\b/g)].map((m) => [m[1], m[2]]))
}

function luminancia(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }) as [number, number, number]
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contraste(a: string, b: string): number {
  const [x, y] = [luminancia(a), luminancia(b)].sort((p, q) => q - p) as [number, number]
  return (x + 0.05) / (y + 0.05)
}

describe('T-057 paleta (E12 §5, 1.4.3 y 1.4.11)', () => {
  const t = tokens()
  const par = (a: string, b: string) => {
    expect(t[a], `falta el token --${a}`).toBeDefined()
    expect(t[b], `falta el token --${b}`).toBeDefined()
    return contraste(t[a]!, t[b]!)
  }

  it.each([
    ['texto', 'fondo'],
    ['texto-2', 'fondo'],
    ['texto-2', 'canal'],
    ['texto-2', 'hueso'],
    ['oro-oscuro', 'fondo'],
    ['error', 'fondo'],
    ['error', 'error-fondo'],
    ['exito', 'fondo'],
    ['aviso', 'aviso-fondo'],
    ['accion-texto', 'accion'],
    ['oro', 'carbon'],
    ['oro', 'sala'],
    ['sala-texto', 'sala'],
    ['sala-texto-2', 'sala'],
  ])('texto --%s sobre --%s llega a 4,5:1', (a, b) => {
    expect(par(a, b)).toBeGreaterThanOrEqual(4.5)
  })

  it.each([
    ['borde-control', 'fondo'],
    ['borde-control', 'hueso'],
    ['sala-borde', 'sala'],
    ['butaca-libre-borde', 'sala'],
    ['butaca-pref-borde', 'sala'],
    ['butaca-pref-cojin', 'sala'],
    ['butaca-elegida', 'sala'],
    ['foco', 'fondo'],
    ['foco-sala', 'sala'],
  ])('borde o gráfico --%s sobre --%s llega a 3:1', (a, b) => {
    expect(par(a, b)).toBeGreaterThanOrEqual(3)
  })

  it('el oro puro no llega a 3:1 sobre la sala clara: por eso existe --oro-oscuro', () => {
    expect(par('oro', 'fondo')).toBeLessThan(3)
  })
})

describe('T-057 animación de entrada', () => {
  it('"subir" solo desplaza: sin fundido el texto nunca queda por debajo de 4,5:1', () => {
    const regla = /@keyframes subir\s*\{([^}]*)\}/.exec(css)
    expect(regla).not.toBeNull()
    expect(regla![1]).not.toMatch(/opacity/)
  })

  it('toda animación se apaga con prefers-reduced-motion', () => {
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\)\s*\{[^}]*animation: none !important/)
  })
})

describe('T-057 errores del pago (E12 §5, 3.3.1)', () => {
  it('cada campo que puede fallar tiene su lugar en el orden del foco', () => {
    const yape = erroresPago({ ...PAGO_INICIAL, medio: 'yape' }, new Date('2026-12-02T12:00:00Z'))
    const tarjeta = erroresPago({ ...PAGO_INICIAL, medio: 'tarjeta' }, new Date('2026-12-02T12:00:00Z'))
    for (const campo of [...Object.keys(yape), ...Object.keys(tarjeta)]) {
      expect(CAMPOS_PAGO as readonly string[]).toContain(campo)
    }
  })

  it('el primer error de Yape es el celular (lo primero que se ve)', () => {
    const errs = erroresPago({ ...PAGO_INICIAL, medio: 'yape' }, new Date('2026-12-02T12:00:00Z'))
    expect(CAMPOS_PAGO.find((c) => errs[c])).toBe('celular')
  })
})
