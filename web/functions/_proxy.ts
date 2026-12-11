// Reenvío de /api/* y /simulador/* a Render (T-055, E11 §3). En la nube no hay nginx: esta función
// hace lo que en la PC hace `infra/nginx/` y que la aplicación no hace por sí sola.
//
//  - mismo origen: la cookie de sesión es de primera parte (los navegadores bloquean las de terceros);
//  - tiempo límite de 15 s (E10 §9), salvo el flujo SSE; 504 con ERROR_INTERNO (duda 373);
//  - límite de cuerpo de 1 MB (el de la API es 64 KB, 1 MB en la sincronización: `limites.py`);
//  - `X-KC-Origen` = IP real del cliente (`CF-Connecting-IP`), que pisa la que mande el cliente: es
//    el origen del límite por origen de antifraude (E09 §13);
//  - `X-KC-Enviada` = instante de envío, en segundos con milésimas como `$msec` de nginx
//    (`plataforma/descarte.py`); pisa la del cliente;
//  - se descartan `X-KC-Origen-Simulado` (solo existe en los perfiles de prueba) y se pone HSTS y
//    las cabeceras de E10 §8 en toda respuesta, también en las de error.
//
// Riesgo aceptado (anotado en el avance): el servicio de Render también es alcanzable sin pasar por
// aquí, y quien lo llame directo puede escribir esas cabeceras. En `demo` no hay dinero real.

export interface EnvProxy {
  ORIGEN_API: string
  ORIGEN_SIMULADOR: string
}

const TIEMPO_LIMITE_MS = 15_000
const CUERPO_MAXIMO = 1_048_576
const RUTA_SSE = '/api/v1/eventos'

// Las de E10 §8 (infra/nginx/kc/seguridad.conf). La CSP es 'self': la tokenización pasa por
// /simulador/, así que el origen del simulador no necesita estar en connect-src.
export const CABECERAS_SEGURIDAD: Record<string, string> = {
  'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self'; manifest-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(self), microphone=(), geolocation=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
}

// Cabeceras que nunca se reenvían tal cual: las pone esta función o no deben existir en la nube.
const CABECERAS_PROPIAS = ['x-kc-origen', 'x-kc-enviada', 'x-kc-origen-simulado', 'x-forwarded-for', 'x-forwarded-proto']

function problema(estado: number, codigo: string, titulo: string, detalle: string): Response {
  const traza = crypto.randomUUID().replaceAll('-', '')
  const cuerpo = {
    type: `https://kuntur.example/errores/${codigo}`,
    title: titulo,
    status: estado,
    codigo,
    detalle,
    traza_id: traza,
    datos: {},
  }
  return conSeguridad(
    new Response(JSON.stringify(cuerpo), {
      status: estado,
      headers: { 'Content-Type': 'application/problem+json', 'Cache-Control': 'no-store', 'X-Traza-Id': traza },
    }),
  )
}

function conSeguridad(r: Response): Response {
  const cabeceras = new Headers(r.headers)
  for (const [nombre, valor] of Object.entries(CABECERAS_SEGURIDAD)) cabeceras.set(nombre, valor)
  return new Response(r.body, { status: r.status, statusText: r.statusText, headers: cabeceras })
}

export interface OpcionesReenvio {
  /** Origen de destino, sin barra final (https://kuntur-api.onrender.com). */
  destino: string
  /** Prefijo que se quita del camino antes de reenviar ('/simulador'); '' = se reenvía igual. */
  quitar?: string
  /** Para las pruebas: sustituye a `fetch`. */
  traer?: (url: string, init: RequestInit) => Promise<Response>
  ahora?: () => number
}

export async function reenviar(pedido: Request, o: OpcionesReenvio): Promise<Response> {
  const url = new URL(pedido.url)
  if (!o.destino) return problema(502, 'ERROR_INTERNO', 'Error interno', 'El destino no está configurado.')
  // CS-35: soporte de pruebas, que en la nube no existe. La API ya responde 404 con KC_ENTORNO=demo;
  // aquí se corta antes, sin despertar a Render.
  if (url.pathname === '/api/prueba' || url.pathname.startsWith('/api/prueba/')) {
    return problema(404, 'NO_ENCONTRADO', 'No encontrado', 'La ruta no existe.')
  }
  const largo = Number(pedido.headers.get('content-length') ?? '0')
  if (largo > CUERPO_MAXIMO) {
    return problema(422, 'VALIDACION', 'Datos no válidos', 'El cuerpo de la petición es demasiado grande.')
  }

  let camino = url.pathname
  if (o.quitar && camino.startsWith(o.quitar)) camino = camino.slice(o.quitar.length) || '/'
  const destino = `${o.destino.replace(/\/$/, '')}${camino}${url.search}`

  const cabeceras = new Headers(pedido.headers)
  for (const n of CABECERAS_PROPIAS) cabeceras.delete(n)
  cabeceras.set('X-KC-Origen', pedido.headers.get('cf-connecting-ip') ?? '')
  cabeceras.set('X-KC-Enviada', ((o.ahora ?? Date.now)() / 1000).toFixed(3))
  cabeceras.set('X-Forwarded-Proto', 'https')

  const esSse = url.pathname === RUTA_SSE
  const tieneCuerpo = !['GET', 'HEAD'].includes(pedido.method)
  try {
    const respuesta = await (o.traer ?? ((u, i) => fetch(u, i)))(destino, {
      method: pedido.method,
      headers: cabeceras,
      body: tieneCuerpo ? pedido.body : undefined,
      redirect: 'manual',
      signal: esSse ? undefined : AbortSignal.timeout(TIEMPO_LIMITE_MS),
      // @ts-expect-error `duplex` lo exige el fetch de los Workers con un cuerpo en flujo.
      duplex: tieneCuerpo ? 'half' : undefined,
    })
    return conSeguridad(respuesta)
  } catch (e) {
    if (e instanceof DOMException && (e.name === 'TimeoutError' || e.name === 'AbortError')) {
      return problema(504, 'ERROR_INTERNO', 'Error interno', 'La operación tardó demasiado. Revise su estado antes de reintentar.')
    }
    // Render dormido o caído: sin el mensaje de la excepción (podría traer la URL).
    return problema(502, 'ERROR_INTERNO', 'Error interno', 'El servidor no responde. Intente de nuevo en un momento.')
  }
}
