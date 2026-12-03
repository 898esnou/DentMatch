"""
Protección de datos personales antes de enviar texto a la API de Gemini.

Lo que escribe una persona (en la búsqueda o en el chat) puede traer, sin que lo note, datos que la
identifican: RUT, teléfono, correo, su nombre y apellidos o su dirección. Antes de mandar el texto a un
servicio externo se reemplazan esos datos por marcas como [RUT], [CORREO] o [APELLIDO]. Así la IA recibe el
contenido (el síntoma, la intención del mensaje) pero no quién lo escribió.

Prioridad de lo que se oculta:
  1. RUT y otros documentos, y correos (también escritos "a la antigua": "pamela arroba gmail punto com").
  2. Apellidos y nombres de personas (con listas de nombres comunes en Chile, ver nombres.py).
  3. Teléfonos (también escritos con palabras), tarjetas, cuentas, patentes, direcciones, redes sociales, fechas
     completas y enlaces.

Límites (hay que decirlo con honestidad a los usuarios):
  - Es un filtro por patrones y listas: reduce el riesgo, no lo elimina. Un apellido poco común, un nombre sin
    contexto o una dirección escrita de forma inusual pueden pasar.
  - Combinar datos sueltos (una enfermedad poco frecuente, un lugar de trabajo, una fecha) puede identificar a
    alguien aunque cada dato por separado parezca inocente; eso no se puede detectar con un filtro.
  - Solo protege lo que sale hacia Gemini. En la base de datos de DentMatch el texto se guarda tal cual lo
    escribió la persona.

Este módulo son funciones puras (sin base de datos ni red) para poder probarlas fácilmente.
"""
import re
from typing import List, Tuple

from app.nombres import ANTES_DE_APELLIDO, APELLIDOS, CONTEXTO_NOMBRE, NOMBRES, NOMBRES_SEGUROS, TITULOS
from app.texto import quitar_tildes

# Una palabra "de nombre": empieza con letra y puede tener tildes, guion o apóstrofe.
_PALABRA = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ'\-]*"
_MESES = r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)"

# ---------------------------------------------------------------- correos
_PROVEEDORES = r"(?:gmail|hotmail|outlook|yahoo|icloud|live|protonmail|duocuc|uc)"
_AT = r"(?:@|\(\s*at\s*\)|\[\s*at\s*\]|\{\s*at\s*\}|\(\s*arroba\s*\)|\barroba\b)"
_PUNTO = r"(?:\.|\(\s*dot\s*\)|\[\s*dot\s*\]|\(\s*punto\s*\)|\bpunto\b)"
_LOCAL = rf"[\w+\-]+(?:\s*{_PUNTO}\s*[\w+\-]+)*"
_CORREO = re.compile(
    rf"{_LOCAL}\s*{_AT}\s*[\w\-]+(?:\s*{_PUNTO}\s*[\w\-]+)+"          # con dominio completo: gmail.com, gmail punto com
    rf"|{_LOCAL}\s*{_AT}\s*{_PROVEEDORES}\b",                           # solo el proveedor: pame@gmail
    re.IGNORECASE,
)
_ENLACE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)

# ---------------------------------------------------------------- documentos
_RUT = re.compile(
    r"(?<![\w.])\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b"          # 12.345.678-5, 12345678-5, 12.345.678 - 5
    r"|(?<![\w.])\d{1,2}[ .]\d{3}[ .]\d{3}\s*-?\s*[\dkK]\b"       # 12 345 678 5, 12.345.678 5
    r"|(?<![\w.])\d{7,8}\s?-\s?[\dkK]\b"
)
# "rut 12345678 5", "run: 12.345.678", "cédula 123456785": se oculta lo que sigue a la palabra
_RUT_CON_ETIQUETA = re.compile(
    r"\b(?P<et>rut|run|c[eé]dula(?: de identidad)?|carnet(?: de identidad)?)\b(?P<sep>[\s:.\-]{0,6})(?P<num>[\d.\-\s]{6,14}[kK]?)",
    re.IGNORECASE,
)
# RUT con puntos pero sin dígito verificador ("12.345.678"). No se toma como RUT si parece dinero ("$1.234.567").
_RUT_SIN_DV = re.compile(r"(?<![\w.$])(?<!\$ )[1-9]\d\.\d{3}\.\d{3}(?![\w.,]|\s?(?:pesos|clp))", re.IGNORECASE)
# RUT escrito todo junto ("123456785", "12345678k"): se oculta si el último dígito es el verificador correcto o es una K.
_RUT_PEGADO = re.compile(r"(?<![\w.])(\d{7,8})([\dkK])(?![\w])")


