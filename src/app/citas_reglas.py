"""
Reglas de la atención acordada en el chat (tabla `citas`), sin base de datos ni red.

Flujo:
  1. El estudiante propone fecha, hora, lugar y una nota  -> estado "Propuesta".
  2. El paciente acepta o rechaza                         -> "Aceptada" | "Rechazada".
  3. Cancelar una atención aceptada (la misma regla para las dos partes: avisar con al menos 1 hora):
       - el estudiante con 1 hora o más                    -> "Cancelada" (se le avisa al paciente);
       - el paciente con 1 hora o más                      -> "Cancelada paciente" (sin consecuencias);
       - cualquiera con MENOS de 1 hora                    -> se cancela + inasistencia de quien canceló.
  4. Pasada la hora acordada: el estudiante marca "Realizada" o "No asistió" (el paciente no llegó); el paciente
     puede marcar "No asistió" (el estudiante no llegó). Eso crea la inasistencia de quien faltó.
  5. Quien faltó puede explicar lo ocurrido (opcional). Un administrador decide si es un strike; un strike suma
     una advertencia a su cuenta (3 en 30 días la banean), igual para pacientes y estudiantes.

Todo se calcula al momento de leer o actuar: no hay tareas programadas (Vercel no las admite en el plan gratuito).
Las horas son la hora de la pared de Chile (ver servicios.ahora_chile).
"""
from datetime import datetime, timedelta
from typing import List, Optional

MARGEN_CANCELACION_HORAS = 1     # el paciente debe cancelar con al menos esta anticipación
MAX_DIAS_ANTICIPACION = 120  # no se acuerdan atenciones a más de ~4 meses

ESTADOS_ACTIVOS = ("Propuesta", "Aceptada")
ESTADOS_CON_RESPUESTA = ("Propuesta", "Aceptada", "Realizada")   # en estos el paciente puede responder la nota


def en_margen_de_cancelacion(fecha_hora: datetime, ahora: datetime) -> bool:
    """True si ya falta menos de 1 hora (o ya pasó): cancelar ahora cuenta como cancelación tardía."""
    return ahora > fecha_hora - timedelta(hours=MARGEN_CANCELACION_HORAS)


def esta_activa(estado: str, fecha_hora: datetime, ahora: datetime) -> bool:
    """Una propuesta vigente o una atención aceptada que aún no se resolvió impide proponer otra."""
    return (estado == "Propuesta" and fecha_hora > ahora) or estado == "Aceptada"


def acciones_disponibles(estado: str, fecha_hora: datetime, rol: str, ahora: datetime, en_curso: bool) -> List[str]:
    """Qué puede hacer esta persona con la atención en este momento."""
    if not en_curso:
        return []
    futura = fecha_hora > ahora
    if estado == "Propuesta" and futura:
        return ["responder"] if rol == "paciente" else ["retirar"]
    if estado == "Aceptada":
        if futura:
            return ["cancelar"]
        # Pasada la hora: el estudiante marca cómo resultó; el paciente solo puede informar que el estudiante no llegó.
        return ["realizada", "no_asistio"] if rol == "estudiante" else ["no_asistio"]
    return []


def admite_respuesta(estado: str, fecha_hora: datetime, nota: Optional[str], ahora: datetime, puede_escribir: bool) -> bool:
    """El paciente puede responder la nota mientras la conversación siga abierta y la atención siga en pie."""
    if not (puede_escribir and (nota or "").strip() and estado in ESTADOS_CON_RESPUESTA):
        return False
    return estado != "Propuesta" or fecha_hora > ahora


def validar_fecha_propuesta(fecha_hora: datetime, ahora: datetime) -> Optional[str]:
    """Mensaje de error si la fecha propuesta no sirve; None si está bien."""
    if fecha_hora <= ahora + timedelta(hours=MARGEN_CANCELACION_HORAS):
        return "La fecha y hora deben ser al menos 1 hora más adelante."
    if fecha_hora > ahora + timedelta(days=MAX_DIAS_ANTICIPACION):
        return "La fecha está demasiado lejos: acuerda una atención de los próximos meses."
    return None


