-- =====================================================================
-- Migración 007 - Inasistencias de pacientes Y estudiantes
--
-- Dónde ejecutarla: Supabase > SQL Editor.
-- EJECUTARLA ANTES de publicar esta versión (si el código nuevo corre sin ella, las inasistencias fallan).
-- Es compatible hacia atrás: el código anterior sigue funcionando después de ejecutarla.
-- Se puede ejecutar más de una vez sin problema.
--
-- Agrega "responsable_id": la persona que canceló con menos de 1 hora o no llegó (antes siempre era el paciente).
-- Las inasistencias que ya existen quedan con su paciente como responsable.
-- =====================================================================

BEGIN;

DO $$
BEGIN
  IF to_regclass('public.inasistencias') IS NOT NULL THEN
    ALTER TABLE public.inasistencias
      ADD COLUMN IF NOT EXISTS responsable_id INTEGER REFERENCES public.usuarios(id) ON DELETE CASCADE;
    UPDATE public.inasistencias SET responsable_id = paciente_id WHERE responsable_id IS NULL;
    ALTER TABLE public.inasistencias ALTER COLUMN responsable_id SET NOT NULL;
    CREATE INDEX IF NOT EXISTS ix_inasistencias_responsable_id ON public.inasistencias(responsable_id);
  END IF;
END $$;

COMMIT;
