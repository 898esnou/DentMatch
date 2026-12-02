"""
Panel de administración: inasistencias de pacientes a atenciones acordadas (solo rol admin).

- GET  /api/admin/inasistencias?estado=Pendiente|Resuelto   bandeja (las más antiguas primero)
- POST /api/admin/inasistencias/{id}/resolver               {decision: strike|descartar, nota?}

El administrador ve lo que dijo el estudiante y la explicación del paciente (si la escribió) y decide si cuenta
como strike. Un strike suma una advertencia a la cuenta del paciente (se ve en Cuentas, junto a las del chat):
al llegar a 3 en 30 días la cuenta se banea y se crea un reporte automático. El paciente recibe un aviso con
la decisión.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import models, sanciones
from app.auth import require_rol
from app.catalogos import ESTADOS_REPORTE
from app.citas_reglas import texto_fecha
from app.database import get_db
from app.schemas_dominio import DecisionInasistenciaIn, InasistenciaAdminOut
from app.servicios import ahora

router = APIRouter(prefix="/api/admin/inasistencias", tags=["admin: inasistencias"])

solo_admin = require_rol("admin")
MAX_FILAS = 100   # tope de la bandeja: evita traer listas enormes con el plan gratuito de Supabase


def _responsable(i: models.Inasistencia) -> models.Usuario:
    """La persona que canceló tarde o no llegó (el paciente o el estudiante)."""
    return i.estudiante if i.responsable_id == i.estudiante_id else i.paciente


def _contadores(db: Session, responsable_ids) -> dict:
    """{usuario_id: (inasistencias, strikes)} de quienes faltaron, en una sola consulta."""
    ids = list(set(responsable_ids))
    if not ids:
        return {}
    I = models.Inasistencia
    filas = (
        db.query(I.responsable_id, func.count(I.id), func.sum(case((I.decision == "strike", 1), else_=0)))
        .filter(I.responsable_id.in_(ids))
        .group_by(I.responsable_id)
        .all()
    )
    return {uid: (int(total), int(strikes or 0)) for uid, total, strikes in filas}


def _salida(i: models.Inasistencia, contadores: dict) -> InasistenciaAdminOut:
    c = i.cita
    responsable = _responsable(i)
    contraparte = i.paciente if responsable is i.estudiante else i.estudiante
    total, strikes = contadores.get(i.responsable_id, (0, 0))
    solicitud = c.postulacion.solicitud if c.postulacion is not None else None
    return InasistenciaAdminOut(
        id=i.id, tipo=i.tipo, estado=i.estado, decision=i.decision, nota_admin=i.nota_admin,
        fecha_creacion=i.fecha_creacion, fecha_resolucion=i.fecha_resolucion,
        cita_fecha_hora=c.fecha_hora, cita_lugar=c.lugar,
        solicitud_codigo=solicitud.codigo if solicitud is not None else None,
        responsable_id=i.responsable_id, responsable_rol=responsable.rol,
        responsable_nombre=responsable.nombre_completo, contraparte_nombre=contraparte.nombre_completo,
        nota_estudiante=i.nota_estudiante, explicacion_paciente=i.explicacion_paciente,
        strikes_responsable=strikes, inasistencias_responsable=total,
    )


def _consulta(db: Session):
    return db.query(models.Inasistencia).options(
        joinedload(models.Inasistencia.cita).joinedload(models.Cita.postulacion).joinedload(models.Postulacion.solicitud),
        joinedload(models.Inasistencia.paciente),
        joinedload(models.Inasistencia.estudiante),
    )


@router.get("", response_model=List[InasistenciaAdminOut])
def listar(
    estado: str = Query("Pendiente"),
    _: models.Usuario = Depends(solo_admin),
    db: Session = Depends(get_db),
):
    if estado not in ESTADOS_REPORTE:
        raise HTTPException(status_code=422, detail="Estado inválido")
    orden = (
        models.Inasistencia.fecha_creacion.asc() if estado == "Pendiente" else models.Inasistencia.fecha_resolucion.desc()
    )
    filas = _consulta(db).filter(models.Inasistencia.estado == estado).order_by(orden).limit(MAX_FILAS).all()
    contadores = _contadores(db, [i.responsable_id for i in filas])
    return [_salida(i, contadores) for i in filas]


@router.post("/{inasistencia_id}/resolver", response_model=InasistenciaAdminOut)
def resolver(
    inasistencia_id: int,
    datos: DecisionInasistenciaIn,
    admin: models.Usuario = Depends(solo_admin),
    db: Session = Depends(get_db),
):
    i = _consulta(db).filter(models.Inasistencia.id == inasistencia_id).first()
    if i is None:
        raise HTTPException(status_code=404, detail="Inasistencia no encontrada")
    if i.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="Esta inasistencia ya fue resuelta")
    i.estado, i.decision = "Resuelto", datos.decision
    i.nota_admin = (datos.nota or "").strip() or None
    i.resuelto_por, i.fecha_resolucion = admin.id, ahora()

    fecha = texto_fecha(i.cita.fecha_hora)
    responsable = _responsable(i)
    if datos.decision == "strike":
        db.flush()   # para que este strike ya cuente en el total
        total = sanciones.contar_advertencias(db, responsable.id)
        if total >= sanciones.MAX_ADVERTENCIAS and sanciones.cuenta_activa(db, responsable.id):
            sanciones.aplicar_baneo(db, responsable)
            sanciones.crear_reporte(
                db, postulacion=i.cita.postulacion, reportado=responsable, reportante=None, origen="automatico",
                motivo=f"Llegó a {sanciones.MAX_ADVERTENCIAS} advertencias en {sanciones.DIAS_ADVERTENCIAS} días "
                       "(incluye strikes por inasistencia a atenciones acordadas).",
            )
        else:
            sanciones.avisar(db, responsable.id, (
                f"Un administrador revisó tu inasistencia del {fecha} y registró un strike: ahora llevas {total} de "
                f"{sanciones.MAX_ADVERTENCIAS} advertencias. Con {sanciones.MAX_ADVERTENCIAS} la cuenta se bloquea. "
                "Presentarte a lo acordado, o cancelar con al menos 1 hora de anticipación, evita nuevas sanciones."
            ))
    else:
        sanciones.avisar(
            db, responsable.id,
            f"Un administrador revisó tu inasistencia del {fecha} y la descartó. No se registró ningún strike.",
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo guardar la decisión")
    return _salida(i, _contadores(db, [i.responsable_id]))
