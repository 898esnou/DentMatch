-- =====================================================================
-- Migración 008 - Respuesta a la nota de la atención y reportes de publicaciones
--
-- Dónde ejecutarla: Supabase > SQL Editor (después de la 006).
-- Crea dos tablas nuevas y no modifica ninguna existente. La app también las crea sola al arrancar;
-- se puede ejecutar antes o después de publicar, y más de una vez sin problema.
--
-- Las dos quedan con RLS activado y sin políticas: no se pueden leer con la clave pública de la API,
-- solo el backend, que se conecta directo a Postgres.
-- =====================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS public.respuestas_nota (
  id          SERIAL PRIMARY KEY,
  cita_id     INTEGER NOT NULL UNIQUE REFERENCES public.citas(id) ON DELETE CASCADE,
  texto       TEXT,
  enviada_en  TIMESTAMP,
  vista_en    TIMESTAMP,
  borrada_en  TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_respuestas_nota_id ON public.respuestas_nota(id);

CREATE TABLE IF NOT EXISTS public.reportes_publicacion (
  id                SERIAL PRIMARY KEY,
  solicitud_id      INTEGER REFERENCES public.solicitudes(id) ON DELETE SET NULL,
  reportante_id     INTEGER REFERENCES public.usuarios(id) ON DELETE SET NULL,
  reportado_id      INTEGER NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
  motivo            VARCHAR(20) NOT NULL,
  detalle           TEXT,
  copia             TEXT NOT NULL,
  estado            VARCHAR(15) NOT NULL DEFAULT 'Pendiente',
  decision          VARCHAR(15),
  nota_admin        TEXT,
  suspension_dias   INTEGER,
  resuelto_por      INTEGER REFERENCES public.usuarios(id) ON DELETE SET NULL,
  fecha_creacion    TIMESTAMP NOT NULL,
  fecha_resolucion  TIMESTAMP,
  CONSTRAINT chk_estado_reporte_publicacion CHECK (estado IN ('Pendiente', 'Resuelto')),
  CONSTRAINT chk_decision_reporte_publicacion
    CHECK (decision IS NULL OR decision IN ('descartar', 'advertencia', 'suspension', 'baneo', 'agrupado'))
);
CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_id ON public.reportes_publicacion(id);
CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_solicitud_id ON public.reportes_publicacion(solicitud_id);
CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_reportado_id ON public.reportes_publicacion(reportado_id);
CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_estado ON public.reportes_publicacion(estado);

ALTER TABLE public.respuestas_nota ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reportes_publicacion ENABLE ROW LEVEL SECURITY;

COMMIT;
