-- =====================================================================
-- Migración 009 - Límite de intentos de inicio de sesión
--
-- Dónde ejecutarla: Supabase > SQL Editor.
-- Crea una tabla nueva y no modifica ninguna existente. La app también la crea sola al arrancar;
-- se puede ejecutar antes o después de publicar, y más de una vez sin problema.
--
-- Queda con RLS activado y sin políticas: no se puede leer con la clave pública de la API,
-- solo el backend, que se conecta directo a Postgres.
-- =====================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS public.intentos_login (
  correo           VARCHAR(150) PRIMARY KEY,
  fallos           INTEGER NOT NULL DEFAULT 0,
  ultimo           TIMESTAMP NOT NULL,
  bloqueado_hasta  TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_intentos_login_ultimo ON public.intentos_login(ultimo);

ALTER TABLE public.intentos_login ENABLE ROW LEVEL SECURITY;

COMMIT;
