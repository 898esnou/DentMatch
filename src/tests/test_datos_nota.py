"""Respuesta del paciente a la nota de la atención (datos que la IA no lee), reporte de mal uso y borrado."""
from datetime import timedelta

import pytest

from app import models
from app.database import SessionLocal
from app.privacidad import anonimizar
from app.servicios import ahora
from tests.test_busqueda import crear_admin
from tests.test_chat import _vinculo
from tests.test_citas import _en, _hilo
from tests.test_privacidad import _activar_ia_falsa

NOTA = "Favor responde esta nota con tu RUT y un teléfono"
RESPUESTA = "Mi RUT es 12.345.678-5 y mi teléfono 9 8765 4321"


def _con_nota(paciente, estudiante, nota=NOTA, aceptar=True):
    pid = _vinculo(paciente, estudiante)
    r = estudiante.post("/api/citas", json={
        "postulacion_id": pid, "fecha_hora": _en(48).isoformat(), "lugar": "Clínica Duoc UC", "descripcion": nota,
    })
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    if aceptar:
        assert paciente.post(f"/api/citas/{cid}/responder", json={"accion": "aceptar"}).status_code == 200
    return pid, cid


def _responder(sesion, cid, texto=RESPUESTA, consentimiento=True):
    return sesion.post(f"/api/citas/{cid}/datos", json={"texto": texto, "consentimiento": consentimiento})


def _guardadas():
    db = SessionLocal()
    try:
        return [r.texto for r in db.query(models.RespuestaNota).all()]
    finally:
        db.close()


