"""
Modelos SQLAlchemy que reflejan las tablas de Supabase.

Tablas del equipo (no se modifican): usuarios, perfil_estudiante, solicitudes,
catalogo_tratamientos.
Tablas de este backend (se crean solas al arrancar con create_all, que nunca altera una
tabla que ya existe; un cambio de columnas necesita un script en migraciones/):
- perfiles y estudiante:  perfil_paciente, verificaciones_estudiante, ramos_estudiante, requerimientos
- solicitudes y vínculo:  solicitud_detalle, postulaciones
  citas: la atención que estudiante y paciente acuerdan en el chat (fecha, hora y lugar). Reutiliza la tabla
  antigua "citas" de Supabase; necesita la migración 006 para aceptar los estados nuevos
- chat y moderación:      mensajes, advertencias, reportes, estado_cuenta, avisos_usuario,
                          cierres_moderacion, conversaciones_archivadas, bloqueos_chat
- búsqueda semántica:     retroalimentacion_busqueda
- datos del paciente:     respuestas_nota (lo que responde a la nota de la atención; la IA no la lee)
- publicaciones:          reportes_publicacion (estudiantes que reportan solicitudes de pacientes)
- seguridad:              intentos_login (contraseñas erróneas seguidas por correo)
"""
from sqlalchemy import (
    DDL, Boolean, CheckConstraint, Column, Date, ForeignKey, Integer, String, Text,
    TIMESTAMP, UniqueConstraint, event,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.catalogos import (
    CATEGORIAS_MODERACION, DECISIONES_INASISTENCIA, DECISIONES_PUBLICACION, DECISIONES_REPORTE, ESTADOS_CERTIFICADO,
    ESTADOS_CITA_EN_BASE, ESTADOS_CUENTA, ESTADOS_POSTULACION, ESTADOS_REPORTE, ESTADOS_REQUERIMIENTO,
    ESTADOS_VERIFICACION, ORIGENES_REPORTE, TIPOS_INASISTENCIA, sql_in,
)
from app.database import Base


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    nombre_completo = Column(String(150), nullable=False)
    correo = Column(String(150), unique=True, nullable=False, index=True)
    contrasena_hash = Column(String(255), nullable=False)  # nunca texto plano
    rol = Column(String(20), nullable=False)  # 'estudiante' | 'paciente' | 'admin'
    fecha_registro = Column(TIMESTAMP, server_default=func.now())
    rut = Column(String(20), unique=True, index=True)

    __table_args__ = (
        CheckConstraint("rol IN ('estudiante', 'paciente', 'admin')", name="chk_rol"),
    )

    perfil_estudiante = relationship(
        "PerfilEstudiante",
        back_populates="usuario",
        uselist=False,
        cascade="all, delete-orphan",
    )
    perfil_paciente = relationship(
        "PerfilPaciente",
        back_populates="usuario",
        uselist=False,
        cascade="all, delete-orphan",
    )


class PerfilEstudiante(Base):
    __tablename__ = "perfil_estudiante"

    usuario_id = Column(
        Integer,
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        primary_key=True,
    )
    universidad = Column(String(150), nullable=False)
    ano_carrera = Column(Integer, nullable=False)
    comuna_atencion = Column(String(100), nullable=False)
    disponibilidad = Column(Text)
    estado_verificacion = Column(String(30), default="No verificado")
    # Ruta (en el bucket privado "certificados") del último certificado subido.
    # El historial completo y los motivos de rechazo están en `verificaciones_estudiante`.
    certificado_documento = Column(String(255))

    __table_args__ = (
        CheckConstraint(
            f"estado_verificacion IN ({sql_in(ESTADOS_VERIFICACION)})",
            name="chk_estado_verificacion",
        ),
    )

    usuario = relationship("Usuario", back_populates="perfil_estudiante")


class VerificacionEstudiante(Base):
    """
    Cada certificado de alumno regular que sube un estudiante (historial).
    Guardamos todos, no solo el último: sirve para auditar y para renovar.
    """
    __tablename__ = "verificaciones_estudiante"

    id = Column(Integer, primary_key=True, index=True)
    estudiante_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    archivo = Column(String(255), nullable=False)          # ruta dentro del bucket
    tipo_contenido = Column(String(50), nullable=False)    # application/pdf | image/png | image/jpeg
    tamano_bytes = Column(Integer, nullable=False)
    estado = Column(String(20), nullable=False, default="Pendiente")
    motivo = Column(Text)                                  # por qué se rechazó (se muestra al estudiante)
    resuelta_por = Column(String(20))                      # 'sistema' | 'admin'
    fecha_subida = Column(TIMESTAMP, server_default=func.now())
    fecha_resolucion = Column(TIMESTAMP)
    fecha_emision = Column(Date)                           # emisión según la UNAB; define el semestre de vigencia

    __table_args__ = (
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_CERTIFICADO)})", name="chk_estado_certificado"),
    )

    estudiante = relationship("Usuario")


