"""
Puntaje de coincidencia entre un paciente y un estudiante (Historia 003 del backlog).

Combina tres variables, cada una entre 0 y 1, en este orden de importancia:
  1. procedimiento (55 %): si el estudiante necesita pacientes del tratamiento que se busca. Si no
     coincide, el puntaje baja a menos de la mitad aunque lo demás calce. En la búsqueda con IA, una
     coincidencia "alta" cuenta completa (1,0); una más débil, entre 0,7 y 1,0 (ver puntaje_procedimiento).
  2. disponibilidad (25 %): qué parte de los días y turnos del paciente cubre el estudiante.
  3. ubicación (20 %): 1 si atiende en la comuna del paciente y menos mientras más comunas los separan
     (vecina 0,6; a dos comunas 0,3; más lejos 0; ver app/comunas.py).

Cómo se llega a 100: el tratamiento coincide (con coincidencia alta en la búsqueda), el estudiante cubre
todos los días y turnos del paciente y atiende en su misma comuna. Con todo eso en orden pero otra comuna
queda entre 80 y 92; con otro horario, entre 75 y 90; con otro tratamiento, bajo 45.

Cuando falta un dato (comuna "Por definir", disponibilidad vacía) esa variable cuenta como casi neutra (0,8),
para no dejar al final de la lista a quien simplemente no ha completado su perfil.

Todo son funciones puras (sin base de datos ni API) para poder probarlas fácilmente.
"""
import re
from typing import List, Optional, Set, Tuple

from app.comunas import saltos_entre
from app.texto import normalizar

PESO_PROCEDIMIENTO = 0.55
PESO_DISPONIBILIDAD = 0.25
PESO_UBICACION = 0.20
NEUTRO = 0.8
# Puntaje de ubicación según cuántas comunas separan al paciente del estudiante (más lejos que eso: 0).
PUNTAJE_POR_SALTOS = {0: 1.0, 1: 0.6, 2: 0.3}
PUNTAJE_MINIMO_UBICACION = 0.0
PUNTAJE_CERCANA = 0.3   # desde este puntaje (hasta dos comunas de distancia) se considera una comuna cercana
# Búsqueda con IA: desde esta similitud la coincidencia cuenta completa; por debajo (hasta el umbral
# de la búsqueda) cuenta entre PROCEDIMIENTO_MINIMO y 1.
SIMILITUD_PLENA = 0.82   # igual a NIVEL_ALTO de busqueda_semantica.py ("alta")
PROCEDIMIENTO_MINIMO = 0.7
POR_PAGINA = 10

DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
_TURNOS = {
    "manana": ("manana", "am", "a.m"),
    "tarde": ("tarde", "pm", "p.m"),
    "noche": ("noche",),
}
# Franjas del día para convertir "de 9 a 13" en turnos. De 12 a 13 es la hora de almuerzo: no cuenta para mañana ni para tarde.
_FRANJAS = {"manana": (6, 12), "tarde": (13, 20), "noche": (20, 24)}
_NOMBRE_TURNO = {"manana": "la mañana", "tarde": "la tarde", "noche": "la noche"}
# Desde este puntaje la disponibilidad "coincide"; por debajo solo coincide en parte (y se explica por qué).
UMBRAL_DISPONIBILIDAD_COINCIDE = 0.75
_HORA = r"(\d{1,2})(?::(\d{2}))?"
_MARCA = r"(?:\s*(a\.?m\.?|p\.?m\.?|hrs?\.?|h)(?![a-z]))?"
# "de 9 a 13", "desde las 9 AM hasta las 13 PM", "14:00 - 18:00", "entre las 15 y las 19"
_RANGO_HORAS = re.compile(
    rf"(?<![\d:])(?:(?:desde|de|entre)\s+)?(?:las\s+)?{_HORA}{_MARCA}\s*(?:a|hasta|y|-)\s*(?:las\s+)?{_HORA}{_MARCA}(?![\d:])"
)
_COMUNA_SIN_DATO = {"", "por definir", "sin especificar", "sin definir"}
_CUALQUIERA = ("cualquier dia", "todos los dias", "cualquier horario", "flexible", "toda la semana", "siempre")


# ------------------------------------------------------------------ ubicación
def puntaje_ubicacion(comuna_paciente: Optional[str], comuna_estudiante: Optional[str]) -> Optional[float]:
    """1.0 misma comuna, 0.6 vecina, 0.3 a dos comunas, 0 más lejos; None si falta algún dato."""
    a, b = normalizar(comuna_paciente), normalizar(comuna_estudiante)
    if a in _COMUNA_SIN_DATO or b in _COMUNA_SIN_DATO:
        return None
    saltos = saltos_entre(a, b)
    if saltos is None:          # muy lejos o comuna que no está en la tabla
        return PUNTAJE_MINIMO_UBICACION
    return PUNTAJE_POR_SALTOS.get(saltos, PUNTAJE_MINIMO_UBICACION)


