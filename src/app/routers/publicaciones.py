"""
Publicaciones: reportes de estudiantes sobre lo que publican los pacientes, y su revisión por un administrador.

Publicar no tiene filtros de contenido: se media con reportes.
- POST /api/casos/{id}/reportar                       {motivo, detalle?}          estudiante verificado
- GET  /api/admin/publicaciones?tipo=&q=&usuario_id=  todo lo publicado (solicitudes y requerimientos)
- GET  /api/admin/publicaciones/reportes?estado=      bandeja de publicaciones reportadas
- POST /api/admin/publicaciones/reportes/{id}/resolver
       {decision: descartar|advertencia|suspension|baneo, dias?, mensaje?, nota?, retirar?}

Una advertencia cuenta igual que las del chat y los strikes: dura 30 días y a la tercera la cuenta se banea.
Si hay varios reportes pendientes de la misma publicación, una sola decisión los cierra todos (y sanciona una vez).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app import models, sanciones
from app.auth import require_estudiante_verificado, require_rol
from app.catalogos import AREAS, ESTADOS_REPORTE, MOTIVOS_PUBLICACION
from app.database import get_db
from app.routers.admin_moderacion import _personas
from app.citas_servicio import borrar_respuestas_nota
from app.schemas_dominio import (
    DecisionPublicacionIn, PublicacionAdminOut, ReportePublicacionAdminOut, ReportePublicacionIn, ReporteCreadoOut,
)
from app.servicios import ahora
from app.utils import ESCAPE_LIKE, patron_contiene

router = APIRouter(tags=["publicaciones"])

solo_admin = require_rol("admin")
MAX_FILAS = 100   # tope de cada lista: evita traer listas enormes con el plan gratuito de Supabase


def reportadas_por(db: Session, usuario_id: int, solicitud_ids) -> set:
    """Publicaciones que este estudiante reportó y aún esperan revisión."""
    ids = list(solicitud_ids)
    if not ids:
        return set()
    R = models.ReportePublicacion
    filas = db.query(R.solicitud_id).filter(
        R.reportante_id == usuario_id, R.estado == "Pendiente", R.solicitud_id.in_(ids)
    )
    return {fila[0] for fila in filas}


def _texto(s: models.Solicitud) -> str:
    return s.descripcion if s.descripcion.startswith(s.titulo.rstrip("….").strip()) else f"{s.titulo}\n{s.descripcion}"


# ---------------------------------------------------------------- estudiante
@router.post("/api/casos/{solicitud_id}/reportar", response_model=ReporteCreadoOut, status_code=201)
def reportar_publicacion(
    solicitud_id: int, datos: ReportePublicacionIn,
    usuario: models.Usuario = Depends(require_estudiante_verificado), db: Session = Depends(get_db),
):
    s = db.get(models.Solicitud, solicitud_id)
    # Solo se reporta lo que el estudiante puede ver: una publicación abierta o una con la que ya tiene vínculo.
    if s is None or not (s.abierta or any(p.estudiante_id == usuario.id for p in s.postulaciones)):
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    if reportadas_por(db, usuario.id, [s.id]):
        raise HTTPException(status_code=409, detail="Ya reportaste esta publicación: un administrador la está revisando")
    reporte = models.ReportePublicacion(
        solicitud_id=s.id, reportante_id=usuario.id, reportado_id=s.paciente_id,
        motivo=datos.motivo, detalle=(datos.detalle or "").strip() or None,
        copia=_texto(s), estado="Pendiente", fecha_creacion=ahora(),
    )
    db.add(reporte)
    db.commit()
    db.refresh(reporte)
    return ReporteCreadoOut(id=reporte.id, mensaje="Gracias. Un administrador revisará la publicación.")


# ---------------------------------------------------------------- admin: todo lo publicado
@router.get("/api/admin/publicaciones", response_model=List[PublicacionAdminOut])
def listar_publicaciones(
    tipo: Optional[str] = Query(None, description="paciente | estudiante"),
    q: Optional[str] = Query(None, description="Nombre, correo o texto publicado"),
    usuario_id: Optional[int] = Query(None),
    _: models.Usuario = Depends(solo_admin),
    db: Session = Depends(get_db),
):
    """Solicitudes de pacientes y requerimientos de estudiantes, lo más nuevo primero."""
    if tipo not in (None, "", "paciente", "estudiante"):
        raise HTTPException(status_code=422, detail="Tipo inválido")
    U = models.Usuario
    patron = patron_contiene(q) if q and q.strip() else None
    salida: List[PublicacionAdminOut] = []

    if tipo != "estudiante":
        S, D = models.Solicitud, models.SolicitudDetalle
        consulta = (
            db.query(S).join(U, S.paciente_id == U.id).outerjoin(D, D.solicitud_id == S.id)
            .options(joinedload(S.paciente))
        )
        if usuario_id:
            consulta = consulta.filter(S.paciente_id == usuario_id)
        if patron:
            consulta = consulta.filter(or_(*(
                c.ilike(patron, escape=ESCAPE_LIKE) for c in (U.nombre_completo, U.correo, S.descripcion, D.titulo)
            )))
        salida += [
            PublicacionAdminOut(
                tipo="paciente", id=s.id, codigo=s.codigo, usuario_id=s.paciente_id, autor=s.paciente.nombre_completo,
                titulo=s.titulo, texto=s.descripcion, area_nombre=AREAS.get(s.area, s.area),
                estado=s.estado_api, fecha=s.fecha_creacion,
            )
            for s in consulta.order_by(S.id.desc()).limit(MAX_FILAS)
        ]

    if tipo != "paciente":
        R = models.Requerimiento
        consulta = db.query(R).join(U, R.estudiante_id == U.id).options(joinedload(R.estudiante))
        if usuario_id:
            consulta = consulta.filter(R.estudiante_id == usuario_id)
        if patron:
            consulta = consulta.filter(or_(*(
                c.ilike(patron, escape=ESCAPE_LIKE)
                for c in (U.nombre_completo, U.correo, R.tratamiento, R.detalle, R.tutor, R.catedra)
            )))
        for r in consulta.order_by(R.id.desc()).limit(MAX_FILAS):
            extras = [f"Tutor: {r.tutor}"] + ([f"Cátedra: {r.catedra}"] if r.catedra else []) + ([r.detalle] if r.detalle else [])
            salida.append(PublicacionAdminOut(
                tipo="estudiante", id=r.id, codigo=f"REQ-{r.id:04d}", usuario_id=r.estudiante_id,
                autor=r.estudiante.nombre_completo, titulo=r.tratamiento, texto=" · ".join(extras),
                area_nombre=AREAS.get(r.area, r.area), estado=r.estado, fecha=r.fecha_creacion,
            ))

    salida.sort(key=lambda p: p.fecha.timestamp() if p.fecha else 0, reverse=True)
    return salida[:MAX_FILAS]


# ---------------------------------------------------------------- admin: publicaciones reportadas
def _salida(db: Session, reportes: List[models.ReportePublicacion]) -> List[ReportePublicacionAdminOut]:
    if not reportes:
        return []
    personas = _personas(db, [r.reportado for r in reportes])
    ids = [r.solicitud_id for r in reportes if r.solicitud_id]
    S, R = models.Solicitud, models.ReportePublicacion
    solicitudes = {s.id: s for s in db.query(S).filter(S.id.in_(ids))} if ids else {}
    pendientes = {}
    if ids:
        for (sid,) in db.query(R.solicitud_id).filter(R.estado == "Pendiente", R.solicitud_id.in_(ids)):
            pendientes[sid] = pendientes.get(sid, 0) + 1
    salida = []
    for r in reportes:
        s = solicitudes.get(r.solicitud_id)
        if s is not None and s.paciente_id != r.reportado_id:
            s = None
        actual = _texto(s) if s is not None else None
        salida.append(ReportePublicacionAdminOut(
            id=r.id, estado=r.estado, decision=r.decision, motivo=MOTIVOS_PUBLICACION.get(r.motivo, r.motivo),
            detalle=r.detalle, fecha_creacion=r.fecha_creacion, fecha_resolucion=r.fecha_resolucion,
            codigo=s.codigo if s is not None else None, publicacion=r.copia,
            publicacion_actual=actual if actual is not None and actual != r.copia else None,
            estado_publicacion=s.estado_api if s is not None else None,
            reportado=personas[r.reportado_id],
            reportante=r.reportante.nombre_completo if r.reportante else None,
            reportes_de_esta_publicacion=max(pendientes.get(r.solicitud_id, 0), 1),
            dias=r.suspension_dias, nota_admin=r.nota_admin,
        ))
    return salida


def _consulta(db: Session):
    R = models.ReportePublicacion
    return db.query(R).options(joinedload(R.reportado), joinedload(R.reportante))


@router.get("/api/admin/publicaciones/reportes", response_model=List[ReportePublicacionAdminOut])
def listar_reportadas(
    estado: str = Query("Pendiente"),
    _: models.Usuario = Depends(solo_admin),
    db: Session = Depends(get_db),
):
    if estado not in ESTADOS_REPORTE:
        raise HTTPException(status_code=422, detail="Estado inválido")
    R = models.ReportePublicacion
    orden = R.id.asc() if estado == "Pendiente" else R.fecha_resolucion.desc()
    return _salida(db, _consulta(db).filter(R.estado == estado).order_by(orden).limit(MAX_FILAS).all())


def _retirar(db: Session, s: models.Solicitud) -> None:
    """Saca la publicación de circulación: deja de verse y se cancelan las postulaciones en curso."""
    if s.estado_api in ("Completada", "Cancelada"):
        return
    s.estado = "Cancelado"
    canceladas = []
    for p in s.postulaciones:
        if p.estado in ("Pendiente", "Aceptada"):
            p.estado, p.fecha_respuesta = "Cancelada", ahora()
            canceladas.append(p.id)
            sanciones.avisar(db, p.estudiante_id, f"El caso «{s.titulo}» ya no está disponible: tu postulación fue cancelada.")
    if canceladas:
        borrar_respuestas_nota(db, canceladas)


@router.post("/api/admin/publicaciones/reportes/{reporte_id}/resolver", response_model=ReportePublicacionAdminOut)
def resolver(
    reporte_id: int, datos: DecisionPublicacionIn,
    admin: models.Usuario = Depends(solo_admin), db: Session = Depends(get_db),
):
    R = models.ReportePublicacion
    r = db.query(R).filter(R.id == reporte_id).with_for_update().first()
    if r is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    if r.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="Este reporte ya fue resuelto")
    if datos.decision == "suspension" and datos.dias is None:
        raise HTTPException(status_code=422, detail=f"Indica cuántos días dura el time-out (de 1 a {sanciones.DIAS_MAX_SUSPENSION})")
    paciente = r.reportado
    s = db.get(models.Solicitud, r.solicitud_id) if r.solicitud_id else None
    if s is not None and s.paciente_id != paciente.id:
        s = None
    titulo = s.titulo if s is not None else r.copia.split("\n")[0][:60]
    mensaje = (datos.mensaje or "").strip()

    hermanos = []
    if r.solicitud_id:
        hermanos = db.query(R).filter(R.solicitud_id == r.solicitud_id, R.estado == "Pendiente", R.id != r.id).all()
    for x, decision in [(r, datos.decision)] + [(h, "agrupado") for h in hermanos]:
        x.estado, x.decision = "Resuelto", decision
        x.resuelto_por, x.fecha_resolucion = admin.id, ahora()
    r.suspension_dias = datos.dias if datos.decision == "suspension" else None
    r.nota_admin = (datos.nota or "").strip() or None

    retirada = datos.decision == "advertencia" and datos.retirar and s is not None
    if retirada:
        _retirar(db, s)
    if datos.decision == "advertencia":
        db.flush()   # para que esta advertencia ya cuente en el total
        total = sanciones.contar_advertencias(db, paciente.id)
        if total >= sanciones.MAX_ADVERTENCIAS and sanciones.cuenta_activa(db, paciente.id):
            sanciones.aplicar_baneo(db, paciente)
        else:
            texto = (
                f"Un administrador revisó tu publicación «{titulo}» y registró una advertencia: llevas {total} de "
                f"{sanciones.MAX_ADVERTENCIAS}. Con {sanciones.MAX_ADVERTENCIAS} en {sanciones.DIAS_ADVERTENCIAS} días la cuenta se bloquea."
            )
            if retirada:
                texto += " La publicación fue retirada."
            if mensaje:
                texto += f" Mensaje del equipo: {mensaje}"
            sanciones.avisar(db, paciente.id, texto)
    elif datos.decision == "suspension":
        sanciones.aplicar_suspension(db, paciente, datos.dias, mensaje)
        sanciones.reiniciar_advertencias(db, paciente.id)
    elif datos.decision == "baneo":
        sanciones.aplicar_baneo(db, paciente)

    for reportante_id in {x.reportante_id for x in [r] + hermanos if x.reportante_id}:
        sanciones.avisar(db, reportante_id, (
            "Revisamos la publicación que reportaste y tomamos las medidas necesarias. Gracias por ayudarnos a cuidar la comunidad."
            if datos.decision != "descartar" else
            "Revisamos la publicación que reportaste y, por ahora, no encontramos un incumplimiento. Gracias por avisarnos."
        ))
    db.commit()
    return _salida(db, [_consulta(db).filter(R.id == reporte_id).one()])[0]
