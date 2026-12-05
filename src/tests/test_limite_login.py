"""Límite de intentos de inicio de sesión: tres errores seguidos y hay que esperar 30 segundos."""
from datetime import timedelta

import pytest

from app import limite_login, models
from app.database import SessionLocal


@pytest.fixture()
def reloj(monkeypatch):
    """Reloj que se puede adelantar sin esperar de verdad."""
    momento = [limite_login.ahora()]
    monkeypatch.setattr(limite_login, "ahora", lambda: momento[0])

    def avanzar(**tiempo):
        momento[0] += timedelta(**tiempo)

    return avanzar


def _login(client, contrasena="mala", correo="pac@test.cl"):
    return client.post("/api/login", json={"correo": correo, "contrasena": contrasena})


def _filas():
    db = SessionLocal()
    try:
        return db.query(models.IntentoLogin).count()
    finally:
        db.close()


def test_al_tercer_error_hay_que_esperar_30_segundos(client, paciente, reloj):
    assert [_login(client).status_code for _ in range(2)] == [401, 401]
    r = _login(client)
    assert r.status_code == 429 and r.headers["Retry-After"] == "30"
    assert "Espera 30 segundos" in r.json()["detail"]


def test_durante_la_espera_no_entra_nadie_y_la_espera_no_se_alarga(client, paciente, reloj):
    for _ in range(3):
        _login(client)
    for _ in range(5):   # insistir no la alarga
        assert _login(client).status_code == 429
    reloj(seconds=20)
    r = _login(client, "123456")
    assert r.status_code == 429 and r.headers["Retry-After"] == "10"
    reloj(seconds=11)
    assert _login(client, "123456").status_code == 200


def test_despues_de_esperar_vuelve_a_tener_tres_intentos(client, paciente, reloj):
    for _ in range(3):
        _login(client)
    reloj(seconds=31)
    assert [_login(client).status_code for _ in range(3)] == [401, 401, 429]


def test_entrar_bien_o_dejar_pasar_el_tiempo_reinicia_la_cuenta(client, paciente, reloj):
    _login(client), _login(client)
    assert _login(client, "123456").status_code == 200
    assert _filas() == 0
    assert [_login(client).status_code for _ in range(2)] == [401, 401]
    reloj(minutes=16)   # los errores antiguos no cuentan
    assert _login(client).status_code == 401


def test_el_limite_es_por_correo_y_las_mayusculas_no_lo_saltan(client, paciente, estudiante, reloj):
    _login(client, correo="pac@test.cl"), _login(client, correo="PAC@test.cl")
    assert _login(client, correo="Pac@Test.cl").status_code == 429
    assert _login(client, "123456", "est@test.cl").status_code == 200


def test_un_correo_sin_cuenta_responde_igual(client, reloj):
    assert [_login(client, correo="nadie@test.cl").status_code for _ in range(3)] == [401, 401, 429]


def test_las_filas_viejas_se_limpian(client, reloj):
    _login(client, correo="viejo@test.cl")
    reloj(days=2)
    _login(client, correo="nuevo@test.cl")
    assert _filas() == 1
