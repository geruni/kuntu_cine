# Simulacro de recuperacion (E11 §7, CA-RNF-FIA-04-1)

- t: 2026-12-03T16:02:05+00:00
- Destruccion del volumen: 2026-12-03T16:06:55+00:00
- Tiempo total: 0.6 min (meta < 60)
- Perdida: 0.0 min (meta <= 15; PC: <= 5)
- Compras completadas hasta t - 5 min: 0; faltan: 0
- `GET /salud/listo`: 200
- `make invariantes`: pasa
- Invariantes por la API de apoyo: True
- Resultado: cumple


## Pasos (pruebas/guiones/simulacro-respaldo.md)

Ejecutado el 2026-12-03 en la PC de pruebas, con la configuracion de T-056 (archivado del WAL con
`archive_timeout = 300`, respaldo base tomado al arrancar `db`, 15:54 UTC).

0. Perfil de carga, escenario `carga` y carga ligera (`generador --tasa 30 --duracion 1200`).
1. Foto de antes: 65 compras `completada` (`antes.json`, `paso1-antes.txt`). **t = 2026-12-03T11:02:05-05:00** (`t.txt`).
2. Se siguio con la carga 4,5 min mas; PostgreSQL archivo el WAL pasado `t` (`paso2-wal-archivado.txt`, 0 fallas). Se paro el generador, se destruyo `kuntur_datos` a las 11:06:55 (`inicio.txt`, `paso2-destruir.txt`).
   El guion dice `docker compose stop db && docker volume rm`; `stop` no basta (el contenedor parado sigue usando el volumen), se uso `docker compose rm -sf db` (duda 415).
3. Restaurar: `infra/postgres/restaurar.sh --hasta "2026-12-03T11:02:05-05:00"` (`paso3-restaurar.txt`): respaldo base de las 15:54 UTC + WAL 66 a 6A; "recovery stopping before commit ... 16:02:05"; 19 s.
4. Verificacion (`paso4-despues.txt`, `simulacro.json`): `GET /salud/listo` 200; `make invariantes` pasa (`paso6-invariantes.txt`, todas `ok`).

## Comprobacion adicional (`paso5-comprobacion-manual.txt`)

La comprobacion de E11 §7 paso 4 (compras hasta `t - 5 min`) salio **vacia**: la carga empezo a las 10:56:38 y la
primera compra se completo despues de las 10:57:05, asi que ninguna era anterior a `t - 5 min`. Por eso se comparo
contra la foto completa: de las 65 compras `completada` de antes, **65 existen** tras restaurar, 0 faltan y no hay
ninguna que no estuviera en la foto (las que la carga completo entre `t` y la destruccion no reaparecen: la
recuperacion se detuvo en `t`). Perdida real: 0 min (el archivado alcanzo `t`; si se hubiera destruido el volumen
justo despues de `t`, la perdida habria sido hasta 5 min).

Tiempo total: 0.6 min. Perdida: 0.0 min.

Lo que **no** cubre: no se midio con el WAL de un dia entero ni con una base grande (155 MB de respaldo base);
Redis no se restauro (E06 §14), asi que tras restaurar sus claves pueden no corresponder a la base.
