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


# ================================================================ Nombres comunes, RUT con verificador y más datos sensibles
@pytest.mark.parametrize("texto, no_debe_quedar", [
    ("Benjamín", "Benjamín"),
    ("hola soy benjamin y me duele una muela", "benjamin"),
    ("Jorge me duele una muela", "Jorge"),
    ("quiero hablar con jorge", "jorge"),
    ("Felipe tiene dolor", "Felipe"),
    ("me atendió felipe", "felipe"),
    ("camila necesita limpieza", "camila"),
    ("me duele la muela dice Valentina", "Valentina"),
    ("con Ximena el martes", "Ximena"),
    ("dile a Rodrigo que llegue", "Rodrigo"),
    ("Hola, Nicolás", "Nicolás"),
    ("mi hija Isidora", "Isidora"),
    ("mati", "mati"),
    ("mi mamá Rosa", "Rosa"),
    ("la señora Clara", "Clara"),
    ("Tomás Fuentes", "Tomás"),
])
def test_los_nombres_comunes_se_ocultan_aunque_vayan_solos(texto, no_debe_quedar):
    resultado, oculto = anonimizar(texto)
    assert oculto and no_debe_quedar.lower() not in resultado.lower(), resultado


def test_no_se_ocultan_nombres_que_tambien_son_palabras_comunes_sin_contexto():
    for texto in ("tomas pastillas dos veces al día", "una explicación clara por favor", "en el mar me dolió la muela",
                  "Paz y tranquilidad necesito", "Julio es un mes difícil", "Rosa de Lima me recomendó el Cesfam"):
        assert anonimizar(texto) == (texto, False), texto


@pytest.mark.parametrize("rut, esperado", [
    ("12345678", "5"), ("11111111", "1"), ("22222222", "2"), ("7654321", "6"), ("10000013", "K"), ("10000004", "0"),
])
def test_digito_verificador_del_rut(rut, esperado):
    from app.privacidad import digito_verificador
    assert digito_verificador(rut) == esperado


@pytest.mark.parametrize("texto", [
    "123456785", "mi rut 12345678-5", "12.345.678", "7.654.321-6", "76543216", "12345678k", "168945728",
])
def test_el_rut_se_detecta_en_cualquier_formato(texto):
    resultado, oculto = anonimizar(texto)
    assert oculto and "[RUT]" in resultado and not any(c.isdigit() for c in resultado), resultado


def test_un_numero_de_ocho_digitos_con_verificador_incorrecto_no_se_toma_por_rut():
    resultado, _ = anonimizar("lo anoté con el número 12345679")
    assert "[RUT]" not in resultado


@pytest.mark.parametrize("texto", [
    "llámame al 912 345 678", "mi cel es 9-1234-5678", "+56 9 8765 4321", "contacto 9 12 34 56 78", "fono (2) 2345 6789",
    "telefono 32 2345678", "+1 415 555 2671", "wsp 9 1234 5678", "mi número es nueve ocho siete seis cinco cuatro tres dos uno",
])
def test_los_telefonos_se_ocultan_en_distintos_formatos(texto):
    resultado, oculto = anonimizar(texto)
    assert oculto and "[TELÉFONO]" in resultado and not any(c.isdigit() for c in resultado), resultado


@pytest.mark.parametrize("texto, marca", [
    ("tarjeta 4111-1111-1111-1111", "[TARJETA]"),
    ("mi tarjeta 4111111111111111", "[TARJETA]"),
    ("cuenta corriente 00123456789", "[CUENTA]"),
    ("mi cuenta vista 123456789012", "[CUENTA]"),
    ("patente BBCL12", "[PATENTE]"),
    ("mi auto es BBCL-12", "[PATENTE]"),
    ("patente ab1234", "[PATENTE]"),
])
def test_tarjetas_cuentas_y_patentes_se_ocultan(texto, marca):
    resultado, oculto = anonimizar(texto)
    assert oculto and marca in resultado, resultado