class PerfilPaciente(Base):
    __tablename__ = "perfil_paciente"

    usuario_id = Column(
        Integer,
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        primary_key=True,
    )
    comuna = Column(String(100))
    tratamiento_requerido = Column(String(150))
    descripcion = Column(Text)
    disponibilidad = Column(Text)

    usuario = relationship("Usuario", back_populates="perfil_paciente")


class RamoEstudiante(Base):
    """Un ramo/clínica del estudiante, con su tutor y su horario semanal."""
    __tablename__ = "ramos_estudiante"

    id = Column(Integer, primary_key=True, index=True)
    estudiante_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ramo = Column(String(100), nullable=False)
    area = Column(String(30), nullable=False, default="otra")
    tutor = Column(String(150))
    dia_semana = Column(String(15))
    hora_inicio = Column(String(5))  # "08:30"
    hora_fin = Column(String(5))     # "12:30"
    clinica = Column(String(150))
    lugar = Column(String(200))


class Requerimiento(Base):
    """Procedimiento clínico obligatorio que el estudiante declara (con su tutor)."""
    __tablename__ = "requerimientos"

    id = Column(Integer, primary_key=True, index=True)
    estudiante_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tratamiento = Column(String(150), nullable=False)
    area = Column(String(30), nullable=False, default="otra")
    tutor = Column(String(150), nullable=False)
    catedra = Column(String(150))
    cantidad_requerida = Column(Integer, nullable=False, default=1)
    cantidad_completada = Column(Integer, nullable=False, default=0)
    plazo = Column(Date)
    detalle = Column(Text)
    estado = Column(String(20), nullable=False, default="Abierto")
    fecha_creacion = Column(TIMESTAMP, server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_REQUERIMIENTO)})", name="chk_estado_requerimiento"),
        CheckConstraint("cantidad_requerida >= 1", name="chk_cantidad_requerida"),
        CheckConstraint("cantidad_completada >= 0", name="chk_cantidad_completada"),
    )

    estudiante = relationship("Usuario")


class CatalogoTratamiento(Base):
    """
    Tabla del EQUIPO (no se modifica). Es el catálogo al que la IA clasifica
    cada solicitud (solicitudes.tratamiento_clasificado_id).
    """
    __tablename__ = "catalogo_tratamientos"

    id = Column(Integer, primary_key=True)
    nombre_oficial = Column(String(150), nullable=False)
    descripcion_tecnica = Column(Text)


