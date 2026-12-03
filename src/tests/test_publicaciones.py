"""Reportes de publicaciones de pacientes, veredictos del administrador y listado de todo lo publicado."""
import pytest

from tests.conftest import SOLICITUD
from tests.test_busqueda import crear_admin


def _publicar(paciente, **cambios):
    r = paciente.post("/api/solicitudes", json={**SOLICITUD, **cambios})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _reportar(estudiante, sid, motivo="broma", detalle="No parece real"):
    return estudiante.post(f"/api/casos/{sid}/reportar", json={"motivo": motivo, "detalle": detalle})


def _resolver(admin, rid, decision, **extra):
    return admin.post(f"/api/admin/publicaciones/reportes/{rid}/resolver", json={"decision": decision, **extra})


def _pendientes(admin):
    return admin.get("/api/admin/publicaciones/reportes").json()


def _avisos(sesion):
    return " ".join(a["texto"] for a in sesion.get("/api/avisos").json())


def test_publicar_no_tiene_filtro_de_contenido(paciente):
    assert _publicar(paciente, descripcion="Quiero vender una bicicleta usada, broma total")


def test_el_estudiante_reporta_y_el_admin_lo_ve(client, paciente, estudiante):
    sid = _publicar(paciente)
    assert _reportar(estudiante, sid).status_code == 201
    assert estudiante.get("/api/casos").json()[0]["ya_reportado"] is True
    assert _reportar(estudiante, sid).status_code == 409

    admin = crear_admin(client)
    x = _pendientes(admin)[0]
    assert x["motivo"] == "Broma o información falsa" and x["detalle"] == "No parece real"
    assert x["reportado"]["nombre"] == "Camila Soto Morales" and x["reportante"] == "Matías Rojas Valenzuela"
    assert SOLICITUD["descripcion"] in x["publicacion"]
    assert admin.get("/api/admin/resumen").json()["publicaciones_pendientes"] == 1
    assert "Matías" not in _avisos(paciente)


def test_solo_estudiantes_verificados_reportan(paciente, paciente2, estudiante_nuevo):
    sid = _publicar(paciente)
    assert _reportar(paciente2, sid).status_code == 403
    assert _reportar(estudiante_nuevo, sid).status_code == 403


def test_motivo_invalido_y_publicacion_inexistente(paciente, estudiante):
    sid = _publicar(paciente)
    assert _reportar(estudiante, sid, motivo="cualquiera").status_code == 422
    assert _reportar(estudiante, 999).status_code == 404


def test_solo_el_admin_revisa_y_ve_todo(paciente, estudiante):
    for sesion in (paciente, estudiante):
        assert sesion.get("/api/admin/publicaciones").status_code == 403
        assert sesion.get("/api/admin/publicaciones/reportes").status_code == 403
        assert _resolver(sesion, 1, "baneo").status_code == 403


def test_no_hacer_nada(client, paciente, estudiante):
    sid = _publicar(paciente)
    rid = _reportar(estudiante, sid).json()["id"]
    admin = crear_admin(client)
    r = _resolver(admin, rid, "descartar")
    assert r.status_code == 200 and r.json()["decision"] == "descartar"
    assert r.json()["reportado"]["advertencias"] == 0
    assert paciente.get(f"/api/solicitudes/{sid}").json()["estado"] != "Cancelada"
    assert "advertencia" not in _avisos(paciente)
    assert "no encontramos un incumplimiento" in _avisos(estudiante)
    assert _resolver(admin, rid, "baneo").status_code == 409


@pytest.mark.parametrize("retirar", [True, False])
def test_advertencia_con_o_sin_retirar_la_publicacion(client, paciente, estudiante, retirar):
    sid = _publicar(paciente)
    estudiante.post("/api/postulaciones", json={"solicitud_id": sid})
    rid = _reportar(estudiante, sid).json()["id"]
    r = _resolver(crear_admin(client), rid, "advertencia", retirar=retirar, mensaje="Publica solo temas dentales")
    assert r.status_code == 200, r.text
    assert r.json()["reportado"]["advertencias"] == 1
    estado = paciente.get(f"/api/solicitudes/{sid}").json()["estado"]
    assert (estado == "Cancelada") is retirar
    avisos = _avisos(paciente)
    assert "llevas 1 de 3" in avisos and "Publica solo temas dentales" in avisos
    assert ("fue retirada" in avisos) is retirar


