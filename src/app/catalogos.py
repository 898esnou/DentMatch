"""
Valores fijos que comparten backend y frontend (áreas clínicas, estados, días).
Si agregas un valor aquí, se acepta automáticamente en toda la API.
"""

# clave interna -> nombre para mostrar
AREAS = {
    "prevencion": "Limpieza y Prevención",
    "operatoria": "Operatoria Dental",
    "endodoncia": "Endodoncia",
    "periodoncia": "Periodoncia",
    "rehabilitacion": "Rehabilitación Oral",
    "cirugia": "Cirugía y Extracciones",
    "diagnostico": "Diagnóstico General",
    "otra": "Otra",
}

DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado")

ESTADOS_REQUERIMIENTO = ("Abierto", "Completado", "Cancelado")
ESTADOS_SOLICITUD = ("Abierta", "En Revisión", "Asignada", "Completada", "Cancelada")
ESTADOS_POSTULACION = ("Pendiente", "Aceptada", "Rechazada", "Cancelada")
# 'No verificado': aún no subió su certificado. 'En Verificación': lo subió y se está revisando.
ESTADOS_VERIFICACION = ("No verificado", "En Verificación", "Activo", "Rechazado")
ESTADOS_CERTIFICADO = ("Pendiente", "Aprobada", "Rechazada")
# Moderación del chat (Épica 5)
ESTADOS_CUENTA = ("activo", "suspendido", "baneado")
CATEGORIAS_MODERACION = ("insulto", "acoso", "fuera_de_tema")
ESTADOS_REPORTE = ("Pendiente", "Resuelto")
# Atención acordada en el chat (tabla `citas`). 'Agendada' es de la versión antigua: solo se tolera, ya no se crea.
ESTADOS_CITA = (
    "Propuesta", "Aceptada", "Rechazada", "Retirada", "Cancelada", "Cancelada paciente", "Realizada", "No asistió",
)
ESTADOS_CITA_EN_BASE = ESTADOS_CITA + ("Agendada",)
# Inasistencias: la cita se canceló con menos de 1 hora de aviso, o el paciente no llegó.
TIPOS_INASISTENCIA = ("cancelacion_tardia", "no_asistio")
DECISIONES_INASISTENCIA = ("strike", "descartar")
ORIGENES_REPORTE = ("usuario", "automatico")
DECISIONES_REPORTE = ("baneo", "suspension", "descartar")
# Reportes de publicaciones de pacientes (los envían estudiantes). 'agrupado': se cerró junto a otro de la misma publicación.
MOTIVOS_PUBLICACION = {
    "ofensivo": "Contenido ofensivo",
    "broma": "Broma o información falsa",
    "no_dental": "No es una necesidad dental",
    "datos_personales": "Expone datos personales",
    "publicidad": "Publicidad o spam",
    "otro": "Otro motivo",
}
DECISIONES_PUBLICACION = ("descartar", "advertencia", "suspension", "baneo", "agrupado")


def sql_in(valores) -> str:
    """('a','b') -> "'a', 'b'" para usar dentro de un CheckConstraint."""
    return ", ".join(f"'{v}'" for v in valores)
