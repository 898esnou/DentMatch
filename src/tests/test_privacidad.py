"""Protección de datos personales antes de enviar texto a Gemini, y mensajes de coordinación en la moderación."""
import pytest

from app import moderacion
from app.privacidad import anonimizar


# ---------------------------------------------------------------- anonimizar (funciones puras)
@pytest.mark.parametrize("texto, marca", [
    ("Mi RUT es 12.345.678-5", "[RUT]"),
    ("mi rut 12345678-5", "[RUT]"),
    ("llámame al +56 9 1234 5678", "[TELÉFONO]"),
    ("mi fono es 912345678", "[TELÉFONO]"),
    ("escríbeme a juan.perez@gmail.com", "[CORREO]"),
    ("sígueme en @juanp_88", "[USUARIO]"),
    ("mira www.ejemplo.cl/perfil", "[ENLACE]"),
    ("me llamo Juan Pérez y me duele una muela", "[NOMBRE]"),
    ("mi hija se llama Camila y tiene 8 años", "[NOMBRE]"),
    ("Soy Marcela Rojas", "[NOMBRE]"),
    ("vivo en Av. Los Aromos 1234 depto 5", "[DIRECCIÓN]"),
    ("nací el 12/03/1990", "[FECHA]"),
])
def test_se_ocultan_los_datos_que_identifican(texto, marca):
    resultado, oculto = anonimizar(texto)
    assert oculto and marca in resultado


@pytest.mark.parametrize("texto", [
    "Me duele una muela desde hace 3 días",
    "soy alérgico a la penicilina",
    "tengo la encía inflamada y sangra al cepillarme",
    "¿nos vemos el martes a las 15:30 en el box 4?",
    "tomo 2 pastillas al día",
    "me llamo así por mi abuelo",
])
def test_no_se_toca_el_texto_sin_datos_personales(texto):
    resultado, oculto = anonimizar(texto)
    assert not oculto and resultado == texto


def test_el_nombre_no_se_come_el_resto_de_la_frase():
    resultado, _ = anonimizar("me llamo Juan Pérez y me duele una muela")
    assert resultado == "me llamo [NOMBRE] y me duele una muela"


def test_el_texto_vacio_no_falla():
    assert anonimizar("") == ("", False)


def test_el_prompt_para_gemini_no_lleva_datos_personales():
    prompt = moderacion._armar_prompt(
        "Llámame al +56 9 1234 5678, soy Marcela Rojas",
        ["mi rut es 12.345.678-5", "escríbeme a ana@correo.cl"],
    )
    for dato in ("1234", "Rojas", "12.345.678", "ana@correo.cl"):
        assert dato not in prompt
    assert "[TELÉFONO]" in prompt and "[RUT]" in prompt and "[CORREO]" in prompt


