"""
Genera frontend/js/nombres-comunes.js a partir de app/nombres.py.

El aviso de datos personales que se muestra mientras la persona escribe corre en el navegador y necesita las
mismas listas de nombres y apellidos que usa el filtro del servidor (app/privacidad.py). Para no mantener dos
copias a mano, el archivo JS se genera desde nombres.py. Hay una prueba (tests/test_privacidad.py) que falla si
el archivo quedó desactualizado.

Uso (desde la raíz del proyecto), cada vez que se edite app/nombres.py:
    python -m scripts.generar_nombres_js
"""
from pathlib import Path

from app import nombres
from app.privacidad import _NO_NOMBRE

RUTA_JS = Path(__file__).parent.parent / "frontend" / "js" / "nombres-comunes.js"


def _conjunto(palabras) -> str:
    return 'new Set("' + " ".join(sorted(palabras)) + '".split(" "))'


def contenido_js() -> str:
    """Texto completo del archivo JS (con saltos de línea \n)."""
    return (
        "/* GENERADO por scripts/generar_nombres_js.py desde app/nombres.py. No editar a mano: edita nombres.py\n"
        "   y vuelve a generarlo. Sirve para el aviso de datos personales mientras se escribe (datos-personales.js). */\n"
        "const NOMBRES_PRIVACIDAD = {\n"
        f"  seguros: {_conjunto(nombres.NOMBRES_SEGUROS)},\n"
        f"  ambiguos: {_conjunto(nombres.NOMBRES_AMBIGUOS)},\n"
        f"  apellidos: {_conjunto(nombres.APELLIDOS)},\n"
        f"  contexto: {_conjunto(nombres.CONTEXTO_NOMBRE)},\n"
        f"  titulos: {_conjunto(nombres.TITULOS)},\n"
        f"  noNombre: {_conjunto(_NO_NOMBRE)},\n"
        f"  antesDeApellido: {_conjunto(nombres.ANTES_DE_APELLIDO)},\n"
        "};\n"
    )


def main() -> None:
    RUTA_JS.write_bytes(contenido_js().replace("\n", "\r\n").encode("utf-8"))
    print(f"Listo: {RUTA_JS}")


if __name__ == "__main__":
    main()
