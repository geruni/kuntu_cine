// La red del lector con el cliente tipado. El service worker no toca /ingreso (sw.ts): estas
// peticiones van siempre a la red, sin caché ni reintentos en segundo plano.
import { api } from '../../api/cliente'
import type { Red } from './motor'

export const redDeLaApi: Red = {
  validar: (cuerpo, senal) => api.post('/api/v1/ingreso/validaciones', { cuerpo, senal }),
  sincronizar: (cuerpo) => api.post('/api/v1/ingreso/sincronizaciones', { cuerpo }),
  latido: async (cuerpo) => {
    await api.post('/api/v1/ingreso/latidos', { cuerpo })
  },
  manifiesto: (funcionIds) => api.get('/api/v1/ingreso/manifiesto', { consulta: { funcion_id: funcionIds } }),
  llaves: async (senal) => (await api.get('/api/v1/entradas/llaves-publicas', { senal })).llaves,
}
