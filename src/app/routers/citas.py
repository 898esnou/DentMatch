"""
Atención acordada en el chat (reglas y textos en app/citas_reglas.py).

- POST /api/citas                       {postulacion_id, fecha_hora, lugar, descripcion?}   estudiante propone
- POST /api/citas/{id}/responder        {accion: aceptar|rechazar}                           paciente responde
- POST /api/citas/{id}/retirar                                                               estudiante retira su propuesta
- POST /api/citas/{id}/cancelar                                                              cualquiera de los dos
- POST /api/citas/{id}/realizada                                                             estudiante, pasada la hora
- POST /api/citas/{id}/no-asistio       {nota?}                                              cualquiera de los dos (informa que el otro no llegó), pasada la hora
- POST /api/citas/{id}/explicacion      {texto}                                              quien faltó, explicación opcional
- POST /api/citas/{id}/datos            {texto, consentimiento}                              paciente responde la nota
- DELETE /api/citas/{id}/datos                                                               paciente borra su respuesta
- POST /api/citas/{id}/reportar         {motivo}                                             mal uso de la atención o su nota

La nota de la atención es donde el estudiante pide lo que necesita (por ejemplo un RUT o teléfono) y el paciente
la responde. Nada de esto pasa por la IA: solo se revisa con las reglas locales de lenguaje (sin sanciones).

La regla es la misma para las dos partes: avisar con al menos 1 hora de anticipación. Cancelar con menos, o no
llegar, crea una inasistencia de quien faltó; un administrador decide si es un strike.

Todas devuelven la atención actualizada. La atención también viaja dentro de GET /api/chat/{id}/mensajes, así
que el portal no hace consultas extra para mostrarla.
No hay tareas programadas: lo que depende de la hora (margen de cancelación, inasistencia) se calcula al actuar.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import citas_reglas as reglas
from app import models, moderacion, sanciones
from app.auth import exigir_estudiante_verificado, require_estudiante_verificado, require_rol
from app.citas_servicio import cita_out, hay_cita_activa
from app.database import get_db
from app.privacidad import anonimizar, tiene_datos_bancarios
from app.routers.chat import _en_curso, _otra_parte, _puede_escribir, _visible
from app.schemas_dominio import (
    CitaIn, CitaOut, DatosNotaIn, ExplicacionIn, NoAsistioIn, ReporteAtencionIn, ReporteCreadoOut, RespuestaCitaIn,
)
from app.servicios import a_hora_chile, ahora, ahora_chile
from app.utils import nombre_corto

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/citas", tags=["citas"])

ambos_roles = require_rol("estudiante", "paciente")
solo_paciente = require_rol("paciente")


# ---------------------------------------------------------------- ayudas
def _guardar(db: Session) -> None:
    """Confirma los cambios. Si la base aún no tiene la migración 006, avisa con claridad en vez de caerse."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.exception("No se pudo guardar la atención acordada (¿falta la migración 006?)")
        raise HTTPException(
            status_code=503,
            detail="Acordar atenciones no está disponible por ahora. Inténtalo más tarde.",
        )


def _cargar(db: Session, cita_id: int, usuario: models.Usuario):
    """
    La atención y su conversación; 404 si no es de esta persona.
    La fila de la atención se bloquea hasta guardar (FOR UPDATE en PostgreSQL): si dos acciones llegan a la
    vez (doble clic, dos pestañas, aceptar mientras el estudiante retira), la segunda espera a la primera y
    ve el estado ya cambiado en vez de pisarlo.
    """
    c = db.query(models.Cita).filter(models.Cita.id == cita_id).with_for_update().first()
    if c is None:
        raise HTTPException(status_code=404, detail="Atención no encontrada")
    p = _visible(db, c.postulacion_id, usuario)   # comprueba que la persona participa de la conversación
    return c, p


def _salida(c: models.Cita, p: models.Postulacion, usuario: models.Usuario) -> CitaOut:
    return cita_out(c, p, usuario, ahora_chile(), _en_curso(p), _puede_escribir(p))


def _exigir_lenguaje_respetuoso(*textos: str) -> None:
    """Revisión local (sin IA y sin sanciones) de lo que se escribe en la atención."""
    if any(t and not moderacion.evaluar_con_reglas(t).permitido for t in textos):
        raise HTTPException(
            status_code=422,
            detail="Este es un espacio profesional: reescribe el texto con un lenguaje respetuoso.",
        )


