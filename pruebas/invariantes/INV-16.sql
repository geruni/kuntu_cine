-- INV-16: aforo coherente (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('aforo_funcion') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT funcion_id FROM aforo_funcion
WHERE dentro < 0 OR dentro <> GREATEST(ingresos + reingresos - salidas, 0);
\else
\warn 'INV-16 omitido: faltan tablas (aforo_funcion)'
\endif
