import pytest

from itv_es.core.busqueda import buscar, buscar_cercanas, sugerencias


def test_buscar_por_municipio_ignora_tildes_y_mayusculas():
    minusculas = buscar("merida")
    mayusculas = buscar("MERIDA")
    con_tilde = buscar("Mérida")
    assert minusculas
    assert minusculas == mayusculas == con_tilde
    assert any(e["municipio"] == "Mérida" for e in minusculas)


def test_buscar_por_codigo_postal():
    resultados = buscar("06800")
    assert resultados
    assert all(e["codigo_postal"] == "06800" for e in resultados)
    assert any(e["municipio"] == "Mérida" for e in resultados)
    # Prefijo de código postal (provincia de Badajoz).
    prefijo = buscar("06")
    assert prefijo
    assert all(e["codigo_postal"].startswith("06") for e in prefijo)


def test_buscar_por_provincia():
    resultados = buscar("badajoz")
    assert resultados
    assert all(e["provincia"] == "Badajoz" for e in resultados)


COMUNIDADES_NUEVAS = (
    ("Andalucía", "Antequera", "29200"),
    ("Canarias", "Antigua", "35630"),
    ("Illes Balears", "Inca", "07300"),
    ("Región de Murcia", "Lorquí", "30564"),
    ("Ceuta", "Ceuta", "51003"),
    ("Melilla", "Melilla", "52006"),
)


@pytest.mark.parametrize(("comunidad", "municipio", "codigo_postal"), COMUNIDADES_NUEVAS)
def test_buscar_por_municipio_y_cp_en_cada_comunidad_nueva(comunidad, municipio, codigo_postal):
    por_municipio = buscar(municipio)
    assert any(e["comunidad_autonoma"] == comunidad for e in por_municipio), comunidad
    por_cp = buscar(codigo_postal)
    assert por_cp and all(e["codigo_postal"] == codigo_postal for e in por_cp)
    assert any(e["comunidad_autonoma"] == comunidad for e in por_cp), comunidad


def test_buscar_vacio_no_devuelve_nada():
    assert buscar("") == []
    assert buscar("   ") == []


def test_sugerencias_ante_errata_toledo():
    assert buscar("Toleddo") == []
    propuestas = sugerencias("Toleddo")
    assert propuestas
    assert propuestas[0] == "Toledo"
    assert "Toledo" in sugerencias("toledoo")


def test_sugerencias_vacias():
    assert sugerencias("") == []
    assert sugerencias("Toledo", limite=0) == []


def test_buscar_cercanas_ordena_por_haversine_e_incluye_distancia():
    sabon = next(e for e in buscar("Arteixo") if e["id"] == "es-ga-itv-coruna-sabon")
    cercanas = buscar_cercanas(sabon["lat"], sabon["lon"], limite=5)
    assert len(cercanas) == 5
    distancias = [e["distancia_km"] for e in cercanas]
    assert distancias == sorted(distancias)
    assert cercanas[0]["id"] == sabon["id"]
    assert cercanas[0]["distancia_km"] == 0.0
    # Sabón (Arteixo) y O Espírito Santo (Sada) están a unos 15-25 km en línea recta.
    sada = next(e for e in cercanas if e["id"] == "es-ga-itv-espirito-santo")
    assert 15 < sada["distancia_km"] < 25


def test_buscar_cercanas_excluye_estaciones_sin_coordenadas():
    # Mérida no tiene coordenadas en el dataset; debe quedar fuera del resultado.
    cercanas = buscar_cercanas(38.9161, -6.3437, limite=200)
    assert cercanas
    assert all(e["lat"] is not None and e["lon"] is not None for e in cercanas)
    assert all(e["municipio"] != "Mérida" for e in cercanas)


def test_buscar_cercanas_valida_entradas():
    with pytest.raises(ValueError):
        buscar_cercanas(91, 0)
    with pytest.raises(ValueError):
        buscar_cercanas(0, 181)
    assert buscar_cercanas(43.53, -5.70, limite=0) == []
