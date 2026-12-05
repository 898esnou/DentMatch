-- =====================================================================
-- DentMatch: modelo de datos completo y vacío (PostgreSQL / Supabase)
--
-- Generado desde src/app/models.py con: python -m scripts.exportar_esquema
-- No contiene datos. No editarlo a mano.
--
-- Uso: ejecutarlo en una base NUEVA (Supabase > SQL Editor). Las tablas que ya existan no se modifican.
-- Todas quedan con seguridad por filas (RLS) activada y sin políticas: solo entra el backend.
-- Los certificados usan además un bucket PRIVADO de Storage llamado "certificados" (se crea desde el panel).
-- =====================================================================

BEGIN;

-- catalogo_tratamientos

CREATE TABLE IF NOT EXISTS catalogo_tratamientos (
  id SERIAL NOT NULL,
  nombre_oficial VARCHAR(150) NOT NULL,
  descripcion_tecnica TEXT,
  PRIMARY KEY (id)
);

ALTER TABLE catalogo_tratamientos ENABLE ROW LEVEL SECURITY;

-- intentos_login

CREATE TABLE IF NOT EXISTS intentos_login (
  correo VARCHAR(150) NOT NULL,
  fallos INTEGER NOT NULL,
  ultimo TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  bloqueado_hasta TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (correo)
);

CREATE INDEX IF NOT EXISTS ix_intentos_login_ultimo ON intentos_login (ultimo);

ALTER TABLE intentos_login ENABLE ROW LEVEL SECURITY;

-- retroalimentacion_busqueda

