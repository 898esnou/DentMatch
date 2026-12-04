"""
Armado de la atención acordada para las respuestas de la API (lo usan el chat y el router de citas).
Reglas en app/citas_reglas.py.
"""
from datetime import datetime
from typing import Iterable, List, Optional

from sqlalchemy.orm import Session

from app import models
from app.catalogos import ESTADOS_CITA
from app.citas_reglas import (
    ESTADOS_ACTIVOS, acciones_disponibles, admite_respuesta, en_margen_de_cancelacion, esta_activa,
)
from app.schemas_dominio import CitaOut, InasistenciaOut, RespuestaNotaOut


def borrar_respuestas_nota(db: Session, postulacion_ids: List[int]) -> None:
    """Elimina lo que los pacientes respondieron en las atenciones de esas conversaciones."""
    citas = db.query(models.Cita.id).filter(models.Cita.postulacion_id.in_(postulacion_ids))
    db.query(models.RespuestaNota).filter(
        models.RespuestaNota.cita_id.in_(citas.scalar_subquery())
    ).delete(synchronize_session=False)


def cancelar_citas(db: Session, postulacion_ids: List[int], rol_que_cancela: str) -> None:
    """
    Cierra las atenciones propuestas o aceptadas de conversaciones que dejaron de existir y elimina lo que el
    paciente respondió en ellas. `rol_que_cancela` ('paciente' o 'estudiante') es el lado que salió: define el
    estado que se muestra en el chat. No registra inasistencias.
    """
    db.query(models.Cita).filter(
        models.Cita.postulacion_id.in_(postulacion_ids), models.Cita.estado.in_(ESTADOS_ACTIVOS)
    ).update(
        {"estado": "Cancelada" if rol_que_cancela == "estudiante" else "Cancelada paciente"},
        synchronize_session=False,
    )
    borrar_respuestas_nota(db, postulacion_ids)


def cita_vigente(citas: Iterable[models.Cita]) -> Optional[models.Cita]:
    """La atención acordada más reciente (las filas de la versión antigua, 'Agendada', se ignoran)."""
    return next((c for c in citas if c.estado in ESTADOS_CITA), None)


def hay_cita_activa(citas: Iterable[models.Cita], ahora: datetime) -> bool:
    return any(esta_activa(c.estado, c.fecha_hora, ahora) for c in citas if c.estado in ESTADOS_CITA)


def estudiante_puede_ver_datos(p: models.Postulacion) -> bool:
    """Si el paciente bloqueó la conversación o la moderación la detuvo, el estudiante deja de ver sus datos."""
    return p.bloqueo_chat is None and p.cierre_moderacion is None


def cita_out(
    c: models.Cita, p: models.Postulacion, usuario: models.Usuario, ahora: datetime, en_curso: bool, puede_escribir: bool
) -> CitaOut:
    rol = usuario.rol
    r = c.respuesta_nota
    respuesta = None
    if r is not None:
        visible = rol == "paciente" or estudiante_puede_ver_datos(p)
        respuesta = RespuestaNotaOut(
            texto=r.texto if visible else None,
            enviada_en=r.enviada_en, vista_en=r.vista_en, borrada_en=r.borrada_en,
        )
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
        respuesta_nota=respuesta,
        puede_responder_nota=rol == "paciente" and admite_respuesta(c.estado, c.fecha_hora, c.notas, ahora, puede_escribir),
        # Borrar lo suyo se puede siempre, incluso con la conversación cerrada.
        puede_borrar_respuesta=rol == "paciente" and r is not None and r.texto is not None,
    )
