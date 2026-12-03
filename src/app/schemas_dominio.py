"""
Esquemas Pydantic del dominio de DentMatch: ramos, requerimientos, solicitudes,
postulaciones, chat, resumen y administración.
(Los de login/registro/perfil siguen en schemas.py.)
"""
from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict

from app.catalogos import AREAS, DIAS_SEMANA, ESTADOS_VERIFICACION, MOTIVOS_PUBLICACION

Area = Literal[tuple(AREAS)]
DiaSemana = Literal[tuple(DIAS_SEMANA)]
Verificacion = Literal[tuple(ESTADOS_VERIFICACION)]
HORA = r"^([01]\d|2[0-3]):[0-5]\d$"  # "08:30"


# ---------- RAMOS (clínicas del estudiante) ----------
class RamoIn(BaseModel):
    ramo: str = Field(..., min_length=2, max_length=100)
    area: Area = "otra"
    tutor: Optional[str] = Field(None, max_length=150)
    dia_semana: Optional[DiaSemana] = None
    hora_inicio: Optional[str] = Field(None, pattern=HORA)
    hora_fin: Optional[str] = Field(None, pattern=HORA)
    clinica: Optional[str] = Field(None, max_length=150)
    lugar: Optional[str] = Field(None, max_length=200)


class RamoOut(RamoIn):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ---------- REQUERIMIENTOS ----------
class RequerimientoIn(BaseModel):
    tratamiento: str = Field(..., min_length=2, max_length=150)
    area: Area = "otra"
    tutor: str = Field(..., min_length=2, max_length=150)
    catedra: Optional[str] = Field(None, max_length=150)
    cantidad_requerida: int = Field(1, ge=1, le=50)
    plazo: Optional[date] = None
    detalle: Optional[str] = None


class RequerimientoUpdate(BaseModel):
    tratamiento: Optional[str] = Field(None, min_length=2, max_length=150)
    area: Optional[Area] = None
    tutor: Optional[str] = Field(None, min_length=2, max_length=150)
    catedra: Optional[str] = Field(None, max_length=150)
    cantidad_requerida: Optional[int] = Field(None, ge=1, le=50)
    plazo: Optional[date] = None
    detalle: Optional[str] = None


class AvanceIn(BaseModel):
    cantidad: int = Field(1, ge=1, le=50)


class RequerimientoOut(BaseModel):
    id: int
    tratamiento: str
    area: str
    area_nombre: str
    tutor: str
    catedra: Optional[str] = None
    cantidad_requerida: int
    cantidad_completada: int
    restantes: int
    plazo: Optional[date] = None
    detalle: Optional[str] = None
    estado: str
    fecha_creacion: Optional[datetime] = None
    postulaciones_pendientes: int = 0


# ---------- SOLICITUDES (paciente) ----------
class SolicitudIn(BaseModel):
    titulo: str = Field(..., min_length=3, max_length=200)
    descripcion: str = Field(..., min_length=10, max_length=500)
    area: Area = "diagnostico"
    urgente: bool = False
    comuna: Optional[str] = Field(None, max_length=100)
    distancia_max_km: Optional[int] = Field(None, ge=1, le=100)
    disponibilidad: Optional[str] = None
    preferencia: Optional[str] = Field(None, max_length=150)


class SolicitudUpdate(BaseModel):
    titulo: Optional[str] = Field(None, min_length=3, max_length=200)
    descripcion: Optional[str] = Field(None, min_length=10, max_length=500)
    area: Optional[Area] = None
    urgente: Optional[bool] = None
    comuna: Optional[str] = Field(None, max_length=100)
    distancia_max_km: Optional[int] = Field(None, ge=1, le=100)
    disponibilidad: Optional[str] = None
    preferencia: Optional[str] = Field(None, max_length=150)


class SolicitudOut(BaseModel):
    id: int
    codigo: str
    titulo: str
    descripcion: str
    area: str
    area_nombre: str
    urgente: bool
    comuna: Optional[str] = None
    distancia_max_km: Optional[int] = None
    disponibilidad: Optional[str] = None
    preferencia: Optional[str] = None
    estado: str
    fecha_creacion: Optional[datetime] = None
    total_postulaciones: int = 0
    postulaciones_pendientes: int = 0