@pytest.mark.parametrize("texto", [
    "el tratamiento cuesta $1.234.567", "me cobraron 150.000 pesos", "tengo cita a las 15:30", "dientes 11 12 21 22",
    "me duele desde hace 12 dias", "el martes 4 de diciembre", "tomo 500 mg de paracetamol cada 8 horas",
    "tengo 35 años", "necesito atención en Providencia", "mi mamá tiene 60 años y le faltan dientes",
])
def test_los_numeros_normales_de_una_consulta_no_se_tocan(texto):
    assert anonimizar(texto) == (texto, False), texto


def test_las_marcas_ya_puestas_no_se_vuelven_a_tocar():
    resultado, _ = anonimizar("mi rut es 12.345.678-5")
    assert resultado == "mi rut es [RUT]"


def test_el_js_de_nombres_del_navegador_esta_al_dia():
    """El aviso mientras se escribe usa frontend/js/nombres-comunes.js: se genera desde app/nombres.py."""
    from scripts.generar_nombres_js import RUTA_JS, contenido_js
    actual = RUTA_JS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert actual == contenido_js(), "Ejecuta: python -m scripts.generar_nombres_js"


# ================================================================ lo que REALMENTE se envía a Gemini en el chat
class _ClienteFalso:
    """Reemplaza al cliente de Gemini: guarda lo que le llega, para comprobar que no lleva datos personales."""

    def __init__(self):
        self.recibido = []
        self.models = self

    def generate_content(self, model, contents, config):
        self.recibido.append(contents)

        class _Respuesta:
            text = '{"categoria": "ok"}'

        return _Respuesta()


def _activar_ia_falsa(monkeypatch):
    cliente = _ClienteFalso()
    monkeypatch.setenv("MODERACION_IA", "1")
    monkeypatch.setenv("GEMINI_API_KEY_MODERACION", "clave-de-prueba")
    monkeypatch.setattr(moderacion, "_obtener_cliente", lambda: cliente)
    return cliente


DATOS_PERSONALES = ["Pamela", "González", "12.345.678", "pamela@gmail.com", "8765 4321", "Los Aromos 1234"]
MENSAJE_CON_DATOS = (
    "Hola, soy Pamela González, mi rut es 12.345.678-5, mi correo pamela@gmail.com y mi fono +56 9 8765 4321. "
    "Vivo en Los Aromos 1234, el dolor es fuerte y necesito atención"
)


def test_lo_que_recibe_gemini_en_la_moderacion_no_lleva_datos_personales(monkeypatch):
    cliente = _activar_ia_falsa(monkeypatch)
    moderacion.clasificar_con_ia(MENSAJE_CON_DATOS, ["mi correo es pamela@gmail.com", "soy Pamela González"])
    assert len(cliente.recibido) == 1
    enviado = cliente.recibido[0]
    for dato in DATOS_PERSONALES:
        assert dato not in enviado, dato
    assert "[RUT]" in enviado and "[CORREO]" in enviado and "[TELÉFONO]" in enviado


def test_en_el_chat_gemini_no_ve_los_datos_pero_la_otra_persona_si_recibe_el_mensaje_original(
    paciente, estudiante, monkeypatch
):
    from tests.test_chat import _enviar, _vinculo

    cliente = _activar_ia_falsa(monkeypatch)
    pid = _vinculo(paciente, estudiante)
    assert _enviar(paciente, pid, MENSAJE_CON_DATOS).status_code == 201

    enviado = " ".join(cliente.recibido)
    assert cliente.recibido and not any(dato in enviado for dato in DATOS_PERSONALES)
    # El mensaje se entrega y se guarda tal cual lo escribió la persona: solo la copia para Gemini se modifica.
    recibido_por_el_estudiante = estudiante.get(f"/api/chat/{pid}/mensajes").json()["mensajes"][0]["contenido"]
    assert recibido_por_el_estudiante == MENSAJE_CON_DATOS
