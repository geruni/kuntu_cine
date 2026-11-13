-- INV-18: entrada usada => tiene un ingreso aceptado (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('entrada') IS NOT NULL AND to_regclass('validacion') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT e.id FROM entrada e
WHERE e.estado = 'usada'
  AND NOT EXISTS (SELECT 1 FROM validacion v WHERE v.entrada_id = e.id
                  AND v.tipo = 'ingreso' AND v.resultado = 'aceptada');
\else
\warn 'INV-18 omitido: faltan tablas (entrada, validacion)'
\endif
