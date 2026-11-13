-- INV-05: ningun cobro aprobado hace mas de 5 min sin entrada ni reembolso en marcha (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('intento_pago') IS NOT NULL AND to_regclass('compra') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
-- :ahora es el instante de GET /api/prueba/reloj. Si quien ejecuta no lo pasa
-- (psql -v "ahora='<iso>'::timestamptz"), se usa now(): con el reloj de prueba
-- adelantado eso detecta menos casos, nunca un falso positivo.
\if :{?ahora}
\else
\set ahora 'now()'
\endif
SELECT i.id FROM intento_pago i JOIN compra c ON c.id = i.compra_id
WHERE i.estado = 'aprobado' AND i.resuelto_en < :ahora - interval '5 minutes'
  AND c.estado NOT IN ('completada','reembolsando','reembolsada');
\else
\warn 'INV-05 omitido: faltan tablas (intento_pago, compra)'
\endif
