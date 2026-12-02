"""Tarjetas de elección de la búsqueda: cada tratamiento explica en 2 o 3 puntos cuándo suele hacerse."""
import json

import numpy as np
import pytest

from app import busqueda_semantica as bs
from app.busqueda_semantica import RUTA_CACHE, RUTA_JSON, cargar_catalogo, validar_catalogo
from tests.test_busqueda import falsa_busqueda, limpiar_limitadores, una_coincidencia  # noqa: F401


def test_cada_tratamiento_del_catalogo_tiene_2_o_3_puntos_cortos():
    catalogo, _ = cargar_catalogo()
    for procedimiento in catalogo:
        puntos = procedimiento["cuando"]
        assert 2 <= len(puntos) <= 3, procedimiento["id"]
        assert len(set(puntos)) == len(puntos)
        assert all(0 < len(p) <= 75 for p in puntos), procedimiento["id"]   # cortos: no saturan la tarjeta


def test_endodoncia_menciona_las_caries_muy_profundas():
    catalogo, _ = cargar_catalogo()
    endodoncia = next(p for p in catalogo if p["id"] == "endodoncia")
    assert any("caries muy profundas" in p.lower() for p in endodoncia["cuando"])


@pytest.mark.parametrize("cantidad", [1, 4])
def test_el_catalogo_exige_entre_2_y_3_puntos(cantidad):
    catalogo, _ = cargar_catalogo()
    roto = json.loads(json.dumps(catalogo))
    roto[0]["cuando"] = [f"punto {i}" for i in range(cantidad)]
    with pytest.raises(ValueError, match="2 o 3 puntos"):
        validar_catalogo(roto)


def test_el_indice_de_ia_sigue_valido_con_el_catalogo_actual():
    """Si esto falla, la búsqueda no funcionaría en Vercel (el índice no se puede construir ahí)."""
    _, hash_actual = cargar_catalogo()
    assert str(np.load(RUTA_CACHE)["hash"]) == hash_actual


def test_cambiar_los_puntos_o_la_descripcion_no_obliga_a_reconstruir_el_indice(tmp_path, monkeypatch):
    catalogo = json.loads(RUTA_JSON.read_text(encoding="utf-8"))
    _, hash_original = cargar_catalogo()

    catalogo[0]["cuando"] = ["Otro punto", "Y otro más"]
    catalogo[0]["descripcion"] = "Una descripción distinta."
    archivo = tmp_path / "procedimientos.json"
    archivo.write_text(json.dumps(catalogo, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(bs, "RUTA_JSON", archivo)
    assert cargar_catalogo()[1] == hash_original

    catalogo[0]["frases"] = catalogo[0]["frases"] + ["Una frase nueva"]
    archivo.write_text(json.dumps(catalogo, ensure_ascii=False), encoding="utf-8")
    assert cargar_catalogo()[1] != hash_original          # cambiar una frase sí exige reconstruirlo


def test_la_api_entrega_los_puntos_en_las_tarjetas_de_eleccion(paciente, falsa_busqueda):
    falsa_busqueda["resultado"] = [
        una_coincidencia(id="endodoncia", nombre="Endodoncia", area="endodoncia", puntaje=0.78, nivel="media"),
        una_coincidencia(id="extraccion", nombre="Exodoncia", area="cirugia", puntaje=0.77, nivel="media"),
    ]
    r = paciente.post("/api/busqueda", json={"texto": "me duele una muela"}).json()
    tarjetas = {p["id"]: p for p in r["preguntas"]}
    assert tarjetas["endodoncia"]["nombre"] == "Tratamiento de conducto"
    assert 2 <= len(tarjetas["endodoncia"]["cuando"]) <= 3
    assert "Caries muy profundas que llegaron al nervio" in tarjetas["endodoncia"]["cuando"]
    assert all(2 <= len(t["cuando"]) <= 3 for t in r["preguntas"])
