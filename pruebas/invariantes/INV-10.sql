-- INV-10: precios validos (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('compra_item') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT id FROM compra_item WHERE precio_centimos <= 0 OR precio_centimos % 50 <> 0;
\else
\warn 'INV-10 omitido: faltan tablas (compra_item)'
\endif
