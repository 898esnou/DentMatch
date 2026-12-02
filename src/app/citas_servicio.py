"""
Armado de la atención acordada para las respuestas de la API (lo usan el chat y el router de citas).
Reglas en app/citas_reglas.py.
"""
from datetime import datetime
from typing import Iterable, Optional

from app import models
from app.catalogos import ESTADOS_CITA
from app.citas_reglas import acciones_disponibles, en_margen_de_cancelacion, esta_activa
from app.schemas_dominio import CitaOut, InasistenciaOut


def cita_vigente(citas: Iterable[models.Cita]) -> Optional[models.Cita]:
    """La atención acordada más reciente (las filas de la versión antigua, 'Agendada', se ignoran)."""
    return next((c for c in citas if c.estado in ESTADOS_CITA), None)


def hay_cita_activa(citas: Iterable[models.Cita], ahora: datetime) -> bool:
    return any(esta_activa(c.estado, c.fecha_hora, ahora) for c in citas if c.estado in ESTADOS_CITA)


def cita_out(c: models.Cita, usuario: models.Usuario, ahora: datetime, en_curso: bool) -> CitaOut:
    rol = usuario.rol
    i = c.inasistencia
    inasistencia = None
    if i is not None:
        soy_responsable = i.responsable_id == usuario.id
        mi_texto = i.nota_estudiante if rol == "estudiante" else i.explicacion_paciente
        inasistencia = InasistenciaOut(
            id=i.id,
            tipo=i.tipo,
            estado=i.estado,
            responsable_rol="estudiante" if i.responsable_id == i.estudiante_id else "paciente",
            contra_mi=soy_responsable,
            puede_explicar=soy_responsable and mi_texto is None and i.estado == "Pendiente",
            # Cada parte solo ve lo suyo; el administrador lee las dos versiones.
            explicacion=mi_texto if soy_responsable else None,
        )
    return CitaOut(
        id=c.id,
        estado=c.estado,
        fecha_hora=c.fecha_hora,
        lugar=c.lugar,
        descripcion=c.notas,
        acciones=acciones_disponibles(c.estado, c.fecha_hora, rol, ahora, en_curso),
        # Cancelar ahora ya cuenta como inasistencia (vale para el paciente y para el estudiante).
        cancelacion_tardia=(
            c.estado == "Aceptada" and c.fecha_hora > ahora and en_margen_de_cancelacion(c.fecha_hora, ahora)
        ),
        inasistencia=inasistencia,
    )