def _borrar_respuesta_nota(c: models.Cita) -> None:
    """Una atención que ya no va a ocurrir no necesita los datos del paciente."""
    c.respuesta_nota = None


def _exigir_en_curso(p: models.Postulacion) -> None:
    if not _en_curso(p):
        raise HTTPException(status_code=409, detail="Esta conversación ya está cerrada")


def _registrar_inasistencia(
    db: Session, c: models.Cita, p: models.Postulacion, tipo: str, responsable_rol: str,
    nota: str = None, reporta: str = None,
) -> None:
    """
    Crea la inasistencia de quien faltó (`responsable_rol`: 'paciente' o 'estudiante') y avisa a las dos personas.
    `reporta` es el rol de quien informa un "no asistió" y `nota` su texto opcional; en una cancelación tardía
    nadie reporta. El administrador decide después si es un strike.
    """
    paciente, estudiante = p.solicitud.paciente, p.estudiante
    responsable, otra = (paciente, estudiante) if responsable_rol == "paciente" else (estudiante, paciente)
    nota = (nota or "").strip() or None
    db.add(models.Inasistencia(
        cita_id=c.id, postulacion_id=p.id, estudiante_id=estudiante.id, paciente_id=paciente.id,
        responsable_id=responsable.id, tipo=tipo,
        # Cada parte tiene su propio texto: el del estudiante y el del paciente.
        nota_estudiante=nota if reporta == "estudiante" else None,
        explicacion_paciente=nota if reporta == "paciente" else None,
        estado="Pendiente", fecha_creacion=ahora(),
    ))
    sanciones.avisar(db, responsable.id, reglas.aviso_inasistencia_para_el_responsable(c.fecha_hora, tipo, responsable_rol))
    sanciones.avisar(
        db, otra.id,
        reglas.aviso_inasistencia_para_la_otra_parte(nombre_corto(responsable.nombre_completo), c.fecha_hora, tipo, responsable_rol),
    )