# ------------------------------------------------------------------ disponibilidad
def interpretar_disponibilidad(texto: Optional[str]) -> Tuple[Set[str], Set[str]]:
    """Extrae (días, turnos) de un texto libre como "lunes a viernes por la tarde".

    Entiende rangos ("lunes a miércoles"), "fines de semana" y frases como "cualquier día".
    """
    t = normalizar(texto)
    if not t:
        return set(), set()

    dias: Set[str] = set()
    turnos: Set[str] = set()

    # Las horas explícitas mandan: "9 AM hasta las 13 PM" es mañana (no tarde por el "PM" mal escrito).
    # Se sacan del texto para que sus "am"/"pm" no se cuenten otra vez como palabras sueltas.
    t, turnos_por_horas = _turnos_por_horas(t)
    turnos.update(turnos_por_horas)

    if any(frase in t for frase in _CUALQUIERA):
        dias.update(DIAS)
        turnos.update(_TURNOS)

    for inicio, fin in re.findall(r"(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\s+(?:a|hasta|al)\s+(lunes|martes|miercoles|jueves|viernes|sabado|domingo)", t):
        i, f = DIAS.index(inicio), DIAS.index(fin)
        recorrido = range(i, f + 1) if i <= f else list(range(i, 7)) + list(range(0, f + 1))
        dias.update(DIAS[k] for k in recorrido)

    for dia in DIAS:
        if re.search(rf"\b{dia}s?\b", t):
            dias.add(dia)
    if "fin de semana" in t or "fines de semana" in t:
        dias.update(("sabado", "domingo"))

    for turno, palabras in _TURNOS.items():
        if any(re.search(rf"\b{re.escape(p)}\b", t) for p in palabras):
            turnos.add(turno)
    return dias, turnos


def _a_24_horas(hora: int, marca: Optional[str]) -> int:
    """9 + 'pm' -> 21; 12 + 'am' -> 0; 13 + 'pm' -> 13 (una hora mayor a 12 ya está en formato de 24 horas)."""
    letra = (marca or "")[:1]
    if hora > 12:
        return hora
    if letra == "p" and hora < 12:
        return hora + 12
    if letra == "a" and hora == 12:
        return 0
    return hora


def _turnos_por_horas(texto: str) -> Tuple[str, Set[str]]:
    """(texto sin los rangos de horas, turnos que esos rangos cubren). Un turno cuenta si el rango lo toca
    al menos 2 horas (o la mitad del rango, si es más corto)."""
    turnos: Set[str] = set()

    def convertir(m):
        h1, _, marca1, h2, _, marca2 = m.groups()
        ini, fin = int(h1), int(h2)
        if ini > 23 or fin > 24:
            return m.group(0)                      # no son horas ("2 a 30"): se deja tal cual
        fin24 = _a_24_horas(fin, marca2)
        ini24 = _a_24_horas(ini, marca1)
        if marca1 is None and marca2 is not None:  # "de 2 a 6 pm": el pm también vale para el 2
            candidato = _a_24_horas(ini, marca2)
            if candidato <= fin24:
                ini24 = candidato
        if fin24 <= ini24:
            return m.group(0)
        duracion = fin24 - ini24
        for nombre, (desde, hasta) in _FRANJAS.items():
            solape = min(fin24, hasta) - max(ini24, desde)
            if solape >= min(2, duracion / 2):
                turnos.add(nombre)
        return " "

    return _RANGO_HORAS.sub(convertir, texto), turnos


def _texto_dias(dias: Set[str]) -> str:
    """{'lunes','martes','miercoles'} -> 'lunes a miércoles'; si no son seguidos, los lista."""
    nombres = {"miercoles": "miércoles", "sabado": "sábado"}
    ordenados = [d for d in DIAS if d in dias]
    if not ordenados:
        return ""
    posiciones = [DIAS.index(d) for d in ordenados]
    if len(ordenados) >= 3 and posiciones == list(range(posiciones[0], posiciones[-1] + 1)):
        return f"{nombres.get(ordenados[0], ordenados[0])} a {nombres.get(ordenados[-1], ordenados[-1])}"
    escritos = [nombres.get(d, d) for d in ordenados]
    return escritos[0] if len(escritos) == 1 else ", ".join(escritos[:-1]) + " y " + escritos[-1]


def _texto_turnos(turnos: Set[str]) -> str:
    return " y ".join(_NOMBRE_TURNO[t] for t in ("manana", "tarde", "noche") if t in turnos)