class Solicitud(Base):
    """
    Necesidad de atención dental que publica un paciente.

    La tabla `solicitudes` es del EQUIPO (ya existía en Supabase y no se altera):
    sus columnas se usan tal cual, y la IA completa `tratamiento_clasificado_id`.
    Lo que esa tabla no tiene (título, área, urgencia, disponibilidad…) vive en
    `solicitud_detalle`. El estado de la tabla del equipo solo admite
    Buscando / Asignado / Cancelado; los estados que ve la API (Abierta,
    En Revisión, Asignada, Completada, Cancelada) se derivan en `estado_api`.
    """
    __tablename__ = "solicitudes"

    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    descripcion = Column("descripcion_coloquial", Text, nullable=False)
    tratamiento_clasificado_id = Column(Integer, ForeignKey("catalogo_tratamientos.id"))
    comuna = Column("comuna_paciente", String(100), nullable=False)
    estado = Column(String(20), default="Buscando")  # Buscando | Asignado | Cancelado
    fecha_creacion = Column("fecha_solicitud", TIMESTAMP, server_default=func.now())

    # Mismo CHECK que la tabla real, para que los tests lo detecten si se rompe.
    __table_args__ = (
        CheckConstraint("estado IN ('Buscando', 'Asignado', 'Cancelado')", name="solicitudes_estado_check"),
    )

    paciente = relationship("Usuario")
    tratamiento_clasificado = relationship("CatalogoTratamiento")
    detalle = relationship(
        "SolicitudDetalle", back_populates="solicitud", uselist=False,
        cascade="all, delete-orphan", lazy="joined",
    )
    postulaciones = relationship(
        "Postulacion", back_populates="solicitud", cascade="all, delete-orphan", lazy="selectin",
    )

    @property
    def codigo(self) -> str:
        return f"SOL-{self.id:04d}"

    @property
    def abierta(self) -> bool:
        """Se puede postular / solicitar mientras el equipo la tenga en 'Buscando'."""
        return self.estado == "Buscando"

    # --- campos de solicitud_detalle (con valores por defecto si la fila la creó otra app) ---
    @property
    def titulo(self) -> str:
        if self.detalle and self.detalle.titulo:
            return self.detalle.titulo
        texto = self.descripcion or ""
        return texto if len(texto) <= 60 else texto[:57] + "…"

    @property
    def area(self) -> str:
        return self.detalle.area if self.detalle else "diagnostico"

    @property
    def urgente(self) -> bool:
        return bool(self.detalle and self.detalle.urgente)

    @property
    def distancia_max_km(self):
        return self.detalle.distancia_max_km if self.detalle else None

    @property
    def disponibilidad(self):
        return self.detalle.disponibilidad if self.detalle else None

    @property
    def preferencia(self):
        return self.detalle.preferencia if self.detalle else None

    @property
    def estado_api(self) -> str:
        """Abierta | En Revisión | Asignada | Completada | Cancelada (ver ESTADOS_SOLICITUD)."""
        if self.estado == "Cancelado":
            return "Cancelada"
        if self.estado == "Asignado":
            return "Completada" if self.detalle and self.detalle.completada_en else "Asignada"
        pendientes = any(p.estado == "Pendiente" for p in self.postulaciones)
        return "En Revisión" if pendientes else "Abierta"


class SolicitudDetalle(Base):
    """Datos extra de una solicitud que la tabla del equipo no tiene (1 a 1)."""
    __tablename__ = "solicitud_detalle"

    solicitud_id = Column(
        Integer, ForeignKey("solicitudes.id", ondelete="CASCADE"), primary_key=True
    )
    titulo = Column(String(200))
    area = Column(String(30), nullable=False, default="diagnostico")
    urgente = Column(Boolean, nullable=False, default=False)
    distancia_max_km = Column(Integer)
    disponibilidad = Column(Text)
    preferencia = Column(String(150))  # ej: "Clínica U. de Chile preferente"
    completada_en = Column(TIMESTAMP)  # cuándo el estudiante marcó el tratamiento como realizado

    solicitud = relationship("Solicitud", back_populates="detalle")


class Postulacion(Base):
    """
    Vínculo entre una solicitud (paciente) y un estudiante. Lo inicia cualquiera
    de los dos (iniciada_por) y lo responde la contraparte.
    """
    __tablename__ = "postulaciones"

    id = Column(Integer, primary_key=True, index=True)
    solicitud_id = Column(
        Integer, ForeignKey("solicitudes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    estudiante_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requerimiento_id = Column(Integer, ForeignKey("requerimientos.id", ondelete="SET NULL"))
    iniciada_por = Column(String(20), nullable=False)  # 'estudiante' | 'paciente'
    estado = Column(String(20), nullable=False, default="Pendiente")
    mensaje = Column(Text)
    fecha_creacion = Column(TIMESTAMP, server_default=func.now())
    fecha_respuesta = Column(TIMESTAMP)

    __table_args__ = (
        UniqueConstraint("solicitud_id", "estudiante_id", name="uq_postulacion_solicitud_estudiante"),
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_POSTULACION)})", name="chk_estado_postulacion"),
        CheckConstraint("iniciada_por IN ('estudiante', 'paciente')", name="chk_iniciada_por"),
    )

    solicitud = relationship("Solicitud", back_populates="postulaciones")
    estudiante = relationship("Usuario")
    requerimiento = relationship("Requerimiento")
    mensajes = relationship("Mensaje", back_populates="postulacion", cascade="all, delete-orphan")
    citas = relationship(
        "Cita", cascade="all, delete-orphan", passive_deletes=True, order_by="Cita.id.desc()", back_populates="postulacion"
    )
    cierre_moderacion = relationship(
        "CierreModeracion", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )
    archivo_chat = relationship(
        "ConversacionArchivada", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )
    bloqueo_chat = relationship(
        "BloqueoChat", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )


