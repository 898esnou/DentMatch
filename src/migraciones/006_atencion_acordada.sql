-- =====================================================================
-- Migración 006 - Atención acordada en el chat e inasistencias
--
-- Dónde ejecutarla: Supabase > SQL Editor (mismo proyecto que las migraciones anteriores).
-- EJECUTARLA ANTES de publicar esta versión: reutiliza la tabla antigua "citas".
-- Se puede ejecutar más de una vez sin problema.
--
-- 1) Reutiliza la tabla "citas" (de la versión antigua con agenda): solo cambia la restricción de los estados,
--    para aceptar los nuevos. No borra ni modifica filas. 'Agendada' (estado antiguo) sigue permitido.
-- 2) Crea la tabla nueva "inasistencias".
--
-- Si no se ejecuta, el chat sigue funcionando; solo falla "Acordar atención" con un aviso claro.
-- (La tabla "inasistencias" la crea el backend al arrancar si no existe; "citas" no se puede cambiar sola.)
-- =====================================================================

BEGIN;

DO $$
BEGIN
  IF to_regclass('public.citas') IS NOT NULL THEN
    ALTER TABLE public.citas DROP CONSTRAINT IF EXISTS chk_estado_cita;
    ALTER TABLE public.citas ADD CONSTRAINT chk_estado_cita CHECK (
      estado IN ('Propuesta', 'Aceptada', 'Rechazada', 'Retirada', 'Cancelada', 'Cancelada paciente',
                 'Realizada', 'No asistió', 'Agendada')
    );
    ALTER TABLE public.citas ALTER COLUMN estado SET DEFAULT 'Propuesta';
  END IF;
END $$;

-- El paciente canceló con menos de 1 hora de aviso o no llegó. Un administrador decide si cuenta como strike.
CREATE TABLE IF NOT EXISTS public.inasistencias (
  id                    SERIAL PRIMARY KEY,
  cita_id               INTEGER NOT NULL UNIQUE REFERENCES public.citas(id) ON DELETE CASCADE,
  postulacion_id        INTEGER REFERENCES public.postulaciones(id) ON DELETE SET NULL,
  estudiante_id         INTEGER NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
  paciente_id           INTEGER NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
  tipo                  VARCHAR(20) NOT NULL,
  nota_estudiante       TEXT,
  explicacion_paciente  TEXT,
  explicada_en          TIMESTAMP,
  estado                VARCHAR(15) NOT NULL DEFAULT 'Pendiente',
  decision              VARCHAR(10),
  nota_admin            TEXT,
  resuelto_por          INTEGER REFERENCES public.usuarios(id) ON DELETE SET NULL,
  fecha_creacion        TIMESTAMP NOT NULL,
  fecha_resolucion      TIMESTAMP,
  CONSTRAINT chk_tipo_inasistencia CHECK (tipo IN ('cancelacion_tardia', 'no_asistio')),
  CONSTRAINT chk_estado_inasistencia CHECK (estado IN ('Pendiente', 'Resuelto')),
  CONSTRAINT chk_decision_inasistencia CHECK (decision IS NULL OR decision IN ('strike', 'descartar'))
);

CREATE INDEX IF NOT EXISTS ix_inasistencias_paciente_id ON public.inasistencias(paciente_id);
CREATE INDEX IF NOT EXISTS ix_inasistencias_estado ON public.inasistencias(estado);

COMMIT;