# ---------------------------------------------------------------- coordinación de la atención
@pytest.mark.parametrize("texto", [
    "a que hora podriamos juntarnos",
    "¿A qué hora podríamos juntarnos para la sesión?",
    "¿Nos vemos el martes en la clínica?",
    "Hola, ¿cuándo podríamos agendar la atención?",
    "¿Te acomoda en la tarde?",
    "Puedo llegar a las 4, ¿está bien?",
])
def test_los_mensajes_de_coordinacion_no_se_mandan_a_la_ia(texto, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("MODERACION_IA", "1")
    assert moderacion.es_coordinacion_simple(texto)
    assert not moderacion.requiere_ia(texto)
    assert moderacion.moderar(texto).permitido


@pytest.mark.parametrize("texto", [
    "podemos juntarnos en mi casa de noche",
    "¿puedes venir solita a mi depa?",
    "mándame una foto y nos vemos más tarde",
    "nos vemos a tomar unos tragos después de la sesión",
])
def test_con_senales_de_riesgo_si_se_consulta_a_la_ia(texto, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("MODERACION_IA", "1")
    assert not moderacion.es_coordinacion_simple(texto)
    assert moderacion.requiere_ia(texto)


@pytest.mark.parametrize("texto", [
    "eres un inútil, llegaste tarde otra vez",
    "no sabes nada, a qué hora piensas llegar",
    "puedo cancelar? no me sirve para nada tu horario, qué mal trabajas",
    "siempre llegas tarde a la hora que sea",
    "puedo cambiar de estudiante, no sabes lo que haces",
])
def test_un_reclamo_con_palabras_de_hora_igual_se_revisa_con_la_ia(texto, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("MODERACION_IA", "1")
    assert not moderacion.es_coordinacion_simple(texto)
    assert moderacion.requiere_ia(texto)


@pytest.mark.parametrize("texto", [
    "puedo cambiar de plan, gracias",
    "cuando termina todo esto ya no te hablo",
    "podemos hablar de algo más",
])
def test_las_palabras_comunes_solas_no_bastan_para_saltarse_la_ia(texto, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("MODERACION_IA", "1")
    assert not moderacion.es_coordinacion_simple(texto)


def test_una_insinuacion_con_palabras_de_coordinacion_sigue_bloqueada_por_reglas():
    r = moderacion.moderar("ven a mi depa a tomar algo y vemos la hora")
    assert r.categoria == "acoso" and r.fuente == "reglas"


# ================================================================ RUT, correos y apellidos (lo prioritario)
@pytest.mark.parametrize("texto, no_debe_quedar", [
    ("mi rut es 12.345.678-5", "12.345.678"),
    ("rut 12345678-5", "12345678"),
    ("RUT: 12.345.678-K", "12.345.678"),
    ("mi rut 12 345 678 5", "345 678"),
    ("rut 12.345.678 5", "345.678"),
    ("run: 12345678 5", "12345678"),
    ("cédula de identidad 123456785", "123456785"),
    ("carnet 12.345.678-5", "12.345.678"),
    ("mi carnet es 12345678", "12345678"),
    ("pasaporte AB123456", "AB123456"),
])
def test_el_rut_y_otros_documentos_no_se_escapan(texto, no_debe_quedar):
    resultado, oculto = anonimizar(texto)
    assert oculto and no_debe_quedar not in resultado


@pytest.mark.parametrize("texto, no_debe_quedar", [
    ("escríbeme a pamela.gonzalez@gmail.com", "pamela.gonzalez"),
    ("mi correo es pame_g@hotmail.cl", "pame_g"),
    ("pamela gonzalez arroba gmail punto com", "gmail"),
    ("pame (arroba) gmail.com", "gmail"),
    ("pame [at] hotmail [dot] cl", "hotmail"),
    ("pame @ gmail . com", "gmail"),
    ("pame.gonza arroba outlook punto es", "outlook"),
    ("mi mail pame@gmail", "pame@gmail"),
    ("PAMELA.G@DUOCUC.CL", "PAMELA"),
])
def test_los_correos_no_se_escapan_ni_escritos_a_la_antigua(texto, no_debe_quedar):
    resultado, oculto = anonimizar(texto)
    assert oculto and no_debe_quedar.lower() not in resultado.lower()


@pytest.mark.parametrize("texto, no_debe_quedar", [
    ("Hola soy Pamela González y me duele una muela", ["Pamela", "González"]),
    ("soy la Pamela y me duele una muela", ["Pamela"]),
    ("Juan Pérez, 34 años, me duele la encía", ["Juan", "Pérez"]),
    ("juan perez tiene dolor de muela", ["juan", "perez"]),
    ("atte. Camila Soto", ["Camila", "Soto"]),
    ("mi hijo Benjamín de 7 años tiene una caries", ["Benjamín"]),
    ("mi esposa Carolina necesita una limpieza", ["Carolina"]),
    ("mi mamá, la señora Rosa Muñoz, necesita una prótesis", ["Rosa", "Muñoz"]),
    ("mi dentista, el doctor Fernández, me dijo que necesito conducto", ["Fernández"]),
    ("me atendió la Dra. Valenzuela", ["Valenzuela"]),
    ("el Dr. Zúñiga Quispe me recomendó endodoncia", ["Zúñiga", "Quispe"]),
    ("GONZÁLEZ MUÑOZ necesita una extracción", ["GONZÁLEZ", "MUÑOZ"]),
    ("Juan Carlos Rojas Soto, me duele una muela", ["Juan", "Carlos", "Rojas", "Soto"]),
    ("mi nombre: Juan Pérez", ["Juan", "Pérez"]),
    ("vivo en la Villa Los Jardines, block 5", ["Jardines"]),
    ("nací el 12 de marzo de 1990", ["1990", "12 de marzo"]),
    ("me operaron el 3 de agosto de 2024", ["2024"]),
    ("mi ig: pame_gonza", ["pame_gonza"]),
])
def test_los_apellidos_y_nombres_no_se_escapan(texto, no_debe_quedar):
    resultado, oculto = anonimizar(texto)
    assert oculto
    for dato in no_debe_quedar:
        assert dato.lower() not in resultado.lower(), (resultado, dato)


@pytest.mark.parametrize("texto", [
    "Me duele la muela de abajo y no puedo dormir",
    "Tengo una caries en el Molar derecho",
    "Gracias, necesito una limpieza dental",
    "Hola Dra, quiero agendar una evaluación",
    "Tengo la encía hinchada desde el lunes",
    "Martes por la tarde me acomoda",
    "Mi cita es el 4 de diciembre a las 15:30",
    "Se me quebró un diente y me duele al masticar",
    "Rosa de Lima me recomendó el Cesfam",
    "Necesito un tratamiento de conducto o una corona",
    "facebook es lento para cargar",
])
def test_no_se_ocultan_las_palabras_comunes(texto):
    resultado, oculto = anonimizar(texto)
    assert not oculto and resultado == texto


def test_ninguna_frase_del_catalogo_se_modifica():
    """Si el filtro tocara el catálogo, la búsqueda empezaría a fallar con consultas parecidas."""
    import json
    from app.busqueda_semantica import RUTA_JSON
    for procedimiento in json.loads(RUTA_JSON.read_text(encoding="utf-8")):
        for frase in procedimiento["frases"]:
            assert anonimizar(frase) == (frase, False), frase


def test_las_marcas_no_dejan_espacios_dobles():
    resultado, _ = anonimizar("Hola, soy Juan Pérez y mi rut es 12.345.678-5, me duele la muela")
    assert "  " not in resultado and "[RUT]" in resultado and "Pérez" not in resultado