# ---------------------------------------------------------------- endpoints
@router.post("", response_model=CitaOut, status_code=201)
def proponer(
    datos: CitaIn,
    usuario: models.Usuario = Depends(require_estudiante_verificado),
    db: Session = Depends(get_db),
):
    """El estudiante propone fecha, hora y lugar de la atención; el paciente debe aceptarla."""
    # Se bloquea la conversación mientras se decide: así dos propuestas simultáneas no pasan la revisión de
    # "ya hay una atención activa" al mismo tiempo.
    db.query(models.Postulacion.id).filter(models.Postulacion.id == datos.postulacion_id).with_for_update().first()
    p = _visible(db, datos.postulacion_id, usuario)
    if not _puede_escribir(p):
        raise HTTPException(status_code=409, detail="Esta conversación no admite acordar una atención")
    _exigir_lenguaje_respetuoso(datos.lugar, datos.descripcion)
    fecha = a_hora_chile(datos.fecha_hora)
    ahora_ = ahora_chile()
    error = reglas.validar_fecha_propuesta(fecha, ahora_)
    if error:
        raise HTTPException(status_code=422, detail=error)
    if hay_cita_activa(p.citas, ahora_):
        raise HTTPException(
            status_code=409,
            detail="Ya hay una atención propuesta o acordada. Retírala, cancélala o márcala como realizada antes de proponer otra.",
        )
    for anterior in p.citas:             # los datos respondidos a una atención anterior no se arrastran
        _borrar_respuesta_nota(anterior)
    c = models.Cita(
        postulacion_id=p.id, fecha_hora=fecha, lugar=datos.lugar.strip(),
        notas=(datos.descripcion or "").strip() or None, estado="Propuesta",
    )
    db.add(c)
    sanciones.avisar(db, p.solicitud.paciente_id, reglas.aviso_propuesta(nombre_corto(usuario.nombre_completo), fecha))
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/responder", response_model=CitaOut)
def responder(
    cita_id: int, datos: RespuestaCitaIn,
    usuario: models.Usuario = Depends(solo_paciente), db: Session = Depends(get_db),
):
    c, p = _cargar(db, cita_id, usuario)
    _exigir_en_curso(p)
    if c.estado != "Propuesta" or c.fecha_hora <= ahora_chile():
        raise HTTPException(status_code=409, detail="Esta propuesta ya no está vigente")
    aceptada = datos.accion == "aceptar"
    c.estado = "Aceptada" if aceptada else "Rechazada"
    if not aceptada:
        _borrar_respuesta_nota(c)
    sanciones.avisar(db, p.estudiante_id, reglas.aviso_respuesta(nombre_corto(usuario.nombre_completo), c.fecha_hora, aceptada))
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/retirar", response_model=CitaOut)
def retirar(
    cita_id: int, usuario: models.Usuario = Depends(require_estudiante_verificado), db: Session = Depends(get_db),
):
    c, p = _cargar(db, cita_id, usuario)
    if c.estado != "Propuesta":
        raise HTTPException(status_code=409, detail="Solo se puede retirar una propuesta que aún no fue respondida")
    c.estado = "Retirada"
    _borrar_respuesta_nota(c)
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/cancelar", response_model=CitaOut)
def cancelar(cita_id: int, usuario: models.Usuario = Depends(ambos_roles), db: Session = Depends(get_db)):
    """
    Las dos partes deben avisar con al menos 1 hora de anticipación: así la otra persona no gasta su tiempo en ir
    y puede buscar a alguien más. Cancelar con menos de 1 hora registra una inasistencia de quien canceló.
    """
    c, p = _cargar(db, cita_id, usuario)
    _exigir_en_curso(p)
    ahora_ = ahora_chile()
    if c.estado != "Aceptada" or c.fecha_hora <= ahora_:
        raise HTTPException(status_code=409, detail="Esta atención ya no se puede cancelar")
    paciente = p.solicitud.paciente
    tardia = reglas.en_margen_de_cancelacion(c.fecha_hora, ahora_)
    _borrar_respuesta_nota(c)

    if usuario.rol == "estudiante":
        c.estado = "Cancelada"
        if tardia:
            db.flush()
            _registrar_inasistencia(db, c, p, "cancelacion_tardia", "estudiante")
        else:
            sanciones.avisar(db, paciente.id, reglas.aviso_estudiante_cancela(nombre_corto(usuario.nombre_completo), c.fecha_hora))
            sanciones.avisar(db, usuario.id, reglas.aviso_estudiante_cancela_a_tiempo_para_estudiante(c.fecha_hora))
    else:
        c.estado = "Cancelada paciente"
        if tardia:
            db.flush()
            _registrar_inasistencia(db, c, p, "cancelacion_tardia", "paciente")
        else:
            sanciones.avisar(db, paciente.id, reglas.aviso_paciente_cancela_a_tiempo_para_paciente(c.fecha_hora))
            sanciones.avisar(
                db, p.estudiante_id,
                reglas.aviso_paciente_cancela_a_tiempo_para_estudiante(nombre_corto(paciente.nombre_completo), c.fecha_hora),
            )
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/realizada", response_model=CitaOut)
def marcar_realizada(
    cita_id: int, usuario: models.Usuario = Depends(require_estudiante_verificado), db: Session = Depends(get_db),
):
    c, p = _cargar(db, cita_id, usuario)
    if c.estado != "Aceptada" or c.fecha_hora > ahora_chile():
        raise HTTPException(status_code=409, detail="Solo puedes marcarla como realizada una vez pasada la hora acordada")
    c.estado = "Realizada"
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/no-asistio", response_model=CitaOut)
def marcar_no_asistio(
    cita_id: int, datos: NoAsistioIn,
    usuario: models.Usuario = Depends(ambos_roles), db: Session = Depends(get_db),
):
    """
    Quien esperaba informa que la otra persona no llegó (el estudiante informa al paciente y el paciente al
    estudiante): se registra la inasistencia de quien faltó y se avisa a ambos.
    """
    exigir_estudiante_verificado(usuario)   # un estudiante sin verificar no interactúa con pacientes
    c, p = _cargar(db, cita_id, usuario)
    if c.estado != "Aceptada" or c.fecha_hora > ahora_chile():
        raise HTTPException(status_code=409, detail="Solo puedes informarlo una vez pasada la hora acordada")
    c.estado = "No asistió"
    db.flush()
    responsable_rol = "paciente" if usuario.rol == "estudiante" else "estudiante"
    _registrar_inasistencia(db, c, p, "no_asistio", responsable_rol, datos.nota, reporta=usuario.rol)
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/explicacion", response_model=CitaOut)
def explicar(
    cita_id: int, datos: ExplicacionIn,
    usuario: models.Usuario = Depends(ambos_roles), db: Session = Depends(get_db),
):
    """Quien faltó (paciente o estudiante) cuenta qué pasó: opcional y una sola vez. El administrador la lee antes de decidir."""
    c, p = _cargar(db, cita_id, usuario)
    i = c.inasistencia
    if i is None or i.estado != "Pendiente":
        raise HTTPException(status_code=409, detail="Ya no se puede agregar una explicación")
    if i.responsable_id != usuario.id:
        raise HTTPException(status_code=403, detail="Solo quien faltó puede explicar la inasistencia")
    campo = "nota_estudiante" if usuario.rol == "estudiante" else "explicacion_paciente"
    if getattr(i, campo) is not None:
        raise HTTPException(status_code=409, detail="Ya enviaste tu explicación")
    setattr(i, campo, datos.texto.strip())
    i.explicada_en = ahora()
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/datos", response_model=CitaOut)
def responder_nota(
    cita_id: int, datos: DatosNotaIn,
    usuario: models.Usuario = Depends(solo_paciente), db: Session = Depends(get_db),
):
    """El paciente responde la nota de la atención (puede cambiar su respuesta las veces que quiera)."""
    c, p = _cargar(db, cita_id, usuario)
    if not reglas.admite_respuesta(c.estado, c.fecha_hora, c.notas, ahora_chile(), _puede_escribir(p)):
        raise HTTPException(status_code=409, detail="Esta nota ya no admite respuesta")
    texto = datos.texto.strip()
    if len(texto) < 3:
        raise HTTPException(status_code=422, detail="Escribe tu respuesta")
    _exigir_lenguaje_respetuoso(texto)
    if tiene_datos_bancarios(texto):
        raise HTTPException(
            status_code=422,
            detail="Por tu seguridad no envíes datos de tarjetas ni de cuentas bancarias: no se necesitan para tu atención.",
        )
    r = c.respuesta_nota
    if r is None:
        r = c.respuesta_nota = models.RespuestaNota()
    r.texto, r.enviada_en, r.vista_en, r.borrada_en = texto, ahora(), None, None
    sanciones.avisar(db, p.estudiante_id, reglas.aviso_respuesta_nota(nombre_corto(usuario.nombre_completo), c.fecha_hora))
    _guardar(db)
    return _salida(c, p, usuario)