class Cita(Base):
    """
    Atención acordada en el chat. La propone el estudiante (fecha, hora, lugar y una nota) y la acepta el paciente.
    Estados: Propuesta -> Aceptada | Rechazada | Retirada; Aceptada -> Cancelada (por el estudiante),
    Cancelada paciente, Realizada o No asistió. `notas` guarda la descripción corta.
    Las horas se guardan como hora de la pared de Chile (ver servicios.ahora_chile).
    """
    __tablename__ = "citas"

    id = Column(Integer, primary_key=True, index=True)
    postulacion_id = Column(
        Integer, ForeignKey("postulaciones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fecha_hora = Column(TIMESTAMP, nullable=False)
    lugar = Column(String(200))
    notas = Column(Text)
    estado = Column(String(20), nullable=False, default="Propuesta")
    fecha_creacion = Column(TIMESTAMP, server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_CITA_EN_BASE)})", name="chk_estado_cita"),
    )

    postulacion = relationship("Postulacion", back_populates="citas")
    inasistencia = relationship(
        "Inasistencia", uselist=False, cascade="all, delete-orphan", passive_deletes=True, back_populates="cita"
    )
    respuesta_nota = relationship("RespuestaNota", uselist=False, cascade="all, delete-orphan", passive_deletes=True)


class RespuestaNota(Base):
    """
    Lo que el paciente responde a la nota de una atención (por ejemplo, el RUT o teléfono que el estudiante pidió).
    Solo la ven ese paciente y ese estudiante: no la lee la IA ni la moderación y no se copia en los reportes sin
    ocultar los datos. Se borra si la atención se rechaza, retira o cancela, cuando el paciente quiere, y junto con
    el historial del chat.
    """
    __tablename__ = "respuestas_nota"

    id = Column(Integer, primary_key=True, index=True)
    cita_id = Column(Integer, ForeignKey("citas.id", ondelete="CASCADE"), nullable=False, unique=True)
    texto = Column(Text)                      # None = el paciente borró lo que había enviado
    enviada_en = Column(TIMESTAMP)
    vista_en = Column(TIMESTAMP)              # cuándo la vio el estudiante
    borrada_en = Column(TIMESTAMP)


class ReportePublicacion(Base):
    """
    Reporte de un estudiante sobre una solicitud publicada por un paciente. Guarda una copia del texto reportado
    (el paciente puede editarlo o borrarlo). Una 'advertencia' cuenta como las del chat (ver sanciones.py).
    """
    __tablename__ = "reportes_publicacion"

    id = Column(Integer, primary_key=True, index=True)
    solicitud_id = Column(Integer, ForeignKey("solicitudes.id", ondelete="SET NULL"), index=True)
    reportante_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))
    reportado_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    motivo = Column(String(20), nullable=False)       # clave de MOTIVOS_PUBLICACION
    detalle = Column(Text)
    copia = Column(Text, nullable=False)
    estado = Column(String(15), nullable=False, default="Pendiente", index=True)
    decision = Column(String(15))
    nota_admin = Column(Text)
    suspension_dias = Column(Integer)
    resuelto_por = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))
    fecha_creacion = Column(TIMESTAMP, nullable=False)
    fecha_resolucion = Column(TIMESTAMP)

    __table_args__ = (
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_REPORTE)})", name="chk_estado_reporte_publicacion"),
        CheckConstraint(
            f"decision IS NULL OR decision IN ({sql_in(DECISIONES_PUBLICACION)})", name="chk_decision_reporte_publicacion"
        ),
    )

    reportado = relationship("Usuario", foreign_keys=[reportado_id])
    reportante = relationship("Usuario", foreign_keys=[reportante_id])


class IntentoLogin(Base):
    """
    Contraseñas erróneas seguidas de un correo (exista o no la cuenta). Se guarda en la base porque en Vercel la
    memoria no se comparte entre peticiones. Reglas en app/limite_login.py.
    """
    __tablename__ = "intentos_login"

    correo = Column(String(150), primary_key=True)
    fallos = Column(Integer, nullable=False, default=0)
    ultimo = Column(TIMESTAMP, nullable=False, index=True)
    bloqueado_hasta = Column(TIMESTAMP)


# En Supabase, una tabla del esquema público sin RLS se puede leer con la clave pública de la API. Estas guardan datos
# personales: se activa RLS al crearlas (sin políticas, solo entra el backend, que se conecta directo a Postgres).
for _tabla in (RespuestaNota.__table__, ReportePublicacion.__table__, IntentoLogin.__table__):
    event.listen(
        _tabla, "after_create",
        DDL(f"ALTER TABLE {_tabla.name} ENABLE ROW LEVEL SECURITY").execute_if(dialect="postgresql"),
    )