def digito_verificador(cuerpo: str) -> str:
    """Dígito verificador de un RUT chileno (módulo 11): "12345678" -> "5"."""
    suma, factor = 0, 2
    for digito in reversed(cuerpo):
        suma += int(digito) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - suma % 11
    return "0" if resto == 11 else "K" if resto == 10 else str(resto)


def _rut_pegado(m) -> str:
    verificador = m.group(2).upper()
    # Terminado en K casi nunca es otra cosa que un RUT (aunque el verificador esté mal escrito).
    return "[RUT]" if verificador == "K" or digito_verificador(m.group(1)) == verificador else m.group(0)


_DOCUMENTO_EXTRANJERO = re.compile(r"(?<![\w])[A-Za-z]{1,2}\d{6,9}(?![\w])")        # pasaportes: AB123456
_NUMERO_LARGO = re.compile(r"\b\d{7,}\b")

# ---------------------------------------------------------------- finanzas y vehículos
_TARJETA = re.compile(r"(?<![\w.])(?:\d[ \-]?){12,18}\d(?![\w])")        # 13 a 19 dígitos: se confirma con Luhn
_CUENTA = re.compile(
    r"\b(?P<et>n[uú]mero de cuenta|n[°º]? de cuenta|cuenta(?: rut| vista| corriente| de ahorro| de ahorros)?|cta\.?(?: ?cte\.?)?)\b"
    r"(?P<sep>[\s:.\-]{0,6})(?P<num>\d[\d\s.\-]{5,20}\d)",
    re.IGNORECASE,
)
# Patentes chilenas: BBCL12 / BBCL-12 (actual, solo mayúsculas) y AB1234 (antigua); con la palabra "patente" vale cualquier caso.
_PATENTE = re.compile(
    r"(?<![\w])(?:[BCDFGHJKLPRSTVWXYZ]{4}[\s\-]?\d{2}|[A-Z]{2}[\s\-]?\d{4})(?![\w])"
    r"|\bpatente\b[\s:.\-]{0,4}[A-Za-z]{2,4}[\s\-]?\d{2,4}\b",
    re.IGNORECASE,
)


def _cumple_luhn(digitos: str) -> bool:
    suma = 0
    for i, c in enumerate(reversed(digitos)):
        d = int(c)
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        suma += d
    return suma % 10 == 0


def _tarjeta(m) -> str:
    solo = re.sub(r"\D", "", m.group())
    return "[TARJETA]" if 13 <= len(solo) <= 19 and _cumple_luhn(solo) else m.group()


def tiene_datos_bancarios(texto: str) -> bool:
    """True si el texto trae un número de tarjeta o de cuenta bancaria (incluida la "cuenta RUT")."""
    return bool(_CUENTA.search(texto)) or any(_tarjeta(m) == "[TARJETA]" for m in _TARJETA.finditer(texto))


def _patente(m) -> str:
    texto = m.group()
    if texto.lower().startswith("patente"):
        return "patente [PATENTE]"
    return "[PATENTE]" if texto.upper() == texto else texto    # sin la palabra "patente" solo cuenta si va en mayúsculas

