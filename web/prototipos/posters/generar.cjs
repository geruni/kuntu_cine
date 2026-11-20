// Fotografía cada póster de posters.html (600 × 900) y deja un PNG por alias en la carpeta indicada.
// Uso (desde pruebas/e2e, donde está Playwright):
//   node ../../web/prototipos/posters/generar.cjs http://127.0.0.1:5180/prototipos/posters/posters.html <carpeta>
// Luego `convertir.py` pasa los PNG a WebP en web/public/posters/.
const path = require('path')
const { chromium } = require(path.join(process.cwd(), 'node_modules/@playwright/test'))

;(async () => {
  const [url, salida] = process.argv.slice(2)
  const b = await chromium.launch()
  const p = await b.newPage({ viewport: { width: 1400, height: 1000 }, deviceScaleFactor: Number(process.argv[4] || 1) })
  await p.goto(url)
  await p.evaluate(() => document.fonts.ready)
  await p.waitForFunction(() => [...document.images].every((i) => i.complete && i.naturalWidth > 0))
  for (const id of await p.$$eval('.poster', (els) => els.map((e) => e.id))) {
    await p.locator('#' + id).screenshot({ path: path.join(salida, id + '.png') })
    console.log(id)
  }
  await b.close()
})().catch((e) => { console.error(e); process.exit(1) })