# ---------- CASOS (lo que ve el estudiante) ----------
class CasoOut(BaseModel):
    id: int
    codigo: str
    titulo: str
    descripcion: str
    area: str
    area_nombre: str
    urgente: bool
    comuna: Optional[str] = None
    disponibilidad: Optional[str] = None
    paciente: str  # nombre abreviado
    estado: str
    fecha_creacion: Optional[datetime] = None
    mi_postulacion_id: Optional[int] = None
    mi_postulacion_estado: Optional[str] = None
    # Pendiente y la inició el paciente: el estudiante decide (aceptar o rechazar).
    mi_postulacion_puede_responder: bool = False
    ya_reportado: bool = False                  # reporté esta publicación y espera revisión


# ---------- ESTUDIANTES (lo que ve el paciente) ----------
class RequerimientoResumen(BaseModel):
    id: int
    tratamiento: str
    area: str
    tutor: str
    restantes: int


class EstudianteOut(BaseModel):
    id: int
    nombre: str  # abreviado
    universidad: str
    ano_carrera: int
    comuna_atencion: str
    disponibilidad: Optional[str] = None
    estado_verificacion: Optional[str] = None
    areas: List[str] = []
    tutores: List[str] = []
    ramos: List[str] = []
    requerimientos_abiertos: List[RequerimientoResumen] = []
    mi_postulacion_estado: Optional[str] = None
    # Coincidencia con la solicitud del paciente (0 a 100, ver app/matching.py).
    # Solo viene cuando se pide con ?solicitud_id= o en los resultados de la búsqueda.
    puntaje: Optional[int] = None
    motivos: List[str] = []
    # Lo que no coincide (hoy solo la disponibilidad), para mostrarlo al final de los motivos.
    desajustes: List[str] = []


# ---------- POSTULACIONES ----------
class PostulacionIn(BaseModel):
    solicitud_id: int
    # Lo envía el paciente (a quién solicita). Si postula un estudiante, se ignora.
    estudiante_id: Optional[int] = None
    requerimiento_id: Optional[int] = None
    mensaje: Optional[str] = Field(None, max_length=1000)


class RespuestaIn(BaseModel):
    accion: Literal["aceptar", "rechazar"]


class SolicitudResumen(BaseModel):
    id: int
    codigo: str
    titulo: str
    area: str
    estado: str
    comuna: Optional[str] = None


class ParticipanteOut(BaseModel):
    id: int
    nombre: str  # abreviado


class PostulacionOut(BaseModel):
    id: int
    solicitud: SolicitudResumen
    estudiante: ParticipanteOut
    paciente: ParticipanteOut
    requerimiento: Optional[RequerimientoResumen] = None
    iniciada_por: str
    estado: str
    mensaje: Optional[str] = None
    fecha_creacion: Optional[datetime] = None
    fecha_respuesta: Optional[datetime] = None
    puede_responder: bool = False


# ---------- RESUMEN (cabecera de cada portal) ----------
class ResumenOut(BaseModel):
    rol: str
    # estudiante
    requerimientos_abiertos: Optional[int] = None
    requerimientos_completados: Optional[int] = None
    postulaciones_recibidas: Optional[int] = None  # de pacientes, esperando mi respuesta
    ramos: Optional[List[str]] = None
    # paciente
    solicitudes_activas: Optional[int] = None
    tratamientos_completados: Optional[int] = None
    # ambos
    postulaciones_pendientes: int = 0  # esperando respuesta de la otra parte
    notificaciones: int = 0  # cosas que requieren mi acción
    estado_verificacion: Optional[str] = None  # solo estudiante


