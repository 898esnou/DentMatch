"""
Exporta el modelo de datos de DentMatch como un archivo SQL para PostgreSQL / Supabase: tablas, columnas, claves,
relaciones, restricciones, índices y seguridad por filas. NO incluye datos.

Se genera desde app/models.py, sin conectarse a ninguna base.

Uso (desde la carpeta src/):
    python -m scripts.exportar_esquema
"""
import os
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")   # solo se leen los modelos: no se conecta a nada

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app import models  # noqa: F401  (registra las tablas)
from app.database import Base

# El archivo vive con las evidencias del proyecto, fuera de src/.
DESTINO = (
    Path(__file__).resolve().parents[2] / "Fase 2" / "Evidencias de Proyecto" / "modelo_datos" / "dentmatch_esquema.sql"
)

CABECERA = """-- =====================================================================
-- DentMatch: modelo de datos completo y vacío (PostgreSQL / Supabase)
--
-- Generado desde src/app/models.py con: python -m scripts.exportar_esquema
-- No contiene datos. No editarlo a mano.
--
-- Uso: ejecutarlo en una base NUEVA (Supabase > SQL Editor). Las tablas que ya existan no se modifican.
-- Todas quedan con seguridad por filas (RLS) activada y sin políticas: solo entra el backend.
-- Los certificados usan además un bucket PRIVADO de Storage llamado "certificados" (se crea desde el panel).
-- ====================================================================="""


def generar() -> str:
    dialecto = postgresql.dialect()
    partes = [CABECERA, "BEGIN;"]
    for tabla in Base.metadata.sorted_tables:
        partes.append(f"-- {tabla.name}")
        crear = str(CreateTable(tabla, if_not_exists=True).compile(dialect=dialecto)).strip()
        partes.append("\n".join(linea.rstrip() for linea in crear.replace("\t", "  ").split("\n")) + ";")
        for indice in sorted(tabla.indexes, key=lambda i: i.name):
            partes.append(str(CreateIndex(indice, if_not_exists=True).compile(dialect=dialecto)).strip() + ";")
        partes.append(f"ALTER TABLE {tabla.name} ENABLE ROW LEVEL SECURITY;")
    partes.append("COMMIT;")
    return "\n\n".join(partes) + "\n"


if __name__ == "__main__":
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(generar(), encoding="utf-8")
    print(f"{len(Base.metadata.tables)} tablas escritas en {DESTINO}")
