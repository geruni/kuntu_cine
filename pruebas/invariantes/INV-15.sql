-- INV-15: nadie aprobo su propia solicitud (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('solicitud_aprobacion') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT id FROM solicitud_aprobacion
WHERE estado = 'aprobada' AND (aprobador_id IS NULL OR aprobador_id = solicitante_id);
\else
\warn 'INV-15 omitido: faltan tablas (solicitud_aprobacion)'
\endif