# ---------------------------------------------------------------- contacto
# Teléfonos: +56 9 1234 5678, 9 1234 5678, 912345678, (2) 2345 6789...
_TELEFONO = re.compile(r"(?<![\w])(?:\+?56[\s\-]?)?(?:\(?\d\)?[\s\-]?)?\d{4}[\s\-]?\d{4}(?![\w])")
# Más formas de escribir un teléfono: separadores entre cualquier dígito, fijos con código de área, internacionales
# y "teléfono: 9 8765 4321" con etiqueta. Un celular chileno son 9 dígitos que empiezan con 9.
_TELEFONO_MOVIL = re.compile(r"(?<![\w])(?:\+?\s?56[\s\-.]?)?9(?:[\s\-.]?\d){8}(?![\w])")
_TELEFONO_FIJO = re.compile(
    r"(?<![\w])(?:\+?\s?56[\s\-.]?)?\(?(?:2\)?(?:[\s\-.]?\d){8}|(?:3[2-5]|4[1-5]|5[1-8]|6[1-5]|7[1-5])\)?(?:[\s\-.]?\d){7})(?![\w])"
)
_TELEFONO_INTERNACIONAL = re.compile(r"(?<![\w])\+\d{1,3}(?:[\s\-.]?\d){8,11}(?![\w])")
_TELEFONO_CON_ETIQUETA = re.compile(
    r"\b(?P<et>tel[eé]fono|tel|fono|celular|cel|whatsapp|wsp|wasap|contacto|n[uú]mero)\b(?P<sep>[\s:.\-]{0,6})(?P<num>\+?\(?\d[\d\s.\-()]{5,18}\d)",
    re.IGNORECASE,
)
_NUMEROS_EN_PALABRAS = re.compile(
    r"(?:\b(?:cero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\b[\s,.\-]*){7,}", re.IGNORECASE
)


def _telefono_con_etiqueta(m) -> str:
    return f"{m.group('et')}{m.group('sep')}[TELÉFONO]" if len(re.sub(r"\D", "", m.group("num"))) >= 7 else m.group(0)


_USUARIO = re.compile(r"(?<![\w])@[A-Za-z0-9_.]{3,}")
# "ig: pame_gonza", "instagram pame_gonza", "facebook es pame.gonza": se oculta el nombre de usuario
_RED_SOCIAL = re.compile(
    r"\b(?P<red>instagram|insta|ig|facebook|face|fb|tiktok|twitter|telegram)\b(?P<sep>\s*(?:es|:|=|-)?\s*)@?(?P<usuario>[A-Za-z0-9_.]{3,})",
    re.IGNORECASE,
)

# ---------------------------------------------------------------- fechas y direcciones
_FECHA_COMPLETA = re.compile(
    rf"\b\d{{1,2}}\s+de\s+{_MESES}(?:\s+(?:de|del)\s+\d{{4}})\b|\b\d{{1,2}}[/\-.]\d{{1,2}}[/\-.]\d{{4}}\b",
    re.IGNORECASE,
)
# Direcciones: "vivo en Av. Los Aromos 1234", "calle Santa Rosa 45", "pasaje X #12 depto 3".
_DIRECCION = re.compile(
    rf"\b(?:vivo en|mi direcci[oó]n es|domicilio|calle|avenida|av\.?|pasaje|psje\.?|camino)\s+"
    rf"(?:{_PALABRA}\s+){{0,4}}(?:n[°º.]?\s*|#\s*)?\d{{1,5}}[A-Za-z]?(?:\s*(?:depto\.?|departamento|casa|block|oficina)\s*\w+)?",
    re.IGNORECASE,
)
# "Villa Los Jardines", "población Santa Rosa": el nombre de un conjunto de viviendas ubica a la persona
_CONJUNTO = re.compile(
    r"\b(?i:villa|poblaci[oó]n|condominio|residencial)\s+(?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ]*\s*){1,3}"
)

# ---------------------------------------------------------------- nombres introducidos
# "Me llamo Juan Pérez", "mi nombre es ana", "se llama Pedro": se oculta lo que sigue, sin importar mayúsculas.
_INTRO_NOMBRE = re.compile(
    r"\b(?:me llamo|mi nombre es|mi nombre completo es|mi nombre|nombre completo|nombres?|apellidos?|me dicen|se llama|se llaman"
    r"|mi apellido es|atte|att|atentamente)\b[\s:.,\-]+",
    re.IGNORECASE,
)
_PALABRA_SUELTA = re.compile(_PALABRA)
# Palabras que cortan el nombre ("me llamo Juan y tengo dolor"): no son parte de un nombre.
_CORTAN_NOMBRE = {
    "y", "e", "o", "u", "pero", "porque", "que", "tengo", "tiene", "soy", "es", "estoy", "esta", "vivo", "vive", "necesito",
    "quiero", "busco", "me", "mi", "mis", "te", "se", "le", "la", "el", "los", "las", "un", "una", "con", "sin", "por", "para",
    "asi", "así", "tambien", "también", "desde", "hace", "duele", "dolor", "años", "anos", "en", "al", "a", "del", "de",
}
_CONECTORES_NOMBRE = {"de", "del"}
# "Soy Juan": solo si la palabra siguiente empieza con mayúscula (para no tocar "soy alérgico").
_SOY_NOMBRE = re.compile(rf"\b(?P<intro>[Ss]oy)\s+(?P<nombre>[A-ZÁÉÍÓÚÑ][a-záéíóúüñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúüñ]+){{0,2}})")

