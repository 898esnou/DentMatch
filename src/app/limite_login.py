"""
Límite de intentos de inicio de sesión: a la tercera contraseña errónea seguida, ese correo debe esperar 30 segundos.

- Se cuenta por correo, exista o no la cuenta (así no revela cuáles están registrados).
- Durante la espera no se revisa la contraseña, ni siquiera la correcta.
- Iniciar sesión bien, terminar la espera o pasar 15 minutos sin errores reinicia la cuenta.
- La fila se bloquea mientras se revisa (FOR UPDATE en PostgreSQL): varios intentos simultáneos hacen fila y no se
  saltan el límite.
"""
import math
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.servicios import ahora

MAX_INTENTOS = 3
SEGUNDOS_ESPERA = 30
MINUTOS_MEMORIA = 15   # los errores más antiguos que esto ya no cuentan


def tomar(db: Session, correo: str) -> models.IntentoLogin:
    """La fila de este correo, bloqueada hasta confirmar. Si no existe, se prepara una (se guarda solo si hay un error)."""
    consulta = db.query(models.IntentoLogin).filter(models.IntentoLogin.correo == correo).with_for_update()
    fila = consulta.first()
    if fila is None:
        fila = models.IntentoLogin(correo=correo, fallos=0, ultimo=ahora())
        db.add(fila)
        try:
            db.flush()
        except IntegrityError:   # otra petición del mismo correo la creó recién
            db.rollback()
            fila = consulta.one()
    return fila


def espera_restante(fila: models.IntentoLogin) -> int:
    """Segundos que faltan para poder intentarlo de nuevo (0 si ya puede)."""
    if fila.bloqueado_hasta is None:
        return 0
    return max(0, math.ceil((fila.bloqueado_hasta - ahora()).total_seconds()))


def registrar_error(db: Session, fila: models.IntentoLogin) -> int:
    """Suma un error y devuelve los segundos de espera si con este se llegó al límite (0 si aún quedan intentos)."""
    momento = ahora()
    if fila.ultimo < momento - timedelta(minutes=MINUTOS_MEMORIA):
        fila.fallos = 0
    fila.fallos += 1
    fila.ultimo = momento
    fila.bloqueado_hasta = None
    espera = 0
    if fila.fallos >= MAX_INTENTOS:
        fila.fallos = 0
        fila.bloqueado_hasta = momento + timedelta(seconds=SEGUNDOS_ESPERA)
        espera = SEGUNDOS_ESPERA
    # Limpieza: lo de ayer ya no sirve (evita que la tabla crezca con correos inventados).
    db.query(models.IntentoLogin).filter(
        models.IntentoLogin.ultimo < momento - timedelta(days=1)
    ).delete(synchronize_session=False)
    return espera
