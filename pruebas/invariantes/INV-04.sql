-- INV-04: a lo sumo un intento aprobado por compra (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('intento_pago') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT compra_id FROM intento_pago WHERE estado = 'aprobado' GROUP BY 1 HAVING count(*) > 1;
\else
\warn 'INV-04 omitido: faltan tablas (intento_pago)'
\endif
