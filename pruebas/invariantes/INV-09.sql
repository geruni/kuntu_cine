-- INV-09: ninguna compra atascada en un estado de paso (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('compra') IS NOT NULL AND to_regclass('reembolso') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
-- :ahora es el instante de GET /api/prueba/reloj. Si quien ejecuta no lo pasa
-- (psql -v "ahora='<iso>'::timestamptz"), se usa now(): con el reloj de prueba
-- adelantado eso detecta menos casos, nunca un falso positivo.
\if :{?ahora}
\else
\set ahora 'now()'
\endif
SELECT c.id, c.estado FROM compra c
WHERE c.estado IN ('iniciada','cobrada','reembolsando')
  AND COALESCE(c.cobrada_en, c.creado_en) < :ahora - interval '15 minutes'
  AND NOT EXISTS (SELECT 1 FROM reembolso r WHERE r.compra_id = c.id
                  AND r.estado IN ('pendiente_en_taquilla','requiere_revision'));
\else
\warn 'INV-09 omitido: faltan tablas (compra, reembolso)'
\endif