# ---------- ADMIN ----------
class EstudianteAdminOut(BaseModel):
    id: int
    nombre_completo: str
    correo: str
    rut: Optional[str] = None
    universidad: str
    ano_carrera: int
    estado_verificacion: Optional[str] = None
    certificado_documento: Optional[str] = None
    # Para revisar la solicitud con todo a la vista (datos + último certificado).
    fecha_registro: Optional[datetime] = None
    certificado_fecha: Optional[datetime] = None
    certificado_tipo: Optional[str] = None
    certificado_revision: Optional[str] = None   # 'Pendiente' | 'Aprobada' | 'Rechazada'
    certificado_resuelto_por: Optional[str] = None  # 'sistema' | 'admin'
    certificado_motivo: Optional[str] = None


class VerificacionIn(BaseModel):
    estado: Verificacion
    # Se muestra al estudiante cuando el estado es "Rechazado" (qué debe corregir).
    motivo: Optional[str] = Field(None, max_length=500)


class VerificacionEstadoOut(BaseModel):
    """Estado de verificación del estudiante, para su portal."""
    estado: str
    mensaje: str
    motivo: Optional[str] = None
    certificado_subido: bool = False
    fecha_subida: Optional[datetime] = None
    puede_subir: bool = True
    vence_el: Optional[date] = None        # fin del semestre del certificado (solo Activo)
    en_gracia: bool = False                # el semestre terminó y corre el plazo para renovar
    acceso_hasta: Optional[date] = None    # último día con acceso mientras está en gracia


# ---------- CHAT ----------
class MensajeIn(BaseModel):
    contenido: str = Field(..., min_length=1, max_length=1000)


class MensajeOut(BaseModel):
    id: int
    mio: bool                      # lo escribí yo (se dibuja a la derecha)
    contenido: str
    fecha_creacion: datetime
    leido: bool                    # la otra persona ya lo vio


class ConversacionOut(BaseModel):
    postulacion_id: int
    solicitud_codigo: str
    titulo: str
    otra_parte: ParticipanteOut
    puede_escribir: bool           # solo con la postulación Aceptada y el tratamiento en curso
    no_leidos: int
    ultimo_mensaje: Optional[str] = None
    ultima_fecha: Optional[datetime] = None
    se_borra_el: Optional[datetime] = None  # solo si la conversación está cerrada
    cerrada_por_moderacion: bool = False
    mensaje_cierre: Optional[str] = None    # explicación para quien no fue sancionado
    archivada: bool = False                 # una de las dos personas la archivó (solo lectura, se puede reabrir)
    archivada_por_mi: bool = False          # la archivé yo: solo yo puedo reabrirla
    bloqueada: bool = False                 # una de las dos personas bloqueó al otro (solo lectura)
    bloqueada_por_mi: bool = False          # bloqueé yo: solo yo puedo desbloquear


class MensajeInapropiadoOut(BaseModel):
    """Mensaje que la moderación bloqueó y no llegó: se muestra solo si quien lo lee decide verlo."""
    id: int
    contenido: str
    categoria: str
    fecha: datetime


# ---------- ATENCIÓN ACORDADA (citas) E INASISTENCIAS ----------
class InasistenciaOut(BaseModel):
    """Lo que ven el paciente y el estudiante de una inasistencia registrada."""
    id: int
    tipo: str                                   # 'cancelacion_tardia' | 'no_asistio'
    estado: str                                 # 'Pendiente' | 'Resuelto'
    responsable_rol: str = "paciente"           # quién faltó: 'paciente' | 'estudiante'
    contra_mi: bool = False                     # la inasistencia es de quien está mirando (él o ella faltó)
    puede_explicar: bool = False                # quien faltó aún puede escribir su explicación (opcional)
    explicacion: Optional[str] = None           # solo la ve quien la escribió; la lee el administrador


class RespuestaNotaOut(BaseModel):
    """Lo que el paciente respondió a la nota de la atención. La IA no lee estos datos."""
    texto: Optional[str] = None                 # None si la borró (o si ya no corresponde mostrarla)
    enviada_en: Optional[datetime] = None
    vista_en: Optional[datetime] = None         # cuándo la vio el estudiante
    borrada_en: Optional[datetime] = None


