"""Protección de datos personales antes de enviar texto a Gemini, y mensajes de coordinación en la moderación."""

from app import moderacion
from app.privacidad import anonimizar


# ---------------------------------------------------------------- anonimizar (funciones puras)
def test_cada_tipo_de_dato_se_reemplaza_por_su_marca():
    casos = [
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
    ] + [
        ("tarjeta 4111-1111-1111-1111", "[TARJETA]"),
        ("mi tarjeta 4111111111111111", "[TARJETA]"),
        ("cuenta corriente 00123456789", "[CUENTA]"),
        ("mi cuenta vista 123456789012", "[CUENTA]"),
        ("patente BBCL12", "[PATENTE]"),
        ("mi auto es BBCL-12", "[PATENTE]"),
        ("patente ab1234", "[PATENTE]"),
    ]
    fallan = [(texto, marca) for texto, marca in casos if marca not in anonimizar(texto)[0]]
    assert not fallan, fallan


def test_los_textos_sin_datos_personales_quedan_intactos():
    """Síntomas, horarios, precios, dientes y palabras que también son nombres (tomas, clara, mar, julio)."""
    sintomas = [
        "Me duele una muela desde hace 3 días",
        "soy alérgico a la penicilina",
        "tengo la encía inflamada y sangra al cepillarme",
        "¿nos vemos el martes a las 15:30 en el box 4?",
        "tomo 2 pastillas al día",
        "me llamo así por mi abuelo",
    ]
    palabras_comunes = [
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
    ]
    nombres_que_son_palabras = ["tomas pastillas dos veces al día", "una explicación clara por favor",
                                "en el mar me dolió la muela", "Paz y tranquilidad necesito", "Julio es un mes difícil"]
    numeros = [
        "el tratamiento cuesta $1.234.567", "me cobraron 150.000 pesos", "tengo cita a las 15:30", "dientes 11 12 21 22",
        "me duele desde hace 12 dias", "el martes 4 de diciembre", "tomo 500 mg de paracetamol cada 8 horas",
        "tengo 35 años", "necesito atención en Providencia", "mi mamá tiene 60 años y le faltan dientes",
    ]
    casos = sintomas + palabras_comunes + nombres_que_son_palabras + numeros
    fallan = [(texto, anonimizar(texto)[0]) for texto in casos if anonimizar(texto) != (texto, False)]
    assert not fallan, fallan


def test_solo_se_reemplaza_el_dato_y_el_resto_de_la_frase_se_conserva():
    assert anonimizar("me llamo Juan Pérez y me duele una muela")[0] == "me llamo [NOMBRE] y me duele una muela"
    assert anonimizar("mi rut es 12.345.678-5")[0] == "mi rut es [RUT]"
    resultado, _ = anonimizar("Hola, soy Juan Pérez y mi rut es 12.345.678-5, me duele la muela")
    assert "  " not in resultado and "[RUT]" in resultado and "Pérez" not in resultado
    assert anonimizar("") == ("", False)


