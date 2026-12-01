"""
Avisos para el usuario (ej. "tu postulación fue cancelada").
- GET    /api/avisos        devuelve los que aún no vio y los marca como vistos (salen como aviso flotante)
- GET    /api/avisos/todos  todos los que tiene la persona (el panel de la campanita)
- DELETE /api/avisos/{id}   borra uno
- DELETE /api/avisos        borra todos
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models
from app.auth import require_rol
from app.database import get_db
from app.schemas_dominio import AvisoOut
from app.servicios import ahora

router = APIRouter(prefix="/api/avisos", tags=["avisos"])

MAX_AVISOS = 50   # cuántos se muestran en el panel de la campanita


@router.get("", response_model=List[AvisoOut])
def avisos_nuevos(
    usuario: models.Usuario = Depends(require_rol("estudiante", "paciente")),
    db: Session = Depends(get_db),
):
    A = models.AvisoUsuario
    nuevos = db.query(A).filter(A.usuario_id == usuario.id, A.leido_en.is_(None)).order_by(A.id).all()
    salida = [AvisoOut(id=a.id, texto=a.texto, fecha=a.fecha) for a in nuevos]
    for a in nuevos:
        a.leido_en = ahora()
    db.commit()
    return salida


@router.get("/todos", response_model=List[AvisoOut])
def todos_los_avisos(
    usuario: models.Usuario = Depends(require_rol("estudiante", "paciente")),
    db: Session = Depends(get_db),
):
    """Los avisos más recientes primero. Quedan hasta que la persona los borra."""
    A = models.AvisoUsuario
    filas = db.query(A).filter(A.usuario_id == usuario.id).order_by(A.id.desc()).limit(MAX_AVISOS).all()
    return [AvisoOut(id=a.id, texto=a.texto, fecha=a.fecha) for a in filas]


@router.delete("/{aviso_id}", status_code=204)
def borrar_aviso(
    aviso_id: int,
    usuario: models.Usuario = Depends(require_rol("estudiante", "paciente")),
    db: Session = Depends(get_db),
):
    A = models.AvisoUsuario
    aviso = db.query(A).filter(A.id == aviso_id, A.usuario_id == usuario.id).first()
    if aviso is None:
        raise HTTPException(status_code=404, detail="Ese aviso ya no existe.")
    db.delete(aviso)
    db.commit()


@router.delete("", status_code=204)
def borrar_todos(
    usuario: models.Usuario = Depends(require_rol("estudiante", "paciente")),
    db: Session = Depends(get_db),
):
    A = models.AvisoUsuario
    db.query(A).filter(A.usuario_id == usuario.id).delete(synchronize_session=False)
    db.commit()
