"""Disponibilidad entre paciente y estudiante: lectura de horas y explicación de lo que no coincide."""
import pytest

from app.matching import (
    explicar_desajuste_disponibilidad,
    interpretar_disponibilidad,
    motivos_de_coincidencia,
    puntaje_disponibilidad,
)

ESTUDIANTE_MANANA = "lunes a viernes desde 9 AM hasta las 13 PM aprox"


# ---------------------------------------------------------------- lectura de horas
@pytest.mark.parametrize("texto, turnos", [
    (ESTUDIANTE_MANANA, {"manana"}),                 # "13 PM" no convierte la mañana en tarde
    ("martes de 14 a 18", {"tarde"}),
    ("de 2 a 6 pm", {"tarde"}),                      # el pm vale para las dos horas
    ("desde las 15:00 hasta las 19:00", {"tarde"}),
    ("9:00 - 13:00", {"manana"}),
    ("entre las 10 y las 13", {"manana"}),
    ("de 8 a 20", {"manana", "tarde"}),
    ("de 12 a 16", {"tarde"}),                       # 12 a 13 es la hora de almuerzo: no cuenta
    ("de 11 a 15", {"tarde"}),
    ("de 20 a 23", {"noche"}),
    ("jueves por la tarde", {"tarde"}),
    ("martes y jueves por la mañana", {"manana"}),
])
def test_los_turnos_se_leen_de_las_horas(texto, turnos):
    assert interpretar_disponibilidad(texto)[1] == turnos


def test_las_horas_no_cambian_los_dias():
    dias, _ = interpretar_disponibilidad(ESTUDIANTE_MANANA)
    assert dias == {"lunes", "martes", "miercoles", "jueves", "viernes"}


def test_numeros_que_no_son_horas_no_se_leen_como_horario():
    assert interpretar_disponibilidad("de 2 a 30 veces")[1] == set()


# ---------------------------------------------------------------- el caso reportado
def test_tarde_del_paciente_no_coincide_con_un_estudiante_de_mananas():
    assert puntaje_disponibilidad("jueves por la tarde", ESTUDIANTE_MANANA) == pytest.approx(0.5)   # coincide el día, no el turno
    assert "Su disponibilidad coincide con la tuya" not in motivos_de_coincidencia("Endodoncia", 1.0, 0.5)
    assert explicar_desajuste_disponibilidad("jueves por la tarde", ESTUDIANTE_MANANA) == (
        "Atiende en la mañana; tú indicaste la tarde"
    )


def test_si_coincide_no_hay_desajuste_y_el_motivo_aparece():
    assert explicar_desajuste_disponibilidad("jueves por la mañana", ESTUDIANTE_MANANA) is None
    assert "Su disponibilidad coincide con la tuya" in motivos_de_coincidencia("Endodoncia", 1.0, 1.0)


@pytest.mark.parametrize("paciente, estudiante, esperado", [
    ("lunes por la tarde", "martes por la tarde", "Atiende martes; tú indicaste lunes"),
    ("lunes por la mañana", "martes por la tarde", "Sus días y su horario no coinciden con los tuyos"),
    ("lunes, miércoles y viernes", "martes y jueves", "Atiende martes y jueves; tú indicaste lunes, miércoles y viernes"),
    ("lunes a viernes por la tarde", "martes por la tarde", "Su disponibilidad coincide solo en parte con la tuya"),
])
def test_explica_por_que_no_coincide(paciente, estudiante, esperado):
    assert explicar_desajuste_disponibilidad(paciente, estudiante) == esperado


def test_sin_datos_no_se_explica_nada():
    assert explicar_desajuste_disponibilidad(None, "martes por la tarde") is None
    assert explicar_desajuste_disponibilidad("martes", "") is None


# ---------------------------------------------------------------- en la API
from tests.conftest import SOLICITUD  # noqa: E402
from tests.test_busqueda import crear_estudiante, falsa_busqueda, limpiar_limitadores  # noqa: E402,F401


def test_la_busqueda_muestra_el_desajuste_al_final_de_los_motivos(paciente, falsa_busqueda):
    paciente.put("/api/perfil/paciente", json={"comuna": "Recoleta", "disponibilidad": "jueves por la tarde"})
    crear_estudiante(1, comuna="Recoleta", disponibilidad=ESTUDIANTE_MANANA)
    estudiante = paciente.post("/api/busqueda", json={"texto": "quiero limpiarme los dientes"}).json()["estudiantes"][0]
    assert estudiante["desajustes"] == ["Atiende en la mañana; tú indicaste la tarde"]
    assert "Su disponibilidad coincide con la tuya" not in estudiante["motivos"]


def test_si_la_disponibilidad_coincide_no_hay_desajustes(paciente, falsa_busqueda):
    paciente.put("/api/perfil/paciente", json={"comuna": "Recoleta", "disponibilidad": "jueves por la mañana"})
    crear_estudiante(1, comuna="Recoleta", disponibilidad=ESTUDIANTE_MANANA)
    estudiante = paciente.post("/api/busqueda", json={"texto": "quiero limpiarme los dientes"}).json()["estudiantes"][0]
    assert estudiante["desajustes"] == [] and "Su disponibilidad coincide con la tuya" in estudiante["motivos"]


def test_la_lista_de_estudiantes_tambien_explica_el_desajuste(paciente):
    solicitud = paciente.post("/api/solicitudes", json={**SOLICITUD, "disponibilidad": "Jueves por la tarde"}).json()
    crear_estudiante(1, area=SOLICITUD["area"], comuna=SOLICITUD["comuna"], disponibilidad=ESTUDIANTE_MANANA)
    lista = paciente.get(f"/api/estudiantes?solicitud_id={solicitud['id']}").json()
    assert lista[0]["desajustes"] == ["Atiende en la mañana; tú indicaste la tarde"]


# ---------------------------------------------------------------- peso de la ubicación y la disponibilidad
from app.matching import calcular_puntaje, suavizar_disponibilidad, suavizar_ubicacion  # noqa: E402


def test_valores_suavizados():
    assert [suavizar_ubicacion(u) for u in (1.0, 0.6, 0.4, 0.3)] == pytest.approx([1.0, 0.8, 0.7, 0.3])
    assert [suavizar_disponibilidad(d) for d in (0.0, 0.2, 0.5, 1.0)] == pytest.approx([0.0, 0.68, 0.8, 1.0])


def test_una_comuna_cercana_o_un_horario_parcial_casi_no_restan():
    ideal = calcular_puntaje(0.6, 1.0, 1.0)
    assert ideal - calcular_puntaje(0.6, 0.6, 1.0) <= 6      # comuna vecina
    assert ideal - calcular_puntaje(0.6, 1.0, 0.5) <= 4      # coincide el día pero no el turno
    assert ideal - calcular_puntaje(0.6, 0.6, 0.5) <= 10     # las dos cosas a la vez


def test_estar_muy_lejos_o_sin_ningun_horario_en_comun_si_resta():
    ideal = calcular_puntaje(0.6, 1.0, 1.0)
    assert ideal - calcular_puntaje(0.6, 0.3, 1.0) >= 15     # muy lejos
    assert ideal - calcular_puntaje(0.6, 1.0, 0.0) >= 15     # horarios que no se parecen en nada


def test_el_procedimiento_sigue_mandando_en_el_orden():
    cerca_pero_otro_tratamiento = calcular_puntaje(0.0, 1.0, 1.0)
    lejos_pero_el_tratamiento_correcto = calcular_puntaje(1.0, 0.3, 0.5)
    assert lejos_pero_el_tratamiento_correcto > cerca_pero_otro_tratamiento