# ---------------------------------------------------------------- coordinación de la atención
def test_los_mensajes_de_coordinacion_no_se_mandan_a_la_ia(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("MODERACION_IA", "1")
    fallan = [t for t in [
        "a que hora podriamos juntarnos",
        "¿A qué hora podríamos juntarnos para la sesión?",
        "¿Nos vemos el martes en la clínica?",
        "Hola, ¿cuándo podríamos agendar la atención?",
        "¿Te acomoda en la tarde?",
        "Puedo llegar a las 4, ¿está bien?",
    ]
              if not (moderacion.es_coordinacion_simple(t) and not moderacion.requiere_ia(t) and moderacion.moderar(t).permitido)]
    assert not fallan, fallan


def test_con_riesgo_reclamo_o_palabras_sueltas_no_se_salta_la_ia(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("MODERACION_IA", "1")
    riesgo = [
        "podemos juntarnos en mi casa de noche",
        "¿puedes venir solita a mi depa?",
        "mándame una foto y nos vemos más tarde",
        "nos vemos a tomar unos tragos después de la sesión",
    ]
    reclamos = [
        "eres un inútil, llegaste tarde otra vez",
        "no sabes nada, a qué hora piensas llegar",
        "puedo cancelar? no me sirve para nada tu horario, qué mal trabajas",
        "siempre llegas tarde a la hora que sea",
        "puedo cambiar de estudiante, no sabes lo que haces",
    ]
    palabras_sueltas = [
        "puedo cambiar de plan, gracias",
        "cuando termina todo esto ya no te hablo",
        "podemos hablar de algo más",
    ]
    fallan = [t for t in riesgo + reclamos if moderacion.es_coordinacion_simple(t) or not moderacion.requiere_ia(t)]
    fallan += [t for t in palabras_sueltas if moderacion.es_coordinacion_simple(t)]
    assert not fallan, fallan


def test_una_insinuacion_con_palabras_de_coordinacion_sigue_bloqueada_por_reglas():
    r = moderacion.moderar("ven a mi depa a tomar algo y vemos la hora")
    assert r.categoria == "acoso" and r.fuente == "reglas"


# ================================================================ RUT, correos y apellidos (lo prioritario)
def test_el_rut_y_otros_documentos_no_se_escapan_en_ningun_formato():
    escritos = [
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
    ]
    fallan = [t for t, dato in escritos if dato in anonimizar(t)[0]]
    for texto in [
        "123456785", "mi rut 12345678-5", "12.345.678", "7.654.321-6", "76543216", "12345678k", "168945728",
    ]:
        resultado = anonimizar(texto)[0]
        if "[RUT]" not in resultado or any(c.isdigit() for c in resultado):
            fallan.append(texto)
    assert not fallan, fallan


def test_los_correos_no_se_escapan_ni_escritos_a_la_antigua():
    fallan = [t for t, dato in [
        ("escríbeme a pamela.gonzalez@gmail.com", "pamela.gonzalez"),
        ("mi correo es pame_g@hotmail.cl", "pame_g"),
        ("pamela gonzalez arroba gmail punto com", "gmail"),
        ("pame (arroba) gmail.com", "gmail"),
        ("pame [at] hotmail [dot] cl", "hotmail"),
        ("pame @ gmail . com", "gmail"),
        ("pame.gonza arroba outlook punto es", "outlook"),
        ("mi mail pame@gmail", "pame@gmail"),
        ("PAMELA.G@DUOCUC.CL", "PAMELA"),
    ]
              if dato.lower() in anonimizar(t)[0].lower()]
    assert not fallan, fallan


def test_los_nombres_y_apellidos_no_se_escapan():
    """Presentados, solos, en mayúsculas, tras una pista en minúscula, y junto a direcciones, fechas y usuarios."""
    con_contexto = [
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
    ]
    solos = [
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
    ]
    tras_una_pista = [
        ("me atiende perez en la clinica", "perez"),
        ("mañana me atendio curiqueo", "curiqueo"),
        ("hable con el dr rohland", "rohland"),
        ("su apellido: krauss", "krauss"),
    ]
    casos = con_contexto + [(t, [d]) for t, d in solos + tras_una_pista]
    fallan = [(t, d) for t, datos in casos for d in datos if d.lower() in anonimizar(t)[0].lower()]
    assert not fallan, fallan


def test_ninguna_frase_del_catalogo_se_modifica():
    """Si el filtro tocara el catálogo, la búsqueda empezaría a fallar con consultas parecidas."""
    import json
    from app.busqueda_semantica import RUTA_JSON
    for procedimiento in json.loads(RUTA_JSON.read_text(encoding="utf-8")):
        for frase in procedimiento["frases"]:
            assert anonimizar(frase) == (frase, False), frase


# ================================================================ Nombres comunes, RUT con verificador y más datos sensibles


def test_el_digito_verificador_decide_si_un_numero_es_rut():
    from app.privacidad import digito_verificador
    for rut, esperado in [
        ("12345678", "5"), ("11111111", "1"), ("22222222", "2"), ("7654321", "6"), ("10000013", "K"), ("10000004", "0"),
    ]:
        assert digito_verificador(rut) == esperado, rut
    assert "[RUT]" not in anonimizar("lo anoté con el número 12345679")[0]


def test_los_telefonos_se_ocultan_en_distintos_formatos():
    fallan = []
    for texto in [
        "llámame al 912 345 678", "mi cel es 9-1234-5678", "+56 9 8765 4321", "contacto 9 12 34 56 78", "fono (2) 2345 6789",
        "telefono 32 2345678", "+1 415 555 2671", "wsp 9 1234 5678", "mi número es nueve ocho siete seis cinco cuatro tres dos uno",
    ]:
        resultado = anonimizar(texto)[0]
        if "[TELÉFONO]" not in resultado or any(c.isdigit() for c in resultado):
            fallan.append((texto, resultado))
    assert not fallan, fallan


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