CREATE TABLE IF NOT EXISTS retroalimentacion_busqueda (
  id SERIAL NOT NULL,
  procedimiento_id VARCHAR(50),
  coincidencia VARCHAR(10),
  util BOOLEAN NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_retroalimentacion_busqueda_id ON retroalimentacion_busqueda (id);

CREATE INDEX IF NOT EXISTS ix_retroalimentacion_busqueda_procedimiento_id ON retroalimentacion_busqueda (procedimiento_id);

ALTER TABLE retroalimentacion_busqueda ENABLE ROW LEVEL SECURITY;

-- usuarios

CREATE TABLE IF NOT EXISTS usuarios (
  id SERIAL NOT NULL,
  nombre_completo VARCHAR(150) NOT NULL,
  correo VARCHAR(150) NOT NULL,
  contrasena_hash VARCHAR(255) NOT NULL,
  rol VARCHAR(20) NOT NULL,
  fecha_registro TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  rut VARCHAR(20),
  PRIMARY KEY (id),
  CONSTRAINT chk_rol CHECK (rol IN ('estudiante', 'paciente', 'admin'))
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_usuarios_correo ON usuarios (correo);

CREATE INDEX IF NOT EXISTS ix_usuarios_id ON usuarios (id);

CREATE UNIQUE INDEX IF NOT EXISTS ix_usuarios_rut ON usuarios (rut);

ALTER TABLE usuarios ENABLE ROW LEVEL SECURITY;

-- aceptaciones_terminos

CREATE TABLE IF NOT EXISTS aceptaciones_terminos (
  id SERIAL NOT NULL,
  usuario_id INTEGER NOT NULL,
  version VARCHAR(20) NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_aceptaciones_terminos_id ON aceptaciones_terminos (id);

CREATE INDEX IF NOT EXISTS ix_aceptaciones_terminos_usuario_id ON aceptaciones_terminos (usuario_id);

ALTER TABLE aceptaciones_terminos ENABLE ROW LEVEL SECURITY;

-- avisos_usuario

CREATE TABLE IF NOT EXISTS avisos_usuario (
  id SERIAL NOT NULL,
  usuario_id INTEGER NOT NULL,
  texto TEXT NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  leido_en TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_avisos_usuario_id ON avisos_usuario (id);

CREATE INDEX IF NOT EXISTS ix_avisos_usuario_usuario_id ON avisos_usuario (usuario_id);

ALTER TABLE avisos_usuario ENABLE ROW LEVEL SECURITY;

-- estado_cuenta

CREATE TABLE IF NOT EXISTS estado_cuenta (
  usuario_id INTEGER NOT NULL,
  estado VARCHAR(20) NOT NULL,
  suspendido_hasta TIMESTAMP WITHOUT TIME ZONE,
  motivo TEXT,
  actualizado_en TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (usuario_id),
  CONSTRAINT chk_estado_cuenta CHECK (estado IN ('activo', 'suspendido', 'baneado')),
  FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

ALTER TABLE estado_cuenta ENABLE ROW LEVEL SECURITY;

-- perfil_estudiante

CREATE TABLE IF NOT EXISTS perfil_estudiante (
  usuario_id INTEGER NOT NULL,
  universidad VARCHAR(150) NOT NULL,
  ano_carrera INTEGER NOT NULL,
  comuna_atencion VARCHAR(100) NOT NULL,
  disponibilidad TEXT,
  estado_verificacion VARCHAR(30),
  certificado_documento VARCHAR(255),
  PRIMARY KEY (usuario_id),
  CONSTRAINT chk_estado_verificacion CHECK (estado_verificacion IN ('No verificado', 'En Verificación', 'Activo', 'Rechazado')),
  FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

ALTER TABLE perfil_estudiante ENABLE ROW LEVEL SECURITY;

-- perfil_paciente

CREATE TABLE IF NOT EXISTS perfil_paciente (
  usuario_id INTEGER NOT NULL,
  comuna VARCHAR(100),
  tratamiento_requerido VARCHAR(150),
  descripcion TEXT,
  disponibilidad TEXT,
  PRIMARY KEY (usuario_id),
  FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

ALTER TABLE perfil_paciente ENABLE ROW LEVEL SECURITY;

-- ramos_estudiante

CREATE TABLE IF NOT EXISTS ramos_estudiante (
  id SERIAL NOT NULL,
  estudiante_id INTEGER NOT NULL,
  ramo VARCHAR(100) NOT NULL,
  area VARCHAR(30) NOT NULL,
  tutor VARCHAR(150),
  dia_semana VARCHAR(15),
  hora_inicio VARCHAR(5),
  hora_fin VARCHAR(5),
  clinica VARCHAR(150),
  lugar VARCHAR(200),
  PRIMARY KEY (id),
  FOREIGN KEY(estudiante_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_ramos_estudiante_estudiante_id ON ramos_estudiante (estudiante_id);

CREATE INDEX IF NOT EXISTS ix_ramos_estudiante_id ON ramos_estudiante (id);

ALTER TABLE ramos_estudiante ENABLE ROW LEVEL SECURITY;

-- requerimientos

CREATE TABLE IF NOT EXISTS requerimientos (
  id SERIAL NOT NULL,
  estudiante_id INTEGER NOT NULL,
  tratamiento VARCHAR(150) NOT NULL,
  area VARCHAR(30) NOT NULL,
  tutor VARCHAR(150) NOT NULL,
  catedra VARCHAR(150),
  cantidad_requerida INTEGER NOT NULL,
  cantidad_completada INTEGER NOT NULL,
  plazo DATE,
  detalle TEXT,
  estado VARCHAR(20) NOT NULL,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  PRIMARY KEY (id),
  CONSTRAINT chk_estado_requerimiento CHECK (estado IN ('Abierto', 'Completado', 'Cancelado')),
  CONSTRAINT chk_cantidad_requerida CHECK (cantidad_requerida >= 1),
  CONSTRAINT chk_cantidad_completada CHECK (cantidad_completada >= 0),
  FOREIGN KEY(estudiante_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_requerimientos_estudiante_id ON requerimientos (estudiante_id);

CREATE INDEX IF NOT EXISTS ix_requerimientos_id ON requerimientos (id);

ALTER TABLE requerimientos ENABLE ROW LEVEL SECURITY;

-- solicitudes

CREATE TABLE IF NOT EXISTS solicitudes (
  id SERIAL NOT NULL,
  paciente_id INTEGER NOT NULL,
  descripcion_coloquial TEXT NOT NULL,
  tratamiento_clasificado_id INTEGER,
  comuna_paciente VARCHAR(100) NOT NULL,
  estado VARCHAR(20),
  fecha_solicitud TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  PRIMARY KEY (id),
  CONSTRAINT solicitudes_estado_check CHECK (estado IN ('Buscando', 'Asignado', 'Cancelado')),
  FOREIGN KEY(paciente_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(tratamiento_clasificado_id) REFERENCES catalogo_tratamientos (id)
);

CREATE INDEX IF NOT EXISTS ix_solicitudes_id ON solicitudes (id);

CREATE INDEX IF NOT EXISTS ix_solicitudes_paciente_id ON solicitudes (paciente_id);

ALTER TABLE solicitudes ENABLE ROW LEVEL SECURITY;

-- verificaciones_estudiante

CREATE TABLE IF NOT EXISTS verificaciones_estudiante (
  id SERIAL NOT NULL,
  estudiante_id INTEGER NOT NULL,
  archivo VARCHAR(255) NOT NULL,
  tipo_contenido VARCHAR(50) NOT NULL,
  tamano_bytes INTEGER NOT NULL,
  estado VARCHAR(20) NOT NULL,
  motivo TEXT,
  resuelta_por VARCHAR(20),
  fecha_subida TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  fecha_resolucion TIMESTAMP WITHOUT TIME ZONE,
  fecha_emision DATE,
  PRIMARY KEY (id),
  CONSTRAINT chk_estado_certificado CHECK (estado IN ('Pendiente', 'Aprobada', 'Rechazada')),
  FOREIGN KEY(estudiante_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_verificaciones_estudiante_estudiante_id ON verificaciones_estudiante (estudiante_id);

CREATE INDEX IF NOT EXISTS ix_verificaciones_estudiante_id ON verificaciones_estudiante (id);

ALTER TABLE verificaciones_estudiante ENABLE ROW LEVEL SECURITY;

-- postulaciones

CREATE TABLE IF NOT EXISTS postulaciones (
  id SERIAL NOT NULL,
  solicitud_id INTEGER NOT NULL,
  estudiante_id INTEGER NOT NULL,
  requerimiento_id INTEGER,
  iniciada_por VARCHAR(20) NOT NULL,
  estado VARCHAR(20) NOT NULL,
  mensaje TEXT,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  fecha_respuesta TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  CONSTRAINT uq_postulacion_solicitud_estudiante UNIQUE (solicitud_id, estudiante_id),
  CONSTRAINT chk_estado_postulacion CHECK (estado IN ('Pendiente', 'Aceptada', 'Rechazada', 'Cancelada')),
  CONSTRAINT chk_iniciada_por CHECK (iniciada_por IN ('estudiante', 'paciente')),
  FOREIGN KEY(solicitud_id) REFERENCES solicitudes (id) ON DELETE CASCADE,
  FOREIGN KEY(estudiante_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(requerimiento_id) REFERENCES requerimientos (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_postulaciones_estudiante_id ON postulaciones (estudiante_id);

CREATE INDEX IF NOT EXISTS ix_postulaciones_id ON postulaciones (id);

CREATE INDEX IF NOT EXISTS ix_postulaciones_solicitud_id ON postulaciones (solicitud_id);

ALTER TABLE postulaciones ENABLE ROW LEVEL SECURITY;

-- reportes_publicacion

CREATE TABLE IF NOT EXISTS reportes_publicacion (
  id SERIAL NOT NULL,
  solicitud_id INTEGER,
  reportante_id INTEGER,
  reportado_id INTEGER NOT NULL,
  motivo VARCHAR(20) NOT NULL,
  detalle TEXT,
  copia TEXT NOT NULL,
  estado VARCHAR(15) NOT NULL,
  decision VARCHAR(15),
  nota_admin TEXT,
  suspension_dias INTEGER,
  resuelto_por INTEGER,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  fecha_resolucion TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  CONSTRAINT chk_estado_reporte_publicacion CHECK (estado IN ('Pendiente', 'Resuelto')),
  CONSTRAINT chk_decision_reporte_publicacion CHECK (decision IS NULL OR decision IN ('descartar', 'advertencia', 'suspension', 'baneo', 'agrupado')),
  FOREIGN KEY(solicitud_id) REFERENCES solicitudes (id) ON DELETE SET NULL,
  FOREIGN KEY(reportante_id) REFERENCES usuarios (id) ON DELETE SET NULL,
  FOREIGN KEY(reportado_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(resuelto_por) REFERENCES usuarios (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_estado ON reportes_publicacion (estado);

CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_id ON reportes_publicacion (id);

CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_reportado_id ON reportes_publicacion (reportado_id);

CREATE INDEX IF NOT EXISTS ix_reportes_publicacion_solicitud_id ON reportes_publicacion (solicitud_id);

ALTER TABLE reportes_publicacion ENABLE ROW LEVEL SECURITY;

-- solicitud_detalle

CREATE TABLE IF NOT EXISTS solicitud_detalle (
  solicitud_id INTEGER NOT NULL,
  titulo VARCHAR(200),
  area VARCHAR(30) NOT NULL,
  urgente BOOLEAN NOT NULL,
  distancia_max_km INTEGER,
  disponibilidad TEXT,
  preferencia VARCHAR(150),
  completada_en TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (solicitud_id),
  FOREIGN KEY(solicitud_id) REFERENCES solicitudes (id) ON DELETE CASCADE
);

ALTER TABLE solicitud_detalle ENABLE ROW LEVEL SECURITY;

-- advertencias

CREATE TABLE IF NOT EXISTS advertencias (
  id SERIAL NOT NULL,
  usuario_id INTEGER NOT NULL,
  postulacion_id INTEGER,
  categoria VARCHAR(20) NOT NULL,
  fuente VARCHAR(10) NOT NULL,
  contenido TEXT NOT NULL,
  cuenta BOOLEAN NOT NULL,
  receptor_avisado BOOLEAN NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT chk_categoria_advertencia CHECK (categoria IN ('insulto', 'acoso', 'fuera_de_tema')),
  FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_advertencias_id ON advertencias (id);

CREATE INDEX IF NOT EXISTS ix_advertencias_postulacion_id ON advertencias (postulacion_id);

CREATE INDEX IF NOT EXISTS ix_advertencias_usuario_id ON advertencias (usuario_id);

ALTER TABLE advertencias ENABLE ROW LEVEL SECURITY;

-- bloqueos_chat

CREATE TABLE IF NOT EXISTS bloqueos_chat (
  postulacion_id INTEGER NOT NULL,
  bloqueado_por INTEGER NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  PRIMARY KEY (postulacion_id),
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE,
  FOREIGN KEY(bloqueado_por) REFERENCES usuarios (id) ON DELETE CASCADE
);

ALTER TABLE bloqueos_chat ENABLE ROW LEVEL SECURITY;

-- cierres_moderacion

CREATE TABLE IF NOT EXISTS cierres_moderacion (
  postulacion_id INTEGER NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  PRIMARY KEY (postulacion_id),
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE
);

ALTER TABLE cierres_moderacion ENABLE ROW LEVEL SECURITY;

-- citas

CREATE TABLE IF NOT EXISTS citas (
  id SERIAL NOT NULL,
  postulacion_id INTEGER NOT NULL,
  fecha_hora TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  lugar VARCHAR(200),
  notas TEXT,
  estado VARCHAR(20) NOT NULL,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE DEFAULT now(),
  PRIMARY KEY (id),
  CONSTRAINT chk_estado_cita CHECK (estado IN ('Propuesta', 'Aceptada', 'Rechazada', 'Retirada', 'Cancelada', 'Cancelada paciente', 'Realizada', 'No asistió', 'Agendada')),
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_citas_id ON citas (id);

CREATE INDEX IF NOT EXISTS ix_citas_postulacion_id ON citas (postulacion_id);

ALTER TABLE citas ENABLE ROW LEVEL SECURITY;

-- conversaciones_archivadas

CREATE TABLE IF NOT EXISTS conversaciones_archivadas (
  postulacion_id INTEGER NOT NULL,
  archivada_por INTEGER NOT NULL,
  fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  PRIMARY KEY (postulacion_id),
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE,
  FOREIGN KEY(archivada_por) REFERENCES usuarios (id) ON DELETE CASCADE
);

ALTER TABLE conversaciones_archivadas ENABLE ROW LEVEL SECURITY;

-- mensajes

CREATE TABLE IF NOT EXISTS mensajes (
  id SERIAL NOT NULL,
  postulacion_id INTEGER NOT NULL,
  autor_id INTEGER NOT NULL,
  contenido TEXT NOT NULL,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  leido_en TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE CASCADE,
  FOREIGN KEY(autor_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_mensajes_id ON mensajes (id);

CREATE INDEX IF NOT EXISTS ix_mensajes_postulacion_id ON mensajes (postulacion_id);

ALTER TABLE mensajes ENABLE ROW LEVEL SECURITY;

-- reportes

CREATE TABLE IF NOT EXISTS reportes (
  id SERIAL NOT NULL,
  postulacion_id INTEGER,
  reportante_id INTEGER,
  reportado_id INTEGER NOT NULL,
  origen VARCHAR(15) NOT NULL,
  motivo TEXT NOT NULL,
  evidencia TEXT,
  estado VARCHAR(15) NOT NULL,
  decision VARCHAR(15),
  nota_admin TEXT,
  suspension_dias INTEGER,
  resuelto_por INTEGER,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  fecha_resolucion TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  CONSTRAINT chk_estado_reporte CHECK (estado IN ('Pendiente', 'Resuelto')),
  CONSTRAINT chk_origen_reporte CHECK (origen IN ('usuario', 'automatico')),
  CONSTRAINT chk_decision_reporte CHECK (decision IS NULL OR decision IN ('baneo', 'suspension', 'descartar')),
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE SET NULL,
  FOREIGN KEY(reportante_id) REFERENCES usuarios (id) ON DELETE SET NULL,
  FOREIGN KEY(reportado_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(resuelto_por) REFERENCES usuarios (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_reportes_id ON reportes (id);

CREATE INDEX IF NOT EXISTS ix_reportes_reportado_id ON reportes (reportado_id);

ALTER TABLE reportes ENABLE ROW LEVEL SECURITY;

-- inasistencias

CREATE TABLE IF NOT EXISTS inasistencias (
  id SERIAL NOT NULL,
  cita_id INTEGER NOT NULL,
  postulacion_id INTEGER,
  estudiante_id INTEGER NOT NULL,
  paciente_id INTEGER NOT NULL,
  responsable_id INTEGER NOT NULL,
  tipo VARCHAR(20) NOT NULL,
  nota_estudiante TEXT,
  explicacion_paciente TEXT,
  explicada_en TIMESTAMP WITHOUT TIME ZONE,
  estado VARCHAR(15) NOT NULL,
  decision VARCHAR(10),
  nota_admin TEXT,
  resuelto_por INTEGER,
  fecha_creacion TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  fecha_resolucion TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  CONSTRAINT chk_tipo_inasistencia CHECK (tipo IN ('cancelacion_tardia', 'no_asistio')),
  CONSTRAINT chk_estado_inasistencia CHECK (estado IN ('Pendiente', 'Resuelto')),
  CONSTRAINT chk_decision_inasistencia CHECK (decision IS NULL OR decision IN ('strike', 'descartar')),
  UNIQUE (cita_id),
  FOREIGN KEY(cita_id) REFERENCES citas (id) ON DELETE CASCADE,
  FOREIGN KEY(postulacion_id) REFERENCES postulaciones (id) ON DELETE SET NULL,
  FOREIGN KEY(estudiante_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(paciente_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(responsable_id) REFERENCES usuarios (id) ON DELETE CASCADE,
  FOREIGN KEY(resuelto_por) REFERENCES usuarios (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_inasistencias_estado ON inasistencias (estado);

CREATE INDEX IF NOT EXISTS ix_inasistencias_id ON inasistencias (id);

CREATE INDEX IF NOT EXISTS ix_inasistencias_paciente_id ON inasistencias (paciente_id);

CREATE INDEX IF NOT EXISTS ix_inasistencias_responsable_id ON inasistencias (responsable_id);

ALTER TABLE inasistencias ENABLE ROW LEVEL SECURITY;

-- respuestas_nota

CREATE TABLE IF NOT EXISTS respuestas_nota (
  id SERIAL NOT NULL,
  cita_id INTEGER NOT NULL,
  texto TEXT,
  enviada_en TIMESTAMP WITHOUT TIME ZONE,
  vista_en TIMESTAMP WITHOUT TIME ZONE,
  borrada_en TIMESTAMP WITHOUT TIME ZONE,
  PRIMARY KEY (id),
  UNIQUE (cita_id),
  FOREIGN KEY(cita_id) REFERENCES citas (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_respuestas_nota_id ON respuestas_nota (id);

ALTER TABLE respuestas_nota ENABLE ROW LEVEL SECURITY;

COMMIT;
