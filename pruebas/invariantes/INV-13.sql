-- INV-13: oferta publicada <=> entrada en reventa (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('oferta_reventa') IS NOT NULL AND to_regclass('entrada') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT o.id FROM oferta_reventa o JOIN entrada e ON e.id = o.entrada_id
WHERE o.estado = 'publicada' AND e.estado <> 'en_reventa'
UNION ALL
SELECT e.id FROM entrada e
WHERE e.estado = 'en_reventa'
  AND NOT EXISTS (SELECT 1 FROM oferta_reventa o WHERE o.entrada_id = e.id AND o.estado = 'publicada');
\else
\warn 'INV-13 omitido: faltan tablas (oferta_reventa, entrada)'
\endif
