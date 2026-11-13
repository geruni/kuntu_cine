-- INV-06: compra completada => entradas = items y total = suma de precios (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('compra') IS NOT NULL AND to_regclass('compra_item') IS NOT NULL AND to_regclass('entrada') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT c.id FROM compra c
WHERE c.estado = 'completada' AND c.origen = 'venta'
  AND ((SELECT count(*) FROM compra_item ci WHERE ci.compra_id = c.id)
         <> (SELECT count(*) FROM entrada e WHERE e.compra_id = c.id AND e.entrada_origen_id IS NULL)
    OR c.total_centimos <> (SELECT sum(ci.precio_centimos) FROM compra_item ci WHERE ci.compra_id = c.id));
\else
\warn 'INV-06 omitido: faltan tablas (compra, compra_item, entrada)'
\endif
