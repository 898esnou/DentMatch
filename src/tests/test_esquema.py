"""El archivo del modelo de datos (sin datos) está al día con los modelos."""
from app.database import Base
from scripts.exportar_esquema import DESTINO, generar


def test_el_archivo_del_modelo_esta_al_dia_con_las_tablas_protegidas_y_sin_datos():
    """Si falla, ejecutar: python -m scripts.exportar_esquema"""
    assert DESTINO.read_text(encoding="utf-8") == generar()

    sql = generar()
    for tabla in Base.metadata.tables:
        assert f"CREATE TABLE IF NOT EXISTS {tabla} (" in sql
        assert f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY;" in sql
    assert "INSERT INTO" not in sql
