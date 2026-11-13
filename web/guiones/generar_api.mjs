// Genera el cliente tipado a partir de docs/api/openapi.json (E03 §10, E04):
//   src/api/esquema.d.ts  rutas, parametros y cuerpos de entrada (openapi-typescript)
//   src/api/acceso.ts     acceso de cada operacion segun x-kc-acceso (duda 48)
// Se ejecuta con `pnpm api`; `make openapi` lo llama despues de exportar el esquema.
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import openapiTS, { astToString } from 'openapi-typescript'

const aqui = dirname(fileURLToPath(import.meta.url))
const web = resolve(aqui, '..')
const origen = resolve(web, '..', 'docs', 'api', 'openapi.json')
const esquema = JSON.parse(readFileSync(origen, 'utf-8'))

const cabecera = '// Generado por guiones/generar_api.mjs desde docs/api/openapi.json. No se edita a mano.\n'

const ast = await openapiTS(esquema)
writeFileSync(resolve(web, 'src/api/esquema.d.ts'), cabecera + astToString(ast))

const metodos = ['get', 'post', 'put', 'patch', 'delete']
const filas = []
for (const ruta of Object.keys(esquema.paths).sort()) {
  for (const metodo of metodos) {
    const op = esquema.paths[ruta][metodo]
    if (!op) continue
    const acceso = op['x-kc-acceso']
    if (typeof acceso !== 'string') throw new Error(`${metodo.toUpperCase()} ${ruta} no declara x-kc-acceso`)
    filas.push(`  '${metodo.toUpperCase()} ${ruta}': '${acceso}',`)
  }
}
writeFileSync(
  resolve(web, 'src/api/acceso.ts'),
  `${cabecera}export const ACCESO = {\n${filas.join('\n')}\n} as const satisfies Record<string, string>\n\nexport type Operacion = keyof typeof ACCESO\n`,
)
console.log(`cliente tipado: ${filas.length} operaciones`)