class CitaOut(BaseModel):
    id: int
    estado: str
    fecha_hora: datetime
    lugar: Optional[str] = None
    descripcion: Optional[str] = None
    # Lo que ESTA persona puede hacer ahora: responder, retirar, cancelar, realizada, no_asistio.
    acciones: List[str] = []
    cancelacion_tardia: bool = False            # si el paciente cancela ahora, cuenta como inasistencia
    inasistencia: Optional[InasistenciaOut] = None
    respuesta_nota: Optional[RespuestaNotaOut] = None
    puede_responder_nota: bool = False          # soy el paciente y puedo enviar o cambiar mi respuesta
    puede_borrar_respuesta: bool = False        # soy el paciente y hay algo mío que borrar


class DatosNotaIn(BaseModel):
    texto: str = Field(..., min_length=3, max_length=500)
    consentimiento: Literal[True]               # autoriza que el estudiante de esta conversación vea los datos


class ReporteAtencionIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=300)


class CitaIn(BaseModel):
    postulacion_id: int
    fecha_hora: datetime
    lugar: str = Field(..., min_length=3, max_length=150)
    descripcion: Optional[str] = Field(None, max_length=300)


class RespuestaCitaIn(BaseModel):
    accion: Literal["aceptar", "rechazar"]


class NoAsistioIn(BaseModel):
    nota: Optional[str] = Field(None, max_length=300)


class ExplicacionIn(BaseModel):
    texto: str = Field(..., min_length=5, max_length=500)


class HiloOut(BaseModel):
    conversacion: ConversacionOut
    mensajes: List[MensajeOut]
    cita: Optional[CitaOut] = None               # la atención acordada más reciente de esta conversación
    puede_proponer: bool = False                 # el estudiante puede proponer una atención ahora
    # Lo que escribió la otra persona y se bloqueó; solo cuando su cuenta fue sancionada (chat detenido).
    mensajes_inapropiados: List[MensajeInapropiadoOut] = []
    puede_reportar: bool = False                 # ya hay suficientes mensajes y no reporté aún
    puede_reportar_atencion: bool = False        # hay una atención y no tengo un reporte pendiente aquí
    aviso_moderacion: Optional[str] = None       # recordatorio de "Reportar" tras un mensaje bloqueado


class ReporteIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=500)


class ReporteCreadoOut(BaseModel):
    id: int
    mensaje: str


# ---------- PUBLICACIONES ----------
class ReportePublicacionIn(BaseModel):
    motivo: Literal[tuple(MOTIVOS_PUBLICACION)]
    detalle: Optional[str] = Field(None, max_length=300)


class DecisionPublicacionIn(BaseModel):
    decision: Literal["descartar", "advertencia", "suspension", "baneo"]
    dias: Optional[int] = Field(None, ge=1, le=90)        # solo para "suspension"
    mensaje: Optional[str] = Field(None, max_length=300)  # lo verá el paciente
    nota: Optional[str] = Field(None, max_length=500)     # nota interna, solo la ven los admin
    retirar: bool = True                                  # con "advertencia": retirar además la publicación


class PublicacionAdminOut(BaseModel):
    """Algo publicado por una cuenta: solicitud de un paciente o requerimiento de un estudiante."""
    tipo: str                                   # 'paciente' | 'estudiante'
    id: int
    codigo: str
    usuario_id: int
    autor: str
    titulo: str
    texto: str
    area_nombre: str
    estado: str
    fecha: Optional[datetime] = None


class ReportePublicacionAdminOut(BaseModel):
    id: int
    estado: str
    decision: Optional[str] = None
    motivo: str
    detalle: Optional[str] = None
    fecha_creacion: datetime
    fecha_resolucion: Optional[datetime] = None
    codigo: Optional[str] = None                 # None si el paciente ya eliminó la publicación
    publicacion: str                             # el texto tal como se reportó
    publicacion_actual: Optional[str] = None     # solo si lo cambió después
    estado_publicacion: Optional[str] = None
    reportado: "PersonaAdminOut"
    reportante: Optional[str] = None
    reportes_de_esta_publicacion: int = 1
    dias: Optional[int] = None
    nota_admin: Optional[str] = None