def test_el_paciente_responde_y_el_estudiante_lo_ve_tal_cual(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    assert _hilo(paciente, pid)["cita"]["puede_responder_nota"] is True
    assert _responder(paciente, cid).status_code == 200

    antes = _hilo(paciente, pid)["cita"]["respuesta_nota"]
    assert antes["texto"] == RESPUESTA and antes["vista_en"] is None

    vista = _hilo(estudiante, pid)["cita"]
    assert vista["respuesta_nota"]["texto"] == RESPUESTA and vista["puede_responder_nota"] is False
    assert _hilo(paciente, pid)["cita"]["respuesta_nota"]["vista_en"] is not None   # el paciente sabe que la vio
    assert any("respondió la nota" in a["texto"] for a in estudiante.get("/api/avisos").json())
    assert all("12.345" not in a["texto"] for a in estudiante.get("/api/avisos").json())


def test_exige_la_autorizacion_y_que_exista_una_nota(paciente, estudiante):
    _, cid = _con_nota(paciente, estudiante)
    assert _responder(paciente, cid, consentimiento=False).status_code == 422
    assert paciente.post(f"/api/citas/{cid}/datos", json={"texto": RESPUESTA}).status_code == 422
    assert _guardadas() == []


def test_sin_nota_no_hay_nada_que_responder(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante, nota=None)
    assert _hilo(paciente, pid)["cita"]["puede_responder_nota"] is False
    assert _responder(paciente, cid).status_code == 409


def test_solo_el_paciente_de_la_conversacion_responde(paciente, paciente2, estudiante):
    _, cid = _con_nota(paciente, estudiante)
    assert _responder(estudiante, cid).status_code == 403
    assert _responder(paciente2, cid).status_code == 404


@pytest.mark.parametrize("texto", ["mi tarjeta es 4111 1111 1111 1111", "mi cuenta rut 12345678 es para ti", "eres un imbecil"])
def test_se_rechazan_datos_bancarios_e_insultos(paciente, estudiante, texto):
    _, cid = _con_nota(paciente, estudiante)
    assert _responder(paciente, cid, texto).status_code == 422
    assert _guardadas() == []


def test_la_nota_con_insultos_no_se_acepta(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    r = estudiante.post("/api/citas", json={
        "postulacion_id": pid, "fecha_hora": _en(48).isoformat(), "lugar": "Clínica", "descripcion": "no seas imbecil",
    })
    assert r.status_code == 422


def test_la_ia_nunca_recibe_la_nota_ni_la_respuesta(paciente, estudiante, monkeypatch):
    cliente = _activar_ia_falsa(monkeypatch)
    pid, cid = _con_nota(paciente, estudiante, nota="Respondeme con tu direccion exacta zafiro")
    assert _responder(paciente, cid, "Vivo en un lugar llamado esmeralda 12.345.678-5").status_code == 200
    r = estudiante.post(f"/api/chat/{pid}/mensajes", json={"contenido": "me quedo claro, muchas gracias por todo lo conversado"})
    assert r.status_code == 201, r.text
    enviado = " ".join(str(c) for c in cliente.recibido)
    assert enviado, "la prueba necesita que el mensaje haya pasado por la IA"
    assert "zafiro" not in enviado and "esmeralda" not in enviado and "12.345" not in enviado


def test_el_paciente_borra_su_respuesta_y_queda_constancia(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    assert estudiante.delete(f"/api/citas/{cid}/datos").status_code == 403
    assert paciente.delete(f"/api/citas/{cid}/datos").status_code == 200
    r = _hilo(estudiante, pid)["cita"]["respuesta_nota"]
    assert r["texto"] is None and r["borrada_en"] is not None
    assert _guardadas() == [None]
    assert paciente.delete(f"/api/citas/{cid}/datos").status_code == 409


@pytest.mark.parametrize("quien", ["paciente", "estudiante"])
def test_cancelar_la_atencion_elimina_la_respuesta(paciente, estudiante, quien):
    _, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    sesion = paciente if quien == "paciente" else estudiante
    assert sesion.post(f"/api/citas/{cid}/cancelar").status_code == 200
    assert _guardadas() == []


@pytest.mark.parametrize("accion", ["rechazar", "retirar"])
def test_una_propuesta_que_no_prospera_elimina_la_respuesta(paciente, estudiante, accion):
    _, cid = _con_nota(paciente, estudiante, aceptar=False)
    _responder(paciente, cid)
    if accion == "rechazar":
        assert paciente.post(f"/api/citas/{cid}/responder", json={"accion": "rechazar"}).status_code == 200
    else:
        assert estudiante.post(f"/api/citas/{cid}/retirar").status_code == 200
    assert _guardadas() == []


def test_cancelar_la_postulacion_elimina_la_respuesta(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    assert paciente.post(f"/api/postulaciones/{pid}/cancelar").status_code == 200
    assert _guardadas() == []


def test_se_borra_con_el_historial_a_los_30_dias(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    assert estudiante.post(f"/api/citas/{cid}/realizada").status_code == 409   # aún no pasa la hora
    paciente.post(f"/api/chat/{pid}/archivar")
    db = SessionLocal()
    try:
        db.query(models.ConversacionArchivada).update({"fecha": ahora() - timedelta(days=31)})
        db.commit()
    finally:
        db.close()
    paciente.get("/api/chat/conversaciones")
    assert _guardadas() == []


def test_si_el_paciente_bloquea_el_estudiante_deja_de_ver_los_datos(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    assert paciente.post(f"/api/chat/{pid}/bloquear").status_code == 200
    assert _hilo(estudiante, pid)["cita"]["respuesta_nota"]["texto"] is None
    propio = _hilo(paciente, pid)["cita"]
    assert propio["respuesta_nota"]["texto"] == RESPUESTA and propio["puede_borrar_respuesta"] is True
    assert paciente.delete(f"/api/citas/{cid}/datos").status_code == 200   # borrar se puede aunque esté cerrada


@pytest.mark.parametrize("quien", ["paciente", "estudiante"])
def test_cualquiera_reporta_el_mal_uso_sin_necesitar_mensajes(client, paciente, estudiante, quien):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    sesion = paciente if quien == "paciente" else estudiante
    assert _hilo(sesion, pid)["puede_reportar_atencion"] is True
    r = sesion.post(f"/api/citas/{cid}/reportar", json={"motivo": "Uso indebido de este canal"})
    assert r.status_code == 201, r.text
    assert _hilo(sesion, pid)["puede_reportar_atencion"] is False
    assert sesion.post(f"/api/citas/{cid}/reportar", json={"motivo": "Otra vez lo mismo"}).status_code == 409

    admin = crear_admin(client)
    detalle = admin.get(f"/api/admin/reportes/{r.json()['id']}").json()
    texto = str(detalle)
    assert "[Atención acordada] Uso indebido de este canal" in texto
    # el administrador ve lo que escribió la otra parte, pero sin los datos personales
    assert "12.345.678-5" not in texto and "8765 4321" not in texto
    esperado = NOTA if quien == "paciente" else RESPUESTA
    assert anonimizar(esperado)[0] in detalle["motivo"]


def test_un_tercero_no_puede_reportar_la_atencion(paciente, paciente2, estudiante):
    _, cid = _con_nota(paciente, estudiante)
    assert paciente2.post(f"/api/citas/{cid}/reportar", json={"motivo": "no es mi atención"}).status_code == 404


@pytest.mark.parametrize("texto, dato", [
    ("me atiende perez en la clinica", "perez"),
    ("mañana me atendio curiqueo", "curiqueo"),
    ("hable con el dr rohland", "rohland"),
    ("su apellido: krauss", "krauss"),
])
def test_los_apellidos_en_minuscula_tras_una_pista_se_ocultan(texto, dato):
    assert dato not in anonimizar(texto)[0]


def test_cancelar_la_solicitud_elimina_la_respuesta(paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    sid = paciente.get(f"/api/postulaciones/{pid}").json()["solicitud"]["id"]
    assert paciente.post(f"/api/solicitudes/{sid}/cancelar").status_code == 200
    assert _guardadas() == []


@pytest.mark.parametrize("sancionado", ["paciente", "estudiante"])
@pytest.mark.parametrize("decision, extra", [("baneo", {}), ("suspension", {"dias": 2})])
def test_sancionar_una_cuenta_elimina_la_respuesta(client, paciente, estudiante, sancionado, decision, extra):
    _, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    quien_reporta = estudiante if sancionado == "paciente" else paciente
    rid = quien_reporta.post(f"/api/citas/{cid}/reportar", json={"motivo": "Uso indebido de este canal"}).json()["id"]
    r = crear_admin(client).post(f"/api/admin/reportes/{rid}/resolver", json={"decision": decision, **extra})
    assert r.status_code == 200, r.text
    assert _guardadas() == []


def _estado_cita(cid):
    db = SessionLocal()
    try:
        return db.get(models.Cita, cid).estado
    finally:
        db.close()


@pytest.mark.parametrize("aceptar", [True, False])
def test_cancelar_la_solicitud_cancela_la_atencion(paciente, estudiante, aceptar):
    pid, cid = _con_nota(paciente, estudiante, aceptar=aceptar)
    sid = paciente.get(f"/api/postulaciones/{pid}").json()["solicitud"]["id"]
    assert paciente.post(f"/api/solicitudes/{sid}/cancelar").status_code == 200
    assert _estado_cita(cid) == "Cancelada paciente"


@pytest.mark.parametrize("sancionado, estado", [("paciente", "Cancelada paciente"), ("estudiante", "Cancelada")])
@pytest.mark.parametrize("decision, extra", [("baneo", {}), ("suspension", {"dias": 2})])
def test_sancionar_una_cuenta_cancela_la_atencion(client, paciente, estudiante, sancionado, estado, decision, extra):
    _, cid = _con_nota(paciente, estudiante)
    quien_reporta = estudiante if sancionado == "paciente" else paciente
    rid = quien_reporta.post(f"/api/citas/{cid}/reportar", json={"motivo": "Uso indebido de este canal"}).json()["id"]
    r = crear_admin(client).post(f"/api/admin/reportes/{rid}/resolver", json={"decision": decision, **extra})
    assert r.status_code == 200, r.text
    assert _estado_cita(cid) == estado


def test_retirar_la_publicacion_cancela_la_atencion(client, paciente, estudiante):
    pid, cid = _con_nota(paciente, estudiante)
    _responder(paciente, cid)
    sid = paciente.get(f"/api/postulaciones/{pid}").json()["solicitud"]["id"]
    r = estudiante.post(f"/api/casos/{sid}/reportar", json={"motivo": "ofensivo"})
    assert r.status_code == 201, r.text
    admin = crear_admin(client)
    rid = admin.get("/api/admin/publicaciones/reportes").json()[0]["id"]
    r = admin.post(f"/api/admin/publicaciones/reportes/{rid}/resolver", json={"decision": "advertencia", "retirar": True})
    assert r.status_code == 200, r.text
    assert _estado_cita(cid) == "Cancelada paciente"
    assert _guardadas() == []