class Inasistencia(Base):
    """
    Quien debía asistir (el paciente o el estudiante) canceló con menos de 1 hora de aviso o no llegó a la atención
    acordada. `responsable_id` es esa persona. Cada parte tiene su propio texto: `nota_estudiante` es lo que dijo el
    estudiante y `explicacion_paciente` lo que dijo el paciente (la nota de quien reporta o la explicación de quien
    falló, que es opcional). Un administrador decide si cuenta como strike o se descarta.
    """
    __tablename__ = "inasistencias"

    id = Column(Integer, primary_key=True, index=True)
    cita_id = Column(Integer, ForeignKey("citas.id", ondelete="CASCADE"), nullable=False, unique=True)
    postulacion_id = Column(Integer, ForeignKey("postulaciones.id", ondelete="SET NULL"))
    estudiante_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    paciente_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    responsable_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo = Column(String(20), nullable=False)
    nota_estudiante = Column(Text)
    explicacion_paciente = Column(Text)
    explicada_en = Column(TIMESTAMP)
    estado = Column(String(15), nullable=False, default="Pendiente", index=True)
    decision = Column(String(10))
    nota_admin = Column(Text)
    resuelto_por = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))
    fecha_creacion = Column(TIMESTAMP, nullable=False)
    fecha_resolucion = Column(TIMESTAMP)

    __table_args__ = (
        CheckConstraint(f"tipo IN ({sql_in(TIPOS_INASISTENCIA)})", name="chk_tipo_inasistencia"),
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_REPORTE)})", name="chk_estado_inasistencia"),
        CheckConstraint(
            f"decision IS NULL OR decision IN ({sql_in(DECISIONES_INASISTENCIA)})", name="chk_decision_inasistencia"
        ),
    )

    cita = relationship("Cita", back_populates="inasistencia")
    paciente = relationship("Usuario", foreign_keys=[paciente_id])
    estudiante = relationship("Usuario", foreign_keys=[estudiante_id])


class Mensaje(Base):
    """
    Mensaje del chat de una postulación (la conversación es la postulación).
    Solo lo ven el paciente y el estudiante de esa postulación. Cuando la conversación
    se cierra (cancelada o tratamiento terminado) el historial se borra a los 30 días.
    """
    __tablename__ = "mensajes"

    id = Column(Integer, primary_key=True, index=True)
    postulacion_id = Column(
        Integer, ForeignKey("postulaciones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    autor_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    contenido = Column(Text, nullable=False)
    fecha_creacion = Column(TIMESTAMP, nullable=False)  # la pone la app (misma hora que el resto)
    leido_en = Column(TIMESTAMP)  # NULL = la otra persona todavía no lo ve

    postulacion = relationship("Postulacion", back_populates="mensajes")


class RetroalimentacionBusqueda(Base):
    """
    Opinión anónima sobre una sugerencia de la búsqueda semántica ("¿Te sirvió?").

    No guarda el texto que escribió el paciente ni quién opinó: solo qué procedimiento se
    sugirió, con qué nivel de coincidencia y si la sugerencia fue útil. Sirve para medir
    qué tan bien funciona el buscador con personas reales.
    """
    __tablename__ = "retroalimentacion_busqueda"

    id = Column(Integer, primary_key=True, index=True)
    procedimiento_id = Column(String(50), index=True)  # id del catálogo; NULL si no hubo sugerencia
    coincidencia = Column(String(10))                  # 'alta' | 'media' | 'baja'
    util = Column(Boolean, nullable=False)
    fecha = Column(TIMESTAMP, server_default=func.now())


# ---------------------------------------------------------------------------
# Moderación del chat (Épica 5). Tablas propias: no se altera `usuarios` del equipo.
# ---------------------------------------------------------------------------
class EstadoCuenta(Base):
    """
    Sanción vigente de un usuario. Si no tiene fila, la cuenta está activa.
    'suspendido' tiene fecha de término (time-out); 'baneado' no.
    """
    __tablename__ = "estado_cuenta"

    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    estado = Column(String(20), nullable=False, default="activo")
    suspendido_hasta = Column(TIMESTAMP)
    motivo = Column(Text)  # se le muestra a la persona al intentar entrar
    actualizado_en = Column(TIMESTAMP)

    __table_args__ = (
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_CUENTA)})", name="chk_estado_cuenta"),
    )


