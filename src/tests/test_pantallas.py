"""Protección del texto que se muestra en pantalla (frontend/js/utils.js). Usa Node; si no está instalado, se omite."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

UTILS = Path(__file__).resolve().parent.parent / "frontend" / "js" / "utils.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node no está instalado")
def test_esc_neutraliza_etiquetas_y_comillas_dentro_de_atributos():
    """Un nombre con comillas no puede salirse de un atributo (data-nombre, alt, value...) y ejecutar código."""
    entrada = """Ana" onfocus="alert(1) ' <img src=x> &"""
    programa = (
        "const fs=require('fs');"
        f"eval(fs.readFileSync({json.dumps(str(UTILS))},'utf8')+';globalThis.esc=esc');"
        f"process.stdout.write(JSON.stringify([esc({json.dumps(entrada)}), esc(null), esc(7)]));"
    )
    salida = subprocess.run(["node", "-e", programa], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert salida.returncode == 0, salida.stderr
    texto, vacio, numero = json.loads(salida.stdout)
    assert not any(c in texto for c in """"'<>""")
    assert texto == "Ana&quot; onfocus=&quot;alert(1) &#39; &lt;img src=x&gt; &amp;"
    assert (vacio, numero) == ("", "7")