# ---------- AVISOS ----------
class AvisoOut(BaseModel):
    id: int
    texto: str
    fecha: datetime


# ---------- ADMIN: MODERACIÓN ----------
DecisionReporte = Literal["baneo", "suspension", "descartar"]


class DecisionIn(BaseModel):
    decision: DecisionReporte
    dias: Optional[int] = Field(None, ge=1, le=90)        # solo para "suspension"
    mensaje: Optional[str] = Field(None, max_length=300)  # lo verá la persona sancionada
    nota: Optional[str] = Field(None, max_length=500)     # nota interna, solo la ven los admin


class PersonaAdminOut(BaseModel):
    id: int
    nombre: str
    rol: str
    estado_cuenta: str                       # activo | suspendido | baneado
    advertencias: int                        # advertencias vigentes (últimos 30 días)


class ReporteListaOut(BaseModel):
    id: int
    origen: str                              # usuario | automatico
    estado: str                              # Pendiente | Resuelto
    decision: Optional[str] = None
    motivo: str
    fecha_creacion: datetime
    reportado: PersonaAdminOut
    reportante: Optional[str] = None         # nombre de quien reportó (None si es automático)


class MensajeEvidenciaOut(BaseModel):
    de_reportado: bool
    autor: str
    contenido: str
    fecha: datetime


class BloqueadoEvidenciaOut(BaseModel):
    contenido: str
    categoria: str
    fuente: str                              # reglas | ia
    fecha: datetime


class ResolucionOut(BaseModel):
    decision: str
    nota: Optional[str] = None
    dias: Optional[int] = None
    resuelto_por: Optional[str] = None
    fecha: Optional[datetime] = None


class ReporteDetalleOut(ReporteListaOut):
    otra_persona: Optional[str] = None       # la contraparte en la conversación
    conversacion: Optional[str] = None       # título de la solicitud
    reportes_previos: int = 0                # otros reportes contra la misma persona
    mensajes: List[MensajeEvidenciaOut] = []
    bloqueados: List[BloqueadoEvidenciaOut] = []
    resolucion: Optional[ResolucionOut] = None


class CuentaAdminOut(BaseModel):
    id: int
    nombre_completo: str
    correo: str
    rol: str
    estado_cuenta: str
    suspendido_hasta: Optional[datetime] = None
    motivo: Optional[str] = None
    advertencias: int
    reportes_recibidos: int


DecisionInasistencia = Literal["strike", "descartar"]


class DecisionInasistenciaIn(BaseModel):
    decision: DecisionInasistencia
    nota: Optional[str] = Field(None, max_length=500)


class InasistenciaAdminOut(BaseModel):
    id: int
    tipo: str
    estado: str
    decision: Optional[str] = None
    nota_admin: Optional[str] = None
    fecha_creacion: datetime
    fecha_resolucion: Optional[datetime] = None
    cita_fecha_hora: datetime
    cita_lugar: Optional[str] = None
    solicitud_codigo: Optional[str] = None
    responsable_id: int
    responsable_rol: str                         # 'paciente' | 'estudiante': quien canceló tarde o no llegó
    responsable_nombre: str
    contraparte_nombre: str
    nota_estudiante: Optional[str] = None        # lo que dijo el estudiante
    explicacion_paciente: Optional[str] = None   # lo que dijo el paciente
    strikes_responsable: int                     # strikes ya aplicados a esta persona (esta incluida si ya se decidió)
    inasistencias_responsable: int               # inasistencias registradas de esta persona en total


class ResumenAdminOut(BaseModel):
    publicaciones_pendientes: int = 0
    inasistencias_pendientes: int = 0
    reportes_pendientes: int
    reportes_automaticos_pendientes: int
    reportes_resueltos_30d: int
    cuentas_baneadas: int
    cuentas_suspendidas: int
    verificaciones_pendientes: int


ReportePublicacionAdminOut.model_rebuild()