def texto_fecha(fecha_hora: datetime) -> str:
    """'03/12/2026 a las 15:30'"""
    return f"{fecha_hora:%d/%m/%Y} a las {fecha_hora:%H:%M}"


# ---------------------------------------------------------------- textos de los avisos
def aviso_respuesta_nota(paciente: str, fecha_hora: datetime) -> str:
    return f"{paciente} respondió la nota de la atención del {texto_fecha(fecha_hora)}. Revísala en Mensajes."


def aviso_respuesta_borrada(paciente: str, fecha_hora: datetime) -> str:
    return f"{paciente} borró lo que había respondido en la nota de la atención del {texto_fecha(fecha_hora)}."


def aviso_propuesta(estudiante: str, fecha_hora: datetime) -> str:
    return f"{estudiante} te propuso una atención el {texto_fecha(fecha_hora)}. Entra a Mensajes para aceptarla o rechazarla."


def aviso_respuesta(paciente: str, fecha_hora: datetime, aceptada: bool) -> str:
    resultado = "aceptó" if aceptada else "rechazó"
    return f"{paciente} {resultado} la atención del {texto_fecha(fecha_hora)}."


def aviso_estudiante_cancela(estudiante: str, fecha_hora: datetime) -> str:
    return (
        f"{estudiante} canceló la atención del {texto_fecha(fecha_hora)}. Lamentamos el inconveniente. "
        "Te sugerimos buscar a otro estudiante desde «Buscar atención»."
    )


def aviso_paciente_cancela_a_tiempo_para_paciente(fecha_hora: datetime) -> str:
    return (
        f"Cancelaste la atención del {texto_fecha(fecha_hora)}. Gracias por avisar con tiempo: así el estudiante puede "
        "atender a otra persona. Si aún necesitas el tratamiento, busca a otro estudiante y acuerda otro día."
    )


def aviso_paciente_cancela_a_tiempo_para_estudiante(paciente: str, fecha_hora: datetime) -> str:
    return (
        f"{paciente} canceló con anticipación la atención del {texto_fecha(fecha_hora)}. "
        "Ya puedes aceptar a otros pacientes en ese horario."
    )


def aviso_estudiante_cancela_a_tiempo_para_estudiante(fecha_hora: datetime) -> str:
    return (
        f"Cancelaste la atención del {texto_fecha(fecha_hora)}. Gracias por avisar con tiempo: así el paciente puede "
        "buscar a otro estudiante."
    )


def aviso_inasistencia_para_el_responsable(fecha_hora: datetime, tipo: str, rol: str) -> str:
    """Para quien canceló con menos de 1 hora o no llegó. `rol`: 'paciente' o 'estudiante'."""
    que = (
        "Cancelaste con menos de 1 hora de anticipación la atención" if tipo == "cancelacion_tardia" else "No asististe a la atención"
    )
    perjuicio = (
        "el estudiante pierde la oportunidad de atender a otro paciente"
        if rol == "paciente"
        else "el paciente pierde su tiempo y la oportunidad de atenderse con otro estudiante"
    )
    return (
        f"{que} del {texto_fecha(fecha_hora)}. Es una mala práctica: {perjuicio}, y un administrador podría sancionarte. "
        "Si quieres, cuéntanos qué ocurrió en el chat; es opcional. Recuerda presentarte a lo que acuerdas o cancelar "
        "con al menos 1 hora de anticipación."
    )


def aviso_inasistencia_para_la_otra_parte(responsable: str, fecha_hora: datetime, tipo: str, rol_responsable: str) -> str:
    """Para quien esperaba. `responsable` es el nombre de quien canceló tarde o no llegó."""
    que = "canceló con menos de 1 hora de anticipación" if tipo == "cancelacion_tardia" else "no asistió a"
    texto = f"Registramos que {responsable} {que} la atención del {texto_fecha(fecha_hora)}. "
    if rol_responsable == "estudiante":
        return (
            texto + "Lamentamos el inconveniente. Te sugerimos buscar a otro estudiante desde «Buscar atención». "
            "Un administrador lo revisará y decidirá."
        )
    return texto + "Un administrador la revisará y decidirá."
