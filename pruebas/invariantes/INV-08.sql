-- INV-08: compra reembolsada => tiene reembolso completado y ninguna entrada utilizable (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('compra') IS NOT NULL AND to_regclass('reembolso') IS NOT NULL AND to_regclass('entrada') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT c.id FROM compra c
WHERE c.estado = 'reembolsada'
  AND (NOT EXISTS (SELECT 1 FROM reembolso r WHERE r.compra_id = c.id AND r.estado = 'completado')
    OR EXISTS (SELECT 1 FROM entrada e WHERE e.compra_id = c.id AND e.estado IN ('vigente','en_reventa')));
\else
\warn 'INV-08 omitido: faltan tablas (compra, reembolso, entrada)'
\endif