# ---------------------------------------------------------------- nombres y apellidos de las listas
_TOKEN = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
_SOLO_ESPACIOS = re.compile(r"^[ ]{1,2}$")
_ESPACIOS_O_PUNTO = re.compile(r"^\.?[ ]{1,2}$")
_ESPACIOS_O_COMA = re.compile(r"^,?[ ]{1,2}$")
_ESPACIOS_O_SIGNO = re.compile(r"^[.:,]?[ ]{1,2}$")
# Palabras comunes que, aunque vayan con mayúscula (inicio de frase), no son parte de un nombre.
_NO_NOMBRE = {
    "el", "la", "los", "las", "un", "una", "de", "del", "y", "o", "en", "con", "por", "para", "que", "me", "mi", "tengo",
    "hola", "buenas", "buenos", "gracias", "necesito", "quiero", "tiene", "estoy", "soy", "es", "no", "si", "se",
}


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


def _ocultar_nombres_conocidos(texto: str) -> str:
    """
    Oculta apellidos y nombres de personas usando las listas de nombres.py, sin tocar palabras comunes:
      - un apellido de la lista con mayúscula ("Pérez", "GONZÁLEZ") siempre;
      - un nombre de pila sin otro significado ("Benjamín", "felipe", "Camila") siempre, con o sin mayúscula;
      - un nombre que también es una palabra común ("Rosa", "Clara", "Tomás") solo si hay una señal: va junto a un
        apellido ("Rosa Muñoz"), tras una palabra que anuncia a alguien ("mi hijo", "la señora", "doña") o forma
        una cadena con mayúsculas;
      - lo que va con mayúscula justo después de un título ("doctor Fernández", "Dra. Valenzuela").
    """
    tokens: List[dict] = []
    for m in _TOKEN.finditer(texto):
        palabra = m.group()
        if m.start() > 0 and texto[m.start() - 1] == "[" and texto[m.end():m.end() + 1] == "]":
            continue    # una marca ya puesta ("[RUT]", "[NOMBRE]"): no se vuelve a tocar
        tokens.append({
            "ini": m.start(), "fin": m.end(), "texto": palabra, "norma": quitar_tildes(palabra.lower()),
            "mayus": palabra[0].isupper(),
        })
    reemplazos = {}   # índice del token -> marca

    def entre(i: int, j: int) -> str:
        return texto[tokens[i]["fin"]:tokens[j]["ini"]]

    for i, t in enumerate(tokens):
        norma = t["norma"]
        sig = tokens[i + 1] if i + 1 < len(tokens) else None
        ant = tokens[i - 1] if i > 0 else None

        # apellido de la lista en minúscula tras "me atiende", "dr", "apellido"...
        if norma in ANTES_DE_APELLIDO and sig is not None and sig["norma"] in APELLIDOS and _ESPACIOS_O_SIGNO.match(entre(i, i + 1)):
            reemplazos[i + 1] = "[APELLIDO]"

        # título + nombre con mayúscula
        if norma in TITULOS and sig is not None and sig["mayus"] and sig["norma"] not in _NO_NOMBRE:
            if _ESPACIOS_O_PUNTO.match(entre(i, i + 1)):
                reemplazos[i + 1] = "[NOMBRE]"
                sig2 = tokens[i + 2] if i + 2 < len(tokens) else None
                if sig2 is not None and sig2["mayus"] and sig2["norma"] not in _NO_NOMBRE and _SOLO_ESPACIOS.match(entre(i + 1, i + 2)):
                    reemplazos[i + 2] = "[APELLIDO]"
            continue

        # apellido de la lista con mayúscula
        if t["mayus"] and norma in APELLIDOS:
            reemplazos[i] = "[APELLIDO]"

        # nombre de pila con señal
        if norma in NOMBRES:
            junto_a_apellido = sig is not None and sig["norma"] in APELLIDOS and _SOLO_ESPACIOS.match(entre(i, i + 1))
            tras_aviso = (
                t["mayus"] and ant is not None and ant["norma"] in CONTEXTO_NOMBRE
                and (_SOLO_ESPACIOS.match(entre(i - 1, i)) or _ESPACIOS_O_COMA.match(entre(i - 1, i)))
            )
            cadena = (
                t["mayus"] and sig is not None and sig["mayus"] and sig["norma"] not in _NO_NOMBRE
                and _SOLO_ESPACIOS.match(entre(i, i + 1))
                and (sig["norma"] in NOMBRES or sig["norma"] in APELLIDOS or len(sig["texto"]) > 2)
            )
            sola = norma in NOMBRES_SEGUROS     # "benjamin", "Felipe": un nombre sin otro significado se oculta donde aparezca
            if junto_a_apellido or tras_aviso or cadena or sola:
                reemplazos[i] = "[NOMBRE]"
                if junto_a_apellido and not sig["mayus"]:
                    reemplazos[i + 1] = "[APELLIDO]"     # "juan perez" todo en minúsculas
                elif cadena and sig is not None and i + 1 not in reemplazos:
                    reemplazos[i + 1] = "[APELLIDO]" if sig["norma"] not in NOMBRES else "[NOMBRE]"

    if not reemplazos:
        return texto
    pedazos, cursor = [], 0
    for i in sorted(reemplazos):
        t = tokens[i]
        pedazos.append(texto[cursor:t["ini"]])
        pedazos.append(reemplazos[i])
        cursor = t["fin"]
    pedazos.append(texto[cursor:])
    return "".join(pedazos)


