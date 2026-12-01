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


def cita_out(c: models.Cita, rol: str, ahora: datetime, en_curso: bool) -> CitaOut:
    i = c.inasistencia
    inasistencia = None
    if i is not None:
        inasistencia = InasistenciaOut(
            id=i.id,
            tipo=i.tipo,
            estado=i.estado,
            puede_explicar=rol == "paciente" and i.explicacion_paciente is None and i.estado == "Pendiente",
            explicacion=i.explicacion_paciente if rol == "paciente" else None,   # el estudiante no la ve; la lee el administrador
        )
    return CitaOut(
        id=c.id,
        estado=c.estado,
        fecha_hora=c.fecha_hora,
        lugar=c.lugar,
        descripcion=c.notas,
        acciones=acciones_disponibles(c.estado, c.fecha_hora, rol, ahora, en_curso),
        cancelacion_tardia=(
            rol == "paciente" and c.estado == "Aceptada" and c.fecha_hora > ahora
            and en_margen_de_cancelacion(c.fecha_hora, ahora)
        ),
        inasistencia=inasistencia,
    )
