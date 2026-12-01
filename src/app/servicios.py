"""
Reglas de negocio compartidas entre routers (para que no se dupliquen).
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app import models


def recalcular_estado_solicitud(solicitud: models.Solicitud) -> None:
    """
    Deja el estado de la tabla del equipo coherente con las postulaciones:
    alguna Aceptada -> 'Asignado'; si no -> 'Buscando'.
    (Abierta / En Revisión se derivan solas: ver Solicitud.estado_api.)
    No toca las solicitudes Canceladas ni las ya Completadas.
    """
    if solicitud.estado == "Cancelado":
        return
    if solicitud.detalle is not None and solicitud.detalle.completada_en is not None:
        return
    hay_aceptada = any(p.estado == "Aceptada" for p in solicitud.postulaciones)
    solicitud.estado = "Asignado" if hay_aceptada else "Buscando"


def asegurar_detalle(solicitud: models.Solicitud) -> models.SolicitudDetalle:
    """Las solicitudes creadas por otra app no tienen fila de detalle: se crea al necesitarla."""
    if solicitud.detalle is None:
        solicitud.detalle = models.SolicitudDetalle(area="diagnostico", urgente=False)
    return solicitud.detalle


def contar_postulaciones(db: Session, solicitud_ids: Iterable[int]) -> Dict[int, Tuple[int, int]]:
    """{solicitud_id: (total, pendientes)} en una sola consulta."""
    ids = list(solicitud_ids)
    if not ids:
        return {}
    filas = (
        db.query(
            models.Postulacion.solicitud_id,
            func.count(models.Postulacion.id),
            func.sum(case((models.Postulacion.estado == "Pendiente", 1), else_=0)),
        )
        .filter(
            models.Postulacion.solicitud_id.in_(ids),
            models.Postulacion.estado != "Cancelada",
        )
        .group_by(models.Postulacion.solicitud_id)
        .all()
    )
    return {sid: (int(total), int(pend or 0)) for sid, total, pend in filas}


def ahora() -> datetime:
    """Hora actual sin zona horaria (así se guardan los TIMESTAMP)."""
    return datetime.now()


# Zona horaria de Chile. Si el sistema no tiene la base de zonas (en Windows hace falta el paquete tzdata,
# que está en requirements.txt) se usa UTC-3, el horario de verano, que es el más común.
try:
    ZONA_CHILE = ZoneInfo("America/Santiago")
except ZoneInfoNotFoundError:
    ZONA_CHILE = timezone(timedelta(hours=-3))


def ahora_chile() -> datetime:
    """
    Hora actual de Chile, sin zona horaria. Las atenciones acordadas en el chat se escriben con la hora
    de la pared de Chile, así que se comparan contra esta hora (el servidor de Vercel corre en UTC).
    """
    return datetime.now(ZONA_CHILE).replace(tzinfo=None)


def a_hora_chile(fecha: datetime) -> datetime:
    """Pasa una fecha con zona horaria a la hora de Chile; una fecha sin zona ya se considera hora de Chile."""
    if fecha.tzinfo is None:
        return fecha
    return fecha.astimezone(ZONA_CHILE).replace(tzinfo=None)