@router.delete("/{cita_id}/datos", response_model=CitaOut)
def borrar_respuesta(cita_id: int, usuario: models.Usuario = Depends(solo_paciente), db: Session = Depends(get_db)):
    """El paciente borra lo que envió, en cualquier momento. Queda constancia de que lo borró, sin el contenido."""
    c, p = _cargar(db, cita_id, usuario)
    r = c.respuesta_nota
    if r is None or r.texto is None:
        raise HTTPException(status_code=409, detail="No hay datos que borrar")
    r.texto, r.vista_en, r.borrada_en = None, None, ahora()
    sanciones.avisar(db, p.estudiante_id, reglas.aviso_respuesta_borrada(nombre_corto(usuario.nombre_completo), c.fecha_hora))
    _guardar(db)
    return _salida(c, p, usuario)


@router.post("/{cita_id}/reportar", response_model=ReporteCreadoOut, status_code=201)
def reportar_atencion(
    cita_id: int, datos: ReporteAtencionIn,
    usuario: models.Usuario = Depends(ambos_roles), db: Session = Depends(get_db),
):
    """
    Reporta un mal uso de la atención o de su nota. No exige mensajes previos. El administrador recibe el motivo y
    una copia de lo que escribió la otra persona en la atención, con los datos personales reemplazados por marcas.
    """
    c, p = _cargar(db, cita_id, usuario)
    if sanciones.tiene_reporte_pendiente(db, p.id, usuario.id):
        raise HTTPException(status_code=409, detail="Ya reportaste esta conversación: un administrador la está revisando")
    if usuario.rol == "paciente":
        copiado = [("Lugar", c.lugar), ("Nota", c.notas)]
    else:
        copiado = [("Respuesta a la nota", c.respuesta_nota.texto if c.respuesta_nota else None)]
    detalle = "".join(f"\n{etiqueta}: {anonimizar(texto)[0]}" for etiqueta, texto in copiado if texto)
    reporte = sanciones.crear_reporte(
        db, postulacion=p, reportado=_otra_parte(p, usuario), reportante=usuario, origen="usuario",
        motivo=f"[Atención acordada] {datos.motivo.strip()}{detalle}",
    )
    db.commit()
    db.refresh(reporte)
    return ReporteCreadoOut(id=reporte.id, mensaje="Gracias. Un administrador revisará tu reporte.")
