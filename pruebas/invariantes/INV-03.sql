-- INV-03: asiento apartado <=> apartado activo de esa funcion (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('asiento_funcion') IS NOT NULL AND to_regclass('apartado') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT af.funcion_id, af.asiento_id FROM asiento_funcion af
LEFT JOIN apartado a ON a.id = af.apartado_id
WHERE af.estado = 'apartado' AND (a.id IS NULL OR a.estado <> 'activo' OR a.funcion_id <> af.funcion_id)
UNION ALL
SELECT a.funcion_id, NULL FROM apartado a
WHERE a.estado = 'activo' AND NOT EXISTS (SELECT 1 FROM asiento_funcion af WHERE af.apartado_id = a.id);
\else
\warn 'INV-03 omitido: faltan tablas (asiento_funcion, apartado)'
\endif
