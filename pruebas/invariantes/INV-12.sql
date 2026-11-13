-- INV-12: funciones de una sala no se cruzan (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('funcion') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT a.id, b.id FROM funcion a JOIN funcion b
  ON a.sala_id = b.sala_id AND a.id < b.id
 AND tstzrange(a.inicia_en, a.ocupa_sala_hasta) && tstzrange(b.inicia_en, b.ocupa_sala_hasta)
WHERE a.estado <> 'cancelada' AND b.estado <> 'cancelada';
\else
\warn 'INV-12 omitido: faltan tablas (funcion)'
\endif
