"""Aceptación de los términos y la política de datos al crear la cuenta."""
from app import models
from app.database import SessionLocal

DATOS = {"nombre_completo": "Ana Pérez Soto", "rut": "12.345.678-5", "correo": "ana@test.cl",
         "contrasena": "123456", "rol": "paciente"}


def test_no_se_crea_la_cuenta_sin_aceptar_los_terminos(client):
    r = client.post("/api/registro", data=DATOS)
    assert r.status_code == 400 and "términos" in r.json()["detail"]
    db = SessionLocal()
    try:
        assert db.query(models.Usuario).count() == 0
    finally:
        db.close()


def test_aceptar_los_terminos_deja_constancia_con_la_version(client):
    r = client.post("/api/registro", data={**DATOS, "acepta_terminos": "true"})
    assert r.status_code == 201, r.text
    db = SessionLocal()
    try:
        filas = db.query(models.AceptacionTerminos).all()
        assert len(filas) == 1
        assert filas[0].usuario_id == r.json()["id"] and filas[0].version and filas[0].fecha
    finally:
        db.close()


def test_rechazar_los_terminos_explicitamente_tampoco_crea_la_cuenta(client):
    assert client.post("/api/registro", data={**DATOS, "acepta_terminos": "false"}).status_code == 400


def test_los_otros_errores_del_formulario_se_informan_primero(client):
    r = client.post("/api/registro", data={**DATOS, "rol": "admin"})
    assert r.status_code == 400 and r.json()["detail"] == "Rol inválido"


def test_la_pagina_de_terminos_es_publica_y_explica_la_ia_y_los_derechos(client):
    r = client.get("/terminos")
    assert r.status_code == 200
    html = r.text
    for texto in ("Si eres paciente", "Si eres estudiante", "Gemini", "plan gratuito", "fuera de Chile", "borrado de tus datos", "dentmatch04@gmail.com", "mayor de 18"):
        assert texto in html
