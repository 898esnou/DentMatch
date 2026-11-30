"""
Protección de datos personales antes de enviar texto a la API de Gemini.

Lo que escribe una persona (en la búsqueda o en el chat) puede traer, sin que lo note, datos que la
identifican: RUT, teléfono, correo, su nombre o su dirección. Antes de mandar el texto a un servicio
externo se reemplazan esos datos por marcas como [RUT] o [NOMBRE]. Así la IA recibe el contenido
(el síntoma, la intención del mensaje) pero no quién lo escribió.

Límites (hay que decirlo con honestidad a los usuarios):
  - Es un filtro por patrones: reduce el riesgo, no lo elimina. Un nombre que aparece sin una
    introducción ("me llamo...") o una dirección escrita de forma inusual pueden pasar.
  - Solo protege lo que sale hacia Gemini. En la base de datos de DentMatch el texto se guarda tal
    cual lo escribió la persona.

Este módulo son funciones puras (sin base de datos ni red) para poder probarlas fácilmente.
"""
import re
from typing import Tuple

# Una palabra "de nombre": empieza con letra y puede tener tildes, guion o apóstrofe.
_PALABRA = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ'\-]*"

_CORREO = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_ENLACE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b|\b\d{7,8}\s?-\s?[\dkK]\b")
# Teléfonos: +56 9 1234 5678, 9 1234 5678, 912345678, (2) 2345 6789...
_TELEFONO = re.compile(r"(?<![\w])(?:\+?56[\s\-]?)?(?:\(?\d\)?[\s\-]?)?\d{4}[\s\-]?\d{4}(?![\w])")
_USUARIO = re.compile(r"(?<![\w])@[A-Za-z0-9_.]{3,}")
_NUMERO_LARGO = re.compile(r"\b\d{7,}\b")
_NACIMIENTO = re.compile(
    r"\b(?:nac[ií] el|fecha de nacimiento(?: es)?|cumplo a[ñn]os el)\s+\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b", re.IGNORECASE
)

# "Me llamo Juan Pérez", "mi nombre es ana", "se llama Pedro": se oculta lo que sigue, sin importar mayúsculas.
_INTRO_NOMBRE = re.compile(
    r"\b(?:me llamo|mi nombre es|mi nombre completo es|me dicen|se llama|se llaman|mi apellido es)\s+",
    re.IGNORECASE,
)
_PALABRA_SUELTA = re.compile(_PALABRA)
# Palabras que cortan el nombre ("me llamo Juan y tengo dolor"): no son parte de un nombre.
_CORTAN_NOMBRE = {
    "y", "e", "o", "u", "pero", "porque", "que", "tengo", "tiene", "soy", "es", "estoy", "esta", "vivo", "vive", "necesito",
    "quiero", "busco", "me", "mi", "mis", "te", "se", "le", "la", "el", "los", "las", "un", "una", "con", "sin", "por", "para",
    "asi", "así", "tambien", "también", "desde", "hace", "tengo", "duele", "dolor", "años", "anos", "en", "al", "a",
}
_CONECTORES_NOMBRE = {"de", "del"}
# "Soy Juan": solo si la palabra siguiente empieza con mayúscula (para no tocar "soy alérgico").
_SOY_NOMBRE = re.compile(rf"\b(?P<intro>[Ss]oy)\s+(?P<nombre>[A-ZÁÉÍÓÚÑ][a-záéíóúüñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúüñ]+){{0,2}})")

# Direcciones: "vivo en Av. Los Aromos 1234", "calle Santa Rosa 45", "pasaje X #12 depto 3".
_DIRECCION = re.compile(
    rf"\b(?:vivo en|mi direcci[oó]n es|domicilio|calle|avenida|av\.?|pasaje|psje\.?|camino)\s+"
    rf"(?:{_PALABRA}\s+){{0,4}}(?:n[°º.]?\s*|#\s*)?\d{{1,5}}[A-Za-z]?(?:\s*(?:depto\.?|departamento|casa|block|oficina)\s*\w+)?",
    re.IGNORECASE,
)


def _ocultar_nombres_introducidos(texto: str) -> str:
    """Reemplaza por [NOMBRE] las palabras que siguen a "me llamo", "mi nombre es", "se llama"..."""
    salida, posicion = [], 0
    for intro in _INTRO_NOMBRE.finditer(texto):
        if intro.start() < posicion:
            continue
        fin, tomadas, cursor = intro.end(), 0, intro.end()
        while tomadas < 4:
            palabra = _PALABRA_SUELTA.match(texto, cursor)
            if not palabra:
                break
            minuscula = palabra.group().lower()
            if minuscula in _CORTAN_NOMBRE:
                break
            tomadas += 1
            fin = palabra.end()
            siguiente = re.match(r"\s+", texto[fin:])
            if not siguiente:
                break
            cursor = fin + siguiente.end()
            if minuscula in _CONECTORES_NOMBRE:
                continue
        if tomadas:
            salida.append(texto[posicion:intro.end()])
            salida.append("[NOMBRE]")
            posicion = fin
    salida.append(texto[posicion:])
    return "".join(salida)


def anonimizar(texto: str) -> Tuple[str, bool]:
    """Devuelve (texto sin datos personales, True si se ocultó algo)."""
    if not texto:
        return texto, False
    original = texto
    t = _CORREO.sub("[CORREO]", texto)
    t = _ENLACE.sub("[ENLACE]", t)
    t = _NACIMIENTO.sub("[FECHA DE NACIMIENTO]", t)
    t = _RUT.sub("[RUT]", t)
    t = _DIRECCION.sub("[DIRECCIÓN]", t)
    t = _TELEFONO.sub("[TELÉFONO]", t)
    t = _USUARIO.sub("[USUARIO]", t)
    t = _NUMERO_LARGO.sub("[NÚMERO]", t)
    t = _ocultar_nombres_introducidos(t)
    t = _SOY_NOMBRE.sub(lambda m: f"{m.group('intro')} [NOMBRE]", t)
    return t, t != original