def test_la_tercera_advertencia_banea(client, paciente, estudiante):
    admin = crear_admin(client)
    ids = [_publicar(paciente) for _ in range(3)]
    for numero, sid in enumerate(ids, start=1):
        rid = _reportar(estudiante, sid).json()["id"]
        r = _resolver(admin, rid, "advertencia", retirar=False)
        assert r.json()["reportado"]["advertencias"] == numero
    assert r.json()["reportado"]["estado_cuenta"] == "baneado"
    assert paciente.get("/api/solicitudes").status_code == 403
    cuenta = next(c for c in admin.get("/api/admin/cuentas").json() if c["rol"] == "paciente")
    assert cuenta["reportes_recibidos"] == 3 and cuenta["advertencias"] == 3
    # al reactivar, vuelve con la cuenta limpia
    admin.post(f"/api/admin/cuentas/{cuenta['id']}/levantar-sancion")
    cuenta = next(c for c in admin.get("/api/admin/cuentas").json() if c["rol"] == "paciente")
    assert cuenta["advertencias"] == 0


@pytest.mark.parametrize("decision, extra, estado", [("suspension", {"dias": 3}, "suspendido"), ("baneo", {}, "baneado")])
def test_time_out_y_baneo(client, paciente, estudiante, decision, extra, estado):
    sid = _publicar(paciente)
    rid = _reportar(estudiante, sid).json()["id"]
    r = _resolver(crear_admin(client), rid, decision, **extra)
    assert r.status_code == 200, r.text
    assert r.json()["reportado"]["estado_cuenta"] == estado
    assert estudiante.get("/api/casos").json() == []
    assert paciente.get("/api/solicitudes").status_code == 403


def test_el_time_out_exige_los_dias(client, paciente, estudiante):
    rid = _reportar(estudiante, _publicar(paciente)).json()["id"]
    assert _resolver(crear_admin(client), rid, "suspension").status_code == 422


def test_varios_reportes_de_la_misma_publicacion_sancionan_una_sola_vez(client, paciente, estudiante, estudiante2):
    sid = _publicar(paciente)
    rid = _reportar(estudiante, sid).json()["id"]
    _reportar(estudiante2, sid)
    admin = crear_admin(client)
    assert _pendientes(admin)[0]["reportes_de_esta_publicacion"] == 2
    r = _resolver(admin, rid, "advertencia", retirar=False)
    assert r.json()["reportado"]["advertencias"] == 1
    assert _pendientes(admin) == []
    assert "tomamos las medidas" in _avisos(estudiante2)


def test_queda_la_copia_aunque_el_paciente_edite(client, paciente, estudiante):
    sid = _publicar(paciente)
    _reportar(estudiante, sid)
    assert paciente.patch(f"/api/solicitudes/{sid}", json={"descripcion": "Texto corregido por el paciente"}).status_code == 200
    x = _pendientes(crear_admin(client))[0]
    assert SOLICITUD["descripcion"] in x["publicacion"] and "Texto corregido" in x["publicacion_actual"]


def test_el_admin_ve_las_publicaciones_de_ambos_roles(client, paciente, estudiante):
    _publicar(paciente)
    r = estudiante.post("/api/requerimientos", json={
        "tratamiento": "Endodoncia molar", "area": "endodoncia", "tutor": "Prof. Zafiro", "cantidad_requerida": 2,
    })
    assert r.status_code in (200, 201), r.text
    admin = crear_admin(client)
    todas = admin.get("/api/admin/publicaciones").json()
    assert {p["tipo"] for p in todas} == {"paciente", "estudiante"}
    solo = admin.get("/api/admin/publicaciones?tipo=estudiante").json()
    assert [p["titulo"] for p in solo] == ["Endodoncia molar"]
    assert [p["tipo"] for p in admin.get("/api/admin/publicaciones?q=zafiro").json()] == ["estudiante"]
    uid = next(p["usuario_id"] for p in todas if p["tipo"] == "paciente")
    assert [p["tipo"] for p in admin.get(f"/api/admin/publicaciones?usuario_id={uid}").json()] == ["paciente"]
    assert admin.get("/api/admin/publicaciones?tipo=otro").status_code == 422