def anonimizar(texto: str) -> Tuple[str, bool]:
    """Devuelve (texto sin datos personales, True si se ocultó algo)."""
    if not texto:
        return texto, False
    original = texto
    t = _CORREO.sub("[CORREO]", texto)
    t = _ENLACE.sub("[ENLACE]", t)
    t = _FECHA_COMPLETA.sub("[FECHA]", t)
    t = _RUT.sub("[RUT]", t)
    t = _RUT_CON_ETIQUETA.sub(lambda m: f"{m.group('et')}{m.group('sep')}[RUT]", t)
    t = _RUT_SIN_DV.sub("[RUT]", t)
    t = _TARJETA.sub(_tarjeta, t)
    t = _CUENTA.sub(lambda m: f"{m.group('et')}{m.group('sep')}[CUENTA]", t)
    t = _RUT_PEGADO.sub(_rut_pegado, t)
    t = _PATENTE.sub(_patente, t)
    t = _DOCUMENTO_EXTRANJERO.sub("[DOCUMENTO]", t)
    t = _DIRECCION.sub("[DIRECCIÓN]", t)
    t = _CONJUNTO.sub("[DIRECCIÓN] ", t)
    t = _TELEFONO_CON_ETIQUETA.sub(_telefono_con_etiqueta, t)
    t = _TELEFONO_INTERNACIONAL.sub("[TELÉFONO]", t)
    t = _TELEFONO_MOVIL.sub("[TELÉFONO]", t)
    t = _TELEFONO_FIJO.sub("[TELÉFONO]", t)
    t = _NUMEROS_EN_PALABRAS.sub("[TELÉFONO] ", t)
    t = _TELEFONO.sub("[TELÉFONO]", t)
    t = _RED_SOCIAL.sub(lambda m: _ocultar_red(m), t)
    t = _USUARIO.sub("[USUARIO]", t)
    t = _NUMERO_LARGO.sub("[NÚMERO]", t)
    t = _ocultar_nombres_introducidos(t)
    t = _SOY_NOMBRE.sub(lambda m: f"{m.group('intro')} [NOMBRE]", t)
    t = _ocultar_nombres_conocidos(t)
    t = re.sub(r"[ ]{2,}", " ", t) if t != original else t
    return t, t != original


def _ocultar_red(m) -> str:
    """Oculta el usuario solo si parece uno ("ig: pame_gonza", "@pame"); "facebook es lento" no se toca."""
    usuario = m.group("usuario")
    sep = m.group("sep") or ""
    parece_usuario = ":" in sep or "=" in sep or "@" in m.group(0) or any(c in usuario for c in "_.0123456789")
    return f"{m.group('red')}{sep}[USUARIO]" if parece_usuario else m.group(0)
