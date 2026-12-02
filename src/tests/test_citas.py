"""Atención acordada en el chat (propuesta y aceptación), cancelaciones, inasistencias y decisión del administrador."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event

from app import citas_reglas as reglas
from app import models
from app.database import SessionLocal, engine
from app.servicios import ahora_chile
from tests.test_busqueda import crear_admin
from tests.test_chat import _vinculo


# ---------------------------------------------------------------- ayudas
def _en(horas):
    return (ahora_chile() + timedelta(hours=horas)).replace(microsecond=0)


def _proponer(estudiante, pid, cuando=None, lugar="Clínica Duoc UC, box 3"):
    cuando = cuando or _en(48)
    return estudiante.post("/api/citas", json={
        "postulacion_id": pid, "fecha_hora": cuando.isoformat(), "lugar": lugar, "descripcion": "Primera sesión",
    })


def _acordada(paciente, estudiante, cuando=None):
    """Vínculo aceptado con una atención ya aceptada. Devuelve (postulacion_id, cita_id)."""
    pid = _vinculo(paciente, estudiante)
    cita = _proponer(estudiante, pid, cuando).json()
    assert paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"}).status_code == 200
    return pid, cita["id"]


def _mover(cita_id, nueva):
    """Cambia la hora de una atención en la base (atajo para probar lo que depende del paso del tiempo)."""
    db = SessionLocal()
    try:
        db.get(models.Cita, cita_id).fecha_hora = nueva
        db.commit()
    finally:
        db.close()


def _avisos(sesion):
    return [a["texto"] for a in sesion.get("/api/avisos").json()]


def _inasistencias():
    db = SessionLocal()
    try:
        return db.query(models.Inasistencia).all()
    finally:
        db.close()


def _hilo(sesion, pid):
    return sesion.get(f"/api/chat/{pid}/mensajes").json()


# ---------------------------------------------------------------- reglas (funciones puras)
def test_margen_de_cancelacion_es_de_una_hora():
    base = datetime(2026, 12, 3, 15, 0)
    assert not reglas.en_margen_de_cancelacion(base, base - timedelta(hours=1, minutes=1))
    assert reglas.en_margen_de_cancelacion(base, base - timedelta(minutes=59))
    assert reglas.en_margen_de_cancelacion(base, base + timedelta(minutes=5))


def test_fechas_propuestas_validas():
    ahora = datetime(2026, 12, 1, 10, 0)
    assert reglas.validar_fecha_propuesta(ahora + timedelta(days=2), ahora) is None
    assert reglas.validar_fecha_propuesta(ahora + timedelta(minutes=30), ahora)
    assert reglas.validar_fecha_propuesta(ahora - timedelta(days=1), ahora)
    assert reglas.validar_fecha_propuesta(ahora + timedelta(days=400), ahora)


@pytest.mark.parametrize("estado, rol, futura, esperado", [
    ("Propuesta", "paciente", True, ["responder"]),
    ("Propuesta", "estudiante", True, ["retirar"]),
    ("Propuesta", "paciente", False, []),
    ("Aceptada", "paciente", True, ["cancelar"]),
    ("Aceptada", "estudiante", True, ["cancelar"]),
    ("Aceptada", "estudiante", False, ["realizada", "no_asistio"]),
    ("Aceptada", "paciente", False, ["no_asistio"]),   # el paciente solo puede informar que el estudiante no llegó
    ("Cancelada", "estudiante", True, []),
    ("No asistió", "estudiante", False, []),
])
def test_acciones_disponibles(estado, rol, futura, esperado):
    ahora = datetime(2026, 12, 1, 10, 0)
    cuando = ahora + timedelta(days=1) if futura else ahora - timedelta(hours=2)
    assert reglas.acciones_disponibles(estado, cuando, rol, ahora, True) == esperado
    assert reglas.acciones_disponibles(estado, cuando, rol, ahora, False) == []


# ---------------------------------------------------------------- proponer
def test_el_estudiante_propone_y_el_paciente_lo_ve_en_el_chat(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    r = _proponer(estudiante, pid)
    assert r.status_code == 201, r.text
    cita = r.json()
    assert cita["estado"] == "Propuesta" and cita["acciones"] == ["retirar"] and cita["lugar"] == "Clínica Duoc UC, box 3"

    vista = _hilo(paciente, pid)["cita"]
    assert vista["id"] == cita["id"] and vista["acciones"] == ["responder"] and vista["descripcion"] == "Primera sesión"
    assert any("te propuso una atención" in a for a in _avisos(paciente))


def test_el_paciente_no_puede_proponer(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    assert _proponer(paciente, pid).status_code == 403


def test_no_se_propone_sin_vinculo_aceptado(paciente, estudiante):
    pid = _vinculo(paciente, estudiante, aceptar=False)
    assert _proponer(estudiante, pid).status_code == 409


@pytest.mark.parametrize("horas", [-5, 0.5, 24 * 130])
def test_fechas_no_validas_se_rechazan(paciente, estudiante, horas):
    pid = _vinculo(paciente, estudiante)
    assert _proponer(estudiante, pid, _en(horas)).status_code == 422


def test_el_lugar_es_obligatorio(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    r = estudiante.post("/api/citas", json={"postulacion_id": pid, "fecha_hora": _en(48).isoformat(), "lugar": ""})
    assert r.status_code == 422


def test_solo_una_atencion_activa_a_la_vez(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    primera = _proponer(estudiante, pid).json()
    assert _proponer(estudiante, pid).status_code == 409
    assert _hilo(estudiante, pid)["puede_proponer"] is False

    assert estudiante.post(f"/api/citas/{primera['id']}/retirar").json()["estado"] == "Retirada"
    assert _hilo(estudiante, pid)["puede_proponer"] is True
    assert _proponer(estudiante, pid).status_code == 201


def test_un_tercero_no_ve_la_atencion(paciente, paciente2, estudiante):
    pid = _vinculo(paciente, estudiante)
    cita = _proponer(estudiante, pid).json()
    assert paciente2.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"}).status_code == 404
    assert paciente2.post(f"/api/citas/{cita['id']}/cancelar").status_code == 404


# ---------------------------------------------------------------- responder
def test_el_paciente_acepta_y_queda_por_escrito(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    cita = _proponer(estudiante, pid).json()
    r = paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"})
    assert r.status_code == 200 and r.json()["estado"] == "Aceptada" and r.json()["acciones"] == ["cancelar"]
    assert any("aceptó" in a for a in _avisos(estudiante))
    assert _hilo(estudiante, pid)["cita"]["estado"] == "Aceptada"


def test_el_paciente_rechaza_y_el_estudiante_puede_proponer_otra(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    cita = _proponer(estudiante, pid).json()
    assert paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "rechazar"}).json()["estado"] == "Rechazada"
    assert any("rechazó" in a for a in _avisos(estudiante))
    assert _proponer(estudiante, pid, _en(72)).status_code == 201


def test_solo_el_paciente_responde(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    cita = _proponer(estudiante, pid).json()
    assert estudiante.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"}).status_code == 403


def test_una_propuesta_vencida_ya_no_se_acepta(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    cita = _proponer(estudiante, pid).json()
    _mover(cita["id"], _en(-3))
    assert paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"}).status_code == 409


# ---------------------------------------------------------------- cancelar
def test_el_estudiante_cancela_y_el_paciente_recibe_disculpas_y_una_sugerencia(paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    r = estudiante.post(f"/api/citas/{cita_id}/cancelar")
    assert r.status_code == 200 and r.json()["estado"] == "Cancelada"
    avisos = " ".join(_avisos(paciente))
    assert "canceló la atención" in avisos and "Lamentamos el inconveniente" in avisos and "otro estudiante" in avisos
    assert _inasistencias() == []


def test_el_paciente_cancela_con_anticipacion_sin_consecuencias(paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante, _en(48))
    r = paciente.post(f"/api/citas/{cita_id}/cancelar")
    assert r.status_code == 200 and r.json()["estado"] == "Cancelada paciente" and r.json()["inasistencia"] is None
    assert _inasistencias() == []
    avisos_paciente = " ".join(_avisos(paciente))
    assert "Gracias por avisar con tiempo" in avisos_paciente and "otro día" in avisos_paciente
    assert any("canceló con anticipación" in a for a in _avisos(estudiante))


def test_el_paciente_ve_la_advertencia_cuando_cancelar_ya_es_tardio(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante, _en(48))
    assert _hilo(paciente, pid)["cita"]["cancelacion_tardia"] is False
    _mover(cita_id, _en(0.5))
    assert _hilo(paciente, pid)["cita"]["cancelacion_tardia"] is True
    assert _hilo(estudiante, pid)["cita"]["cancelacion_tardia"] is True    # la regla es la misma para las dos partes


def test_cancelar_con_menos_de_una_hora_registra_una_inasistencia(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante, _en(48))
    _mover(cita_id, _en(0.5))
    r = paciente.post(f"/api/citas/{cita_id}/cancelar")
    assert r.status_code == 200 and r.json()["estado"] == "Cancelada paciente"
    assert r.json()["inasistencia"]["tipo"] == "cancelacion_tardia" and r.json()["inasistencia"]["puede_explicar"] is True

    [i] = _inasistencias()
    assert i.tipo == "cancelacion_tardia" and i.estado == "Pendiente" and i.paciente_id == paciente.id
    texto = " ".join(_avisos(paciente))
    assert "mala práctica" in texto and "sancionarte" in texto and "es opcional" in texto
    assert any("menos de 1 hora" in a for a in _avisos(estudiante))


def test_no_se_cancela_despues_de_la_hora(paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-1))
    assert paciente.post(f"/api/citas/{cita_id}/cancelar").status_code == 409
    assert estudiante.post(f"/api/citas/{cita_id}/cancelar").status_code == 409


# ---------------------------------------------------------------- no asistió y realizada
def test_el_estudiante_informa_que_el_paciente_no_asistio(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    assert estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={}).status_code == 409   # aún no es la hora
    _mover(cita_id, _en(-2))

    r = estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={"nota": "Esperé 30 minutos"})
    assert r.status_code == 200 and r.json()["estado"] == "No asistió" and r.json()["acciones"] == []
    [i] = _inasistencias()
    assert i.tipo == "no_asistio" and i.nota_estudiante == "Esperé 30 minutos" and i.paciente_id == paciente.id
    assert "No asististe a la atención" in " ".join(_avisos(paciente))
    assert estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={}).status_code == 409   # una sola vez
    assert _hilo(estudiante, pid)["puede_proponer"] is True


def test_el_paciente_no_puede_marcar_la_atencion_como_realizada(paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    assert paciente.post(f"/api/citas/{cita_id}/realizada").status_code == 403


def test_marcar_realizada_solo_despues_de_la_hora(paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    assert estudiante.post(f"/api/citas/{cita_id}/realizada").status_code == 409
    _mover(cita_id, _en(-2))
    assert estudiante.post(f"/api/citas/{cita_id}/realizada").json()["estado"] == "Realizada"
    assert _inasistencias() == []


def test_completar_el_tratamiento_deja_la_atencion_como_realizada(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))                      # la hora acordada ya pasó
    assert estudiante.post(f"/api/postulaciones/{pid}/completar").status_code == 200
    assert _hilo(paciente, pid)["cita"]["estado"] == "Realizada"


def test_cancelar_la_postulacion_cierra_la_atencion(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    assert paciente.post(f"/api/postulaciones/{pid}/cancelar").status_code == 200
    db = SessionLocal()
    try:
        estado = db.get(models.Cita, cita_id).estado
    finally:
        db.close()
    assert estado == "Cancelada paciente"     # la canceló el paciente: el chat no debe decir "por el estudiante"


def _estado_cita(cita_id):
    db = SessionLocal()
    try:
        return db.get(models.Cita, cita_id).estado
    finally:
        db.close()


def test_si_el_estudiante_cancela_la_postulacion_la_atencion_queda_cancelada_por_el_estudiante(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    assert estudiante.post(f"/api/postulaciones/{pid}/cancelar").status_code == 200
    assert _estado_cita(cita_id) == "Cancelada"


def test_completar_con_una_atencion_futura_la_cancela_y_no_la_da_por_realizada(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)          # dentro de 48 horas
    assert estudiante.post(f"/api/postulaciones/{pid}/completar").status_code == 200
    assert _estado_cita(cita_id) == "Cancelada"


# ---------------------------------------------------------------- explicación del paciente
def _con_inasistencia(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={})
    return pid, cita_id


def test_el_paciente_puede_explicar_una_sola_vez_y_es_opcional(paciente, estudiante):
    pid, cita_id = _con_inasistencia(paciente, estudiante)
    assert _hilo(paciente, pid)["cita"]["inasistencia"]["puede_explicar"] is True   # no es obligatorio: solo se habilita

    r = paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Tuve una urgencia familiar"})
    assert r.status_code == 200
    assert r.json()["inasistencia"]["puede_explicar"] is False
    assert r.json()["inasistencia"]["explicacion"] == "Tuve una urgencia familiar"
    assert paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Otra explicación"}).status_code == 409
    # El estudiante sabe que hay una inasistencia, pero no lee la explicación (la lee el administrador).
    vista_estudiante = _hilo(estudiante, pid)["cita"]["inasistencia"]
    assert vista_estudiante["explicacion"] is None and vista_estudiante["puede_explicar"] is False


def test_solo_el_paciente_afectado_explica(paciente, paciente2, estudiante):
    _, cita_id = _con_inasistencia(paciente, estudiante)
    assert estudiante.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Yo explico esto"}).status_code == 403
    assert paciente2.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Yo explico esto"}).status_code == 404


def test_la_explicacion_exige_un_texto_razonable(paciente, estudiante):
    _, cita_id = _con_inasistencia(paciente, estudiante)
    assert paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "x"}).status_code == 422
    assert paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "x" * 501}).status_code == 422


# ---------------------------------------------------------------- administrador
def test_el_admin_ve_ambas_versiones_y_decide_el_strike(client, paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={"nota": "No llegó"})
    paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Me enfermé"})
    admin = crear_admin(client)

    assert admin.get("/api/admin/resumen").json()["inasistencias_pendientes"] == 1
    [item] = admin.get("/api/admin/inasistencias").json()
    assert item["nota_estudiante"] == "No llegó" and item["explicacion_paciente"] == "Me enfermé"
    assert item["tipo"] == "no_asistio" and item["strikes_responsable"] == 0 and item["inasistencias_responsable"] == 1

    r = admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "strike", "nota": "Sin aviso previo"})
    assert r.status_code == 200 and r.json()["estado"] == "Resuelto" and r.json()["strikes_responsable"] == 1
    assert "registró un strike" in " ".join(_avisos(paciente))
    assert admin.get("/api/admin/resumen").json()["inasistencias_pendientes"] == 0
    assert admin.get("/api/admin/inasistencias").json() == []
    assert len(admin.get("/api/admin/inasistencias?estado=Resuelto").json()) == 1
    assert admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "descartar"}).status_code == 409
    # El paciente ya no puede agregar explicaciones a un caso resuelto.
    assert paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Una explicación tardía"}).status_code == 409


def test_descartar_no_cuenta_como_strike(client, paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={})
    admin = crear_admin(client)
    [item] = admin.get("/api/admin/inasistencias").json()
    r = admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "descartar"})
    assert r.json()["strikes_responsable"] == 0 and r.json()["decision"] == "descartar"
    assert "descartó" in " ".join(_avisos(paciente))


def _dar_strike(admin, paciente, estudiante, pid, primera_cita=None):
    """Una inasistencia más del paciente en la misma conversación y el strike del administrador."""
    if primera_cita is None:
        cita = _proponer(estudiante, pid).json()
        paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"})
        primera_cita = cita["id"]
    _mover(primera_cita, _en(-2))
    assert estudiante.post(f"/api/citas/{primera_cita}/no-asistio", json={}).status_code == 200
    item = [i for i in admin.get("/api/admin/inasistencias").json()][0]
    return admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "strike"})


def test_cada_strike_suma_una_advertencia_en_cuentas_y_el_tercero_banea(client, paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    admin = crear_admin(client)

    assert _dar_strike(admin, paciente, estudiante, pid, cita_id).status_code == 200
    cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["rol"] == "paciente"][0]
    assert cuenta["advertencias"] == 1 and cuenta["estado_cuenta"] == "activo"
    assert "llevas 1 de 3" in " ".join(_avisos(paciente))

    assert _dar_strike(admin, paciente, estudiante, pid).status_code == 200
    cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["id"] == cuenta["id"]][0]
    assert cuenta["advertencias"] == 2 and cuenta["estado_cuenta"] == "activo"

    assert _dar_strike(admin, paciente, estudiante, pid).status_code == 200
    cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["id"] == cuenta["id"]][0]
    assert cuenta["advertencias"] == 3 and cuenta["estado_cuenta"] == "baneado"
    assert paciente.get("/api/me").status_code == 403                      # la cuenta quedó bloqueada
    reportes = admin.get("/api/admin/reportes").json()
    assert any("strikes por inasistencia" in (r.get("motivo") or "") for r in reportes)


def test_al_reactivar_la_cuenta_los_strikes_anteriores_dejan_de_contar(client, paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    admin = crear_admin(client)
    _dar_strike(admin, paciente, estudiante, pid, cita_id)
    _dar_strike(admin, paciente, estudiante, pid)
    _dar_strike(admin, paciente, estudiante, pid)
    cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["rol"] == "paciente"][0]
    assert admin.post(f"/api/admin/cuentas/{cuenta['id']}/levantar-sancion").status_code == 200
    cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["id"] == cuenta["id"]][0]
    assert cuenta["estado_cuenta"] == "activo" and cuenta["advertencias"] == 0


def test_solo_el_admin_gestiona_inasistencias(paciente, estudiante):
    assert paciente.get("/api/admin/inasistencias").status_code == 403
    assert estudiante.post("/api/admin/inasistencias/1/resolver", json={"decision": "strike"}).status_code == 403


# ---------------------------------------------------------------- rendimiento
def test_la_atencion_no_agrega_consultas_al_hilo(paciente, estudiante):
    """El hilo se consulta cada pocos segundos: traer la atención acordada no debe sumar consultas a la base."""
    pid = _vinculo(paciente, estudiante)
    contador = {"n": 0}

    def contar(*_):
        contador["n"] += 1

    def consultas_del_hilo():
        contador["n"] = 0
        event.listen(engine, "before_cursor_execute", contar)
        try:
            assert estudiante.get(f"/api/chat/{pid}/mensajes").status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", contar)
        return contador["n"]

    sin_cita = consultas_del_hilo()
    cita = _proponer(estudiante, pid).json()
    paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"})
    con_cita = consultas_del_hilo()
    assert con_cita <= sin_cita   # la atención viaja en la misma consulta de la conversación


# ---------------------------------------------------------------- panel de la campanita (avisos)

def test_los_avisos_quedan_en_el_panel_hasta_que_la_persona_los_borra(paciente, estudiante):
    pid, _ = _acordada(paciente, estudiante)
    estudiante.post(f"/api/postulaciones/{pid}/cancelar")
    assert _avisos(paciente)                                      # el aviso flotante se entrega una sola vez
    assert _avisos(paciente) == []
    todos = paciente.get("/api/avisos/todos").json()               # pero el panel los sigue mostrando
    assert todos and paciente.get("/api/avisos/todos").json() == todos

    assert paciente.delete(f"/api/avisos/{todos[0]['id']}").status_code == 204
    assert all(a["id"] != todos[0]["id"] for a in paciente.get("/api/avisos/todos").json())
    assert paciente.delete(f"/api/avisos/{todos[0]['id']}").status_code == 404


def test_nadie_puede_borrar_los_avisos_de_otra_persona(paciente, estudiante):
    pid, _ = _acordada(paciente, estudiante)
    estudiante.post(f"/api/postulaciones/{pid}/cancelar")
    ajeno = paciente.get("/api/avisos/todos").json()[0]
    assert estudiante.delete(f"/api/avisos/{ajeno['id']}").status_code == 404
    assert paciente.get("/api/avisos/todos").json()


def test_borrar_todos_los_avisos_vacia_el_panel(paciente, estudiante):
    pid, _ = _acordada(paciente, estudiante)
    estudiante.post(f"/api/postulaciones/{pid}/cancelar")
    assert paciente.get("/api/avisos/todos").json()
    assert paciente.delete("/api/avisos").status_code == 204
    assert paciente.get("/api/avisos/todos").json() == []



# ================================================================ la misma regla para el estudiante
def _estudiante_en_la_base(estudiante):
    db = SessionLocal()
    try:
        return db.get(models.Usuario, estudiante.id)
    finally:
        db.close()


def test_el_estudiante_que_cancela_con_anticipacion_no_tiene_inasistencia(paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante, _en(48))
    r = estudiante.post(f"/api/citas/{cita_id}/cancelar")
    assert r.status_code == 200 and r.json()["estado"] == "Cancelada" and r.json()["inasistencia"] is None
    assert _inasistencias() == []
    assert "Gracias por avisar con tiempo" in " ".join(_avisos(estudiante))
    assert "Lamentamos el inconveniente" in " ".join(_avisos(paciente))


def test_el_estudiante_que_cancela_con_menos_de_una_hora_tiene_una_inasistencia(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante, _en(48))
    _mover(cita_id, _en(0.5))
    r = estudiante.post(f"/api/citas/{cita_id}/cancelar")
    assert r.status_code == 200 and r.json()["estado"] == "Cancelada"
    inas = r.json()["inasistencia"]
    assert inas["tipo"] == "cancelacion_tardia" and inas["responsable_rol"] == "estudiante"
    assert inas["contra_mi"] is True and inas["puede_explicar"] is True

    [i] = _inasistencias()
    assert i.responsable_id == estudiante.id and i.paciente_id == paciente.id and i.estado == "Pendiente"

    avisos_estudiante = " ".join(_avisos(estudiante))
    assert "mala práctica" in avisos_estudiante and "sancionarte" in avisos_estudiante and "es opcional" in avisos_estudiante
    assert "el paciente pierde su tiempo" in avisos_estudiante
    avisos_paciente = " ".join(_avisos(paciente))
    assert "menos de 1 hora" in avisos_paciente and "Lamentamos el inconveniente" in avisos_paciente
    assert "otro estudiante" in avisos_paciente

    vista_paciente = _hilo(paciente, pid)["cita"]["inasistencia"]
    assert vista_paciente["contra_mi"] is False and vista_paciente["puede_explicar"] is False
    assert vista_paciente["responsable_rol"] == "estudiante"


def test_el_paciente_informa_que_el_estudiante_no_asistio(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    assert paciente.post(f"/api/citas/{cita_id}/no-asistio", json={}).status_code == 409   # aún no es la hora
    _mover(cita_id, _en(-2))

    r = paciente.post(f"/api/citas/{cita_id}/no-asistio", json={"nota": "Esperé 40 minutos en la clínica"})
    assert r.status_code == 200 and r.json()["estado"] == "No asistió" and r.json()["acciones"] == []
    [i] = _inasistencias()
    assert i.tipo == "no_asistio" and i.responsable_id == estudiante.id
    assert i.explicacion_paciente == "Esperé 40 minutos en la clínica" and i.nota_estudiante is None
    assert "No asististe a la atención" in " ".join(_avisos(estudiante))
    avisos_paciente = " ".join(_avisos(paciente))
    assert "no asistió a la atención" in avisos_paciente and "otro estudiante" in avisos_paciente
    assert paciente.post(f"/api/citas/{cita_id}/no-asistio", json={}).status_code == 409   # una sola vez
    assert _hilo(estudiante, pid)["puede_proponer"] is True


def test_el_paciente_ve_el_boton_de_no_asistio_solo_pasada_la_hora(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    assert _hilo(paciente, pid)["cita"]["acciones"] == ["cancelar"]
    _mover(cita_id, _en(-2))
    assert _hilo(paciente, pid)["cita"]["acciones"] == ["no_asistio"]
    assert _hilo(estudiante, pid)["cita"]["acciones"] == ["realizada", "no_asistio"]


def test_un_estudiante_sin_verificar_no_informa_inasistencias(client, paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    from tests.conftest import marcar_estado_verificacion
    marcar_estado_verificacion(estudiante.id, "Rechazado")
    assert estudiante.post(f"/api/citas/{cita_id}/no-asistio", json={}).status_code == 403


def test_el_estudiante_que_falto_puede_explicar_una_sola_vez_y_el_paciente_no_lo_lee(paciente, estudiante):
    pid, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    paciente.post(f"/api/citas/{cita_id}/no-asistio", json={"nota": "No llegó"})

    assert paciente.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Yo no falté"}).status_code == 403
    r = estudiante.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Tuve un problema en la facultad"})
    assert r.status_code == 200 and r.json()["inasistencia"]["explicacion"] == "Tuve un problema en la facultad"
    assert r.json()["inasistencia"]["puede_explicar"] is False
    assert estudiante.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Otra explicación"}).status_code == 409
    assert _hilo(paciente, pid)["cita"]["inasistencia"]["explicacion"] is None     # cada parte solo ve lo suyo


def test_el_admin_ve_la_inasistencia_de_un_estudiante_con_las_dos_versiones(client, paciente, estudiante):
    _, cita_id = _acordada(paciente, estudiante)
    _mover(cita_id, _en(-2))
    paciente.post(f"/api/citas/{cita_id}/no-asistio", json={"nota": "Esperé y no llegó"})
    estudiante.post(f"/api/citas/{cita_id}/explicacion", json={"texto": "Me enfermé"})
    admin = crear_admin(client)

    [item] = admin.get("/api/admin/inasistencias").json()
    assert item["responsable_rol"] == "estudiante" and item["responsable_nombre"] == estudiante.nombre
    assert item["contraparte_nombre"] == paciente.nombre
    assert item["nota_estudiante"] == "Me enfermé" and item["explicacion_paciente"] == "Esperé y no llegó"
    assert item["strikes_responsable"] == 0 and item["inasistencias_responsable"] == 1

    r = admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "strike"})
    assert r.status_code == 200 and r.json()["strikes_responsable"] == 1
    assert "llevas 1 de 3" in " ".join(_avisos(estudiante))
    assert not any("strike" in aviso for aviso in _avisos(paciente))   # el paciente no recibe el aviso del strike


def _strike_al_estudiante(admin, paciente, estudiante, pid):
    """Una inasistencia más del estudiante (el paciente la informa) y el strike del administrador."""
    cita = _proponer(estudiante, pid).json()
    paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"})
    _mover(cita["id"], _en(-2))
    assert paciente.post(f"/api/citas/{cita['id']}/no-asistio", json={}).status_code == 200
    item = [i for i in admin.get("/api/admin/inasistencias").json()][0]
    return admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "strike"})


def test_tres_strikes_al_estudiante_en_30_dias_banean_su_cuenta(client, paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    admin = crear_admin(client)
    for esperado in (1, 2):
        assert _strike_al_estudiante(admin, paciente, estudiante, pid).status_code == 200
        cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["rol"] == "estudiante"][0]
        assert cuenta["advertencias"] == esperado and cuenta["estado_cuenta"] == "activo"
    assert _strike_al_estudiante(admin, paciente, estudiante, pid).status_code == 200
    cuenta = [c for c in admin.get("/api/admin/cuentas").json() if c["rol"] == "estudiante"][0]
    assert cuenta["advertencias"] == 3 and cuenta["estado_cuenta"] == "baneado"
    assert estudiante.get("/api/me").status_code == 403
    reportes = admin.get("/api/admin/reportes").json()
    assert any("strikes por inasistencia" in (r.get("motivo") or "") for r in reportes)


def test_los_strikes_de_cada_persona_se_cuentan_por_separado(client, paciente, estudiante):
    """Un strike al paciente y uno al estudiante no se suman entre sí."""
    pid = _vinculo(paciente, estudiante)
    admin = crear_admin(client)
    assert _strike_al_estudiante(admin, paciente, estudiante, pid).status_code == 200

    cita = _proponer(estudiante, pid).json()
    paciente.post(f"/api/citas/{cita['id']}/responder", json={"accion": "aceptar"})
    _mover(cita["id"], _en(-2))
    estudiante.post(f"/api/citas/{cita['id']}/no-asistio", json={})
    item = [i for i in admin.get("/api/admin/inasistencias").json()][0]
    assert item["responsable_rol"] == "paciente" and item["strikes_responsable"] == 0
    assert admin.post(f"/api/admin/inasistencias/{item['id']}/resolver", json={"decision": "strike"}).status_code == 200

    cuentas = {c["rol"]: c for c in admin.get("/api/admin/cuentas").json() if c["rol"] in ("paciente", "estudiante")}
    assert cuentas["estudiante"]["advertencias"] == 1 and cuentas["paciente"]["advertencias"] == 1
    assert cuentas["estudiante"]["estado_cuenta"] == "activo" and cuentas["paciente"]["estado_cuenta"] == "activo"