def explicar_desajuste_disponibilidad(texto_paciente: Optional[str], texto_estudiante: Optional[str]) -> Optional[str]:
    """
    Por qué la disponibilidad NO coincide, en una frase corta. None si coincide (o si falta algún dato).
    Solo explica lo que se pudo leer de los dos textos: los días, el turno, o ambos.
    """
    puntaje = puntaje_disponibilidad(texto_paciente, texto_estudiante)
    if puntaje is None or puntaje >= UMBRAL_DISPONIBILIDAD_COINCIDE:
        return None
    dias_p, turnos_p = interpretar_disponibilidad(texto_paciente)
    dias_e, turnos_e = interpretar_disponibilidad(texto_estudiante)
    dias_chocan = bool(dias_p and dias_e and not (dias_p & dias_e))
    turnos_chocan = bool(turnos_p and turnos_e and not (turnos_p & turnos_e))
    if dias_chocan and turnos_chocan:
        return "Sus días y su horario no coinciden con los tuyos"
    if turnos_chocan:
        return f"Atiende en {_texto_turnos(turnos_e)}; tú indicaste {_texto_turnos(turnos_p)}"
    if dias_chocan:
        return f"Atiende {_texto_dias(dias_e)}; tú indicaste {_texto_dias(dias_p)}"
    return "Su disponibilidad coincide solo en parte con la tuya"


def puntaje_disponibilidad(texto_paciente: Optional[str], texto_estudiante: Optional[str]) -> Optional[float]:
    """Parte de los días y turnos del paciente que el estudiante también cubre (0 a 1).

    Devuelve None si no hay información comparable (alguno de los dos no dijo nada).
    """
    dias_p, turnos_p = interpretar_disponibilidad(texto_paciente)
    dias_e, turnos_e = interpretar_disponibilidad(texto_estudiante)

    componentes: List[float] = []
    if dias_p and dias_e:
        componentes.append(len(dias_p & dias_e) / len(dias_p))
    if turnos_p and turnos_e:
        componentes.append(len(turnos_p & turnos_e) / len(turnos_p))
    return sum(componentes) / len(componentes) if componentes else None


# ------------------------------------------------------------------ procedimiento
def puntaje_procedimiento(similitud: float, umbral: float, plena: float = SIMILITUD_PLENA) -> float:
    """
    Qué parte del peso del procedimiento se lleva un estudiante en la búsqueda con IA (0 a 1).
    Por debajo del umbral la consulta no se parece (0). Desde `plena` (coincidencia "alta") cuenta completa;
    en medio sube de PROCEDIMIENTO_MINIMO a 1. Así una coincidencia alta puede llegar al 100 % del puntaje.
    """
    if similitud < umbral:
        return 0.0
    if similitud >= plena:
        return 1.0
    return PROCEDIMIENTO_MINIMO + (1.0 - PROCEDIMIENTO_MINIMO) * (similitud - umbral) / (plena - umbral)


# ------------------------------------------------------------------ puntaje final
def calcular_puntaje(
    procedimiento: float, ubicacion: Optional[float], disponibilidad: Optional[float]
) -> int:
    """
    Puntaje de coincidencia de 0 a 100: procedimiento 55 %, disponibilidad 25 %, ubicación 20 %.
    Los datos que faltan (None) cuentan como casi neutros (NEUTRO).
    """
    u = NEUTRO if ubicacion is None else ubicacion
    d = NEUTRO if disponibilidad is None else disponibilidad
    total = PESO_PROCEDIMIENTO * procedimiento + PESO_UBICACION * u + PESO_DISPONIBILIDAD * d
    return round(100 * total)


def motivos_de_coincidencia(
    nombre_area: Optional[str], ubicacion: Optional[float], disponibilidad: Optional[float]
) -> List[str]:
    """Frases cortas que explican el puntaje (solo lo que suma a favor del estudiante)."""
    motivos: List[str] = []
    if nombre_area:
        motivos.append(f"Necesita pacientes de {nombre_area}")
    if ubicacion == 1.0:
        motivos.append("Atiende en tu comuna")
    elif ubicacion is not None and ubicacion >= PUNTAJE_CERCANA:
        motivos.append("Atiende en una comuna cercana")
    if disponibilidad is not None and disponibilidad >= UMBRAL_DISPONIBILIDAD_COINCIDE:
        motivos.append("Su disponibilidad coincide con la tuya")
    return motivos


# ------------------------------------------------------------------ paginación
def paginar(elementos: list, pagina: int, por_pagina: int = POR_PAGINA) -> Tuple[list, int]:
    """Devuelve (elementos de la página, total de páginas). Páginas desde 1."""
    total_paginas = max(1, -(-len(elementos) // por_pagina))  # división hacia arriba
    pagina = min(max(pagina, 1), total_paginas)
    inicio = (pagina - 1) * por_pagina
    return elementos[inicio : inicio + por_pagina], total_paginas
