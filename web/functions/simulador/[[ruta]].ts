// /simulador/* → Render (kuntur-simulador), como `location /simulador/` de nginx en la PC: el
// navegador tokeniza la tarjeta o el Yape en la pasarela por el mismo origen (E08 §5.1), así la CSP
// sigue en 'self'. Ver ../_proxy.ts.
import { reenviar, type EnvProxy } from '../_proxy'

export const onRequest = (contexto: { request: Request; env: EnvProxy }): Promise<Response> =>
  reenviar(contexto.request, { destino: contexto.env.ORIGEN_SIMULADOR, quitar: '/simulador' })
