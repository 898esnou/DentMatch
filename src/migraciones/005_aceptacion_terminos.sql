-- =====================================================================
-- Migración 005 - Constancia de aceptación de los términos y la política de datos
--
-- Dónde ejecutarla: Supabase > SQL Editor (mismo proyecto que las migraciones anteriores).
-- Es ADITIVA: solo CREA una tabla nueva; no toca ninguna existente.
-- Se puede ejecutar más de una vez sin problema (IF NOT EXISTS).
--
-- (Si no se ejecuta, el backend crea esta misma tabla solo al arrancar.)
-- =====================================================================

BEGIN;

-- Quién aceptó los términos, cuándo y qué versión leyó. Se guarda al crear la cuenta.
CREATE TABLE IF NOT EXISTS public.aceptaciones_terminos (
  id          SERIAL PRIMARY KEY,
  usuario_id  INTEGER NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
  version     VARCHAR(20) NOT NULL,
  fecha       TIMESTAMP NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_aceptaciones_terminos_usuario_id ON public.aceptaciones_terminos(usuario_id);

COMMIT;
