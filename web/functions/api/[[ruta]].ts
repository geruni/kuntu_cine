// /api/* → Render (kuntur-api). Ver ../_proxy.ts.
import { reenviar, type EnvProxy } from '../_proxy'

export const onRequest = (contexto: { request: Request; env: EnvProxy }): Promise<Response> =>
  reenviar(contexto.request, { destino: contexto.env.ORIGEN_API })
