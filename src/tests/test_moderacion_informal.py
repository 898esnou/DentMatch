"""Jerga ("weón", "wea"): se pide reescribir sin sancionar. Y los mensajes de coordinación no se tratan como faltas."""
import pytest

from app import models, moderacion
from app.database import SessionLocal
from tests.test_chat import _enviar, _vinculo


def _advertencias(usuario_id):
    db = SessionLocal()
    try:
        return db.query(models.Advertencia).filter(models.Advertencia.usuario_id == usuario_id).count()
    finally:
        db.close()


# ---------------------------------------------------------------- reglas (funciones puras)
@pytest.mark.parametrize("texto", [
    "weon a que hora nos juntamos",
    "oye weón, a qué hora te queda bien",
    "wn a que hora llegas",
    "la wea me duele desde ayer",
    "weeeeon po",
    "WEONES, hola",
    "w3on cuanto cuesta",
])
def test_la_jerga_sola_se_pide_reescribir_sin_sancionar(texto):
    r = moderacion.evaluar_con_reglas(texto)
    assert r.categoria == "informal" and r.fuente == "reglas"
    assert not r.cuenta_como_advertencia and not r.se_guarda_como_evidencia


def test_la_jerga_con_tono_de_ataque_la_decide_la_ia(monkeypatch):
    monkeypatch.setenv("MODERACION_IA", "1")
    monkeypatch.setenv("GEMINI_API_KEY_MODERACION", "clave-falsa")
    for texto in ("no seas weon po, llega a la hora", "eres un weon", "qué weon más pesado"):
        assert moderacion.evaluar_con_reglas(texto).permitido             # las reglas no deciden
        assert not moderacion.es_coordinacion_simple(texto)                # y el atajo de coordinación no la deja pasar
        assert moderacion.requiere_ia(texto)                               # se le pregunta a la IA

    respuestas = iter([moderacion.Resultado("insulto", "ia"), moderacion.Resultado("informal", "ia")])
    monkeypatch.setattr(moderacion, "clasificar_con_ia", lambda t, c: next(respuestas))
    assert moderacion.moderar("eres un weon").cuenta_como_advertencia
    assert not moderacion.moderar("eres un weon").cuenta_como_advertencia


@pytest.mark.parametrize("texto", [
    "a que hora podriamos juntarnos",
    "¿A qué hora podríamos juntarnos para la sesión?",
    "dale po, nos vemos al tiro",
    "oye, cachai que mañana no puedo ir, me surgió algo",
    "hola hermano, a qué hora te queda bien",
])
def test_los_modismos_normales_no_son_faltas(texto):
    assert moderacion.evaluar_con_reglas(texto).permitido


@pytest.mark.parametrize("texto", [
    "te invito a tomar algo después de la atención",
    "podemos salir contigo después de la sesión",
])
def test_una_invitacion_personal_no_pasa_por_el_atajo_de_coordinacion(texto):
    assert not moderacion.es_coordinacion_simple(texto)


def test_la_ia_conoce_la_categoria_informal():
    assert moderacion.interpretar_respuesta('{"categoria": "informal"}') == "informal"
    assert "informal" in moderacion._INSTRUCCIONES and "qué mal trabajas" in moderacion._INSTRUCCIONES


# ---------------------------------------------------------------- en el chat
def test_un_mensaje_informal_se_rechaza_sin_advertencia_ni_guardarlo(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    r = _enviar(estudiante, pid, "weon a que hora nos juntamos")
    assert r.status_code == 422
    assert "espacio profesional" in r.json()["detail"] and "no suma advertencias" in r.json()["detail"]
    assert "Advertencia" not in r.json()["detail"]
    assert _advertencias(estudiante.id) == 0
    hilo = paciente.get(f"/api/chat/{pid}/mensajes").json()
    assert hilo["mensajes"] == [] and hilo["aviso_moderacion"] is None      # la otra persona no se entera de nada


def test_la_jerga_repetida_nunca_banea_la_cuenta(paciente, estudiante):
    pid = _vinculo(paciente, estudiante)
    for _ in range(6):
        assert _enviar(estudiante, pid, "wea, a qué hora").status_code == 422
    assert _advertencias(estudiante.id) == 0
    assert _enviar(estudiante, pid, "Hola, ¿a qué hora nos juntamos?").status_code == 201   # la cuenta sigue activa


def test_si_la_ia_dice_informal_tampoco_se_sanciona(paciente, estudiante, monkeypatch):
    monkeypatch.setattr(moderacion, "clasificar_con_ia", lambda t, c: moderacion.Resultado("informal", "ia"))
    pid = _vinculo(paciente, estudiante)
    r = _enviar(estudiante, pid, "me duele caleta la muela, hermano")
    assert r.status_code == 422 and "no suma advertencias" in r.json()["detail"]
    assert _advertencias(estudiante.id) == 0


def test_una_queja_sin_insultos_no_es_una_falta(paciente, estudiante, monkeypatch):
    monkeypatch.setattr(moderacion, "clasificar_con_ia", lambda t, c: moderacion.OK)   # lo que debe responder la IA
    pid = _vinculo(paciente, estudiante)
    assert _enviar(paciente, pid, "me parece caro lo que cobran, voy a reclamar").status_code == 201
    assert _advertencias(paciente.id) == 0