class Advertencia(Base):
    """
    Mensaje que la moderación bloqueó (no llegó a la otra persona). Sirve de evidencia.
    `cuenta` = suma para las 3 advertencias (los mensajes fuera de tema solo avisan).
    """
    __tablename__ = "advertencias"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    postulacion_id = Column(Integer, ForeignKey("postulaciones.id", ondelete="CASCADE"), index=True)
    categoria = Column(String(20), nullable=False)
    fuente = Column(String(10), nullable=False)       # 'reglas' | 'ia'
    contenido = Column(Text, nullable=False)          # el mensaje bloqueado
    cuenta = Column(Boolean, nullable=False, default=True)
    receptor_avisado = Column(Boolean, nullable=False, default=False)
    fecha = Column(TIMESTAMP, nullable=False)

    __table_args__ = (
        CheckConstraint(f"categoria IN ({sql_in(CATEGORIAS_MODERACION)})", name="chk_categoria_advertencia"),
    )


class Reporte(Base):
    """
    Reporte de conducta: lo crea una persona desde el chat ('usuario') o el sistema al
    llegar a 3 advertencias ('automatico'). Guarda una copia de los últimos mensajes,
    porque el chat se borra a los 30 días de cerrado. El admin lo resuelve (decision).
    """
    __tablename__ = "reportes"

    id = Column(Integer, primary_key=True, index=True)
    postulacion_id = Column(Integer, ForeignKey("postulaciones.id", ondelete="SET NULL"))
    reportante_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))  # NULL si es automático
    reportado_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    origen = Column(String(15), nullable=False)
    motivo = Column(Text, nullable=False)
    evidencia = Column(Text)                           # JSON con los últimos mensajes
    estado = Column(String(15), nullable=False, default="Pendiente")
    decision = Column(String(15))
    nota_admin = Column(Text)
    suspension_dias = Column(Integer)
    resuelto_por = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))
    fecha_creacion = Column(TIMESTAMP, nullable=False)
    fecha_resolucion = Column(TIMESTAMP)

    __table_args__ = (
        CheckConstraint(f"estado IN ({sql_in(ESTADOS_REPORTE)})", name="chk_estado_reporte"),
        CheckConstraint(f"origen IN ({sql_in(ORIGENES_REPORTE)})", name="chk_origen_reporte"),
        CheckConstraint(
            f"decision IS NULL OR decision IN ({sql_in(DECISIONES_REPORTE)})", name="chk_decision_reporte"
        ),
    )

    reportado = relationship("Usuario", foreign_keys=[reportado_id])
    reportante = relationship("Usuario", foreign_keys=[reportante_id])


class AceptacionTerminos(Base):
    """Constancia de que una persona aceptó los términos y la política de datos (con la versión que leyó)."""
    __tablename__ = "aceptaciones_terminos"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    version = Column(String(20), nullable=False)
    fecha = Column(TIMESTAMP, nullable=False, server_default=func.now())


class AvisoUsuario(Base):
    """Aviso corto para una persona (ej. "tu postulación se canceló"). Se muestra una vez."""
    __tablename__ = "avisos_usuario"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(
        Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    texto = Column(Text, nullable=False)
    fecha = Column(TIMESTAMP, nullable=False)
    leido_en = Column(TIMESTAMP)


class CierreModeracion(Base):
    """
    Marca una conversación detenida por la moderación (porque una de las dos cuentas fue
    baneada). La contraparte ve en el chat un mensaje explicándolo.
    """
    __tablename__ = "cierres_moderacion"

    postulacion_id = Column(Integer, ForeignKey("postulaciones.id", ondelete="CASCADE"), primary_key=True)
    fecha = Column(TIMESTAMP, nullable=False)


class ConversacionArchivada(Base):
    """
    Una de las dos personas archivó el chat de una postulación: queda de solo lectura para
    ambas y solo quien lo archivó puede reabrirlo. No cambia la postulación.
    """
    __tablename__ = "conversaciones_archivadas"

    postulacion_id = Column(Integer, ForeignKey("postulaciones.id", ondelete="CASCADE"), primary_key=True)
    archivada_por = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    fecha = Column(TIMESTAMP, nullable=False)


class BloqueoChat(Base):
    """
    Una de las dos personas bloqueó al otro en el chat de una postulación: queda de solo
    lectura para ambas y solo quien bloqueó puede desbloquear.
    """
    __tablename__ = "bloqueos_chat"

    postulacion_id = Column(Integer, ForeignKey("postulaciones.id", ondelete="CASCADE"), primary_key=True)
    bloqueado_por = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    fecha = Column(TIMESTAMP, nullable=False)
