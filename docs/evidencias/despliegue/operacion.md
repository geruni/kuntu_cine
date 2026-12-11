# Operar `demo` (T-055)

## Renovar `KC_DEMO_SESION` y `KC_DEMO_CSRF` (duda 116)
La sesión de un cliente dura 30 días **desde el último uso**. La prueba de humo la usa en cada
despliegue; si pasan 30 días sin despliegues, caduca y la compra de la prueba se omite o falla.

1. Abrir `URL_DEMO` en el navegador, *Ingresar* con un correo propio y poner el código que llega.
2. DevTools (F12) → Application → Cookies → copiar el valor de `kc_sesion` y de `kc_csrf`.
3. GitHub → Settings → Secrets → actualizar `KC_DEMO_SESION` y `KC_DEMO_CSRF`
   (o `gh secret set KC_DEMO_SESION`, que pide el valor oculto).

## Si Render o Neon cambian sus límites
- Render gratuito (512 MB, 0,1 CPU, se duerme a los 15 min): si se queda sin memoria, el servicio se
  reinicia; la API ya corre un solo proceso (`WEB_CONCURRENCY=1`). Si el plan gratuito desaparece,
  `kuntur-api` y `kuntur-simulador` caben en cualquier plataforma que corra una imagen Docker:
  cambiar `infra/render.yaml` y las variables `URL_*`.
- Neon (1 GB, 100 h-CU/mes): si se acaba el espacio, borrar funciones viejas o bajar a una sede
  (`semilla/demo.py`, `SEDES_DEMO`). Los límites se verifican en cada cuenta (E11 §3, AV-14 a AV-18).
- Cloudflare Pages Functions: 100 000 invocaciones/día. Cada petición a `/api` y `/simulador` cuenta.

## Cartelera
`semilla/demo.py` corre en cada arranque: siembra si la base está vacía y, si ya no quedan funciones
en venta, agrega dos semanas nuevas. Para forzarlo: reiniciar `kuntur-api` en Render.

## Personal
El personal de `demo` se siembra con contraseñas y TOTP aleatorios que nadie conoce (ASVS V2.5.4):
no se puede entrar a taquilla, puerta ni gestión hasta asignar una credencial (duda abierta).

## Riesgo aceptado
`kuntur-api` también es alcanzable directo en `onrender.com`, sin pasar por la Pages Function, y
quien lo haga puede escribir `X-KC-Origen` y `X-KC-Enviada` (evadiría el límite por origen). En
`demo` no hay dinero ni datos reales.

## Entrar a gestión, taquilla o puerta en `demo`

La semilla de `demo` crea al personal con contraseña y TOTP aleatorios que no se guardan (ASVS
V2.5.4), así que nadie entra con esas cuentas. Para recorrer un área del personal se crea **una cuenta
nueva** con credenciales que se ven una sola vez:

```bash
guiones/demo_acceso_personal.sh gerencia_comercial        # globales: gerencia_comercial, finanzas, admin_ti
guiones/demo_acceso_personal.sh supervisor_sede LOL       # de sede: supervisor_sede, operaciones (LOL o CUS)
```

El guion cifra con `~/.config/kuntur-demo/llaves.env`, lee del portapapeles la cadena de Neon (Connect) y muestra el correo,
la contraseña y la clave TOTP (para una app de autenticación). No guarda nada. Si la cuenta ya existe se
detiene: no cambia credenciales. Cada rol y sede es una cuenta distinta (`<rol>.<sede>@demo.kuntur`).
