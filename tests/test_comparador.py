"""Reglas del dueño del comparador de ahorro entre provincias limítrofes.

Copiadas literalmente del cuerpo de la tarea madre (#5):
- El comparador no calcula ahorro con una comunidad de precio libre (Madrid,
  Murcia) ni con ``verificado: false``: lo dice con palabras.
- Con una comunidad sin estaciones en el dataset responde «sin listado oficial»
  y no «no hay estaciones».
"""

import pytest

from itv_es.core.comparador import (
    TEXTO_SIN_LISTADO,
    ProvinciaDesconocidaError,
    TipoVehiculoNoSoportadoError,
    comparar,
)
from itv_es.data.tarifas import cargar_tarifas

TARIFAS = {entrada["id"]: entrada for entrada in cargar_tarifas()["tarifas"]}
PRECIO_LIBRE = "precio libre"


def test_madrid_frente_a_guadalajara_toledo_segovia_con_precio_local_fijo():
    resultado = comparar("Madrid", "turismo_gasolina", precio_local=40.0)

    assert resultado["provincia"] == "Madrid"
    assert resultado["comunidad"] == "Comunidad de Madrid"
    assert resultado["precio_local"] == 40.0
    provincias = {vecina["provincia"] for vecina in resultado["vecinas"]}
    assert {"Guadalajara", "Toledo", "Segovia"} <= provincias

    # Las vecinas de Madrid tienen tarifa regulada; la más barata según tarifas.json
    # es Castilla-La Mancha (Guadalajara, Cuenca y Toledo comparten su tarifa).
    esperado_clm = TARIFAS["castilla-la-mancha"]["precios"]["turismo_gasolina"]
    esperado_cyl = TARIFAS["castilla-y-leon"]["precios"]["turismo_gasolina"]
    por_provincia = {vecina["provincia"]: vecina for vecina in resultado["vecinas"]}
    assert por_provincia["Guadalajara"]["precio"] == esperado_clm
    assert por_provincia["Toledo"]["precio"] == esperado_clm
    assert por_provincia["Segovia"]["precio"] == esperado_cyl

    barata = resultado["vecina_mas_barata"]
    assert barata["precio"] == esperado_clm == 31.51
    assert barata["comunidad"] == "Castilla-La Mancha"
    assert barata["provincia"] in {"Guadalajara", "Toledo", "Cuenca"}
    assert resultado["ahorro_estimado"] == round(40.0 - esperado_clm, 2) == 8.49

    # Estación más cercana de la provincia vecina más barata y procedencia.
    estacion = resultado["estacion_cercana"]
    assert estacion is not None
    assert estacion["provincia"] == barata["provincia"]
    assert estacion == barata["estacion_cercana"]
    assert resultado["procedencia"]["local"]["id"] == "madrid"
    assert resultado["procedencia"]["vecina_mas_barata"]["id"] == "castilla-la-mancha"
    assert barata["procedencia"]["fuente_url"].startswith("https://")
    assert barata["ahorro"] == 8.49
    # El orden de vecinas es de más barata a más cara.
    precios = [vecina["precio"] for vecina in resultado["vecinas"]]
    assert precios == sorted(precios)


def test_madrid_sin_precio_local_no_inventa_ahorro():
    resultado = comparar("Madrid", "turismo_gasolina")

    assert resultado["precio_local"] is None
    assert resultado["ahorro_estimado"] is None
    assert all(vecina["ahorro"] is None for vecina in resultado["vecinas"])
    assert PRECIO_LIBRE in resultado["explicacion"]
    assert "no se calcula ahorro" in resultado["explicacion"]
    # Lo dice con palabras y sin cifra de ahorro.
    assert "€" not in resultado["explicacion"]


@pytest.mark.parametrize(("consulta", "comunidad"), [("Madrid", "Comunidad de Madrid"),
                                                     ("Murcia", "Región de Murcia")])
def test_comunidad_de_precio_libre_no_calcula_ahorro(consulta, comunidad):
    resultado = comparar(consulta, "turismo_gasolina")

    assert resultado["comunidad"] == comunidad
    assert resultado["precio_local"] is None
    assert resultado["ahorro_estimado"] is None
    assert PRECIO_LIBRE in resultado["explicacion"]
    assert "€" not in resultado["explicacion"]


def test_vecina_de_precio_libre_se_excluye_con_palabras():
    resultado = comparar("Guadalajara", "turismo_gasolina")

    assert resultado["provincia"] == "Guadalajara"
    assert "No se compara con Madrid" in resultado["explicacion"]
    assert PRECIO_LIBRE in resultado["explicacion"]
    assert all(vecina["provincia"] != "Madrid" for vecina in resultado["vecinas"])


@pytest.mark.parametrize(("consulta", "comunidad"), [("Pontevedra", "Galicia"),
                                                     ("Navarra", "Navarra")])
def test_comunidad_con_tarifa_sin_verificar_no_calcula_ahorro(consulta, comunidad):
    resultado = comparar(consulta, "turismo_gasolina")

    assert resultado["comunidad"] == comunidad
    assert resultado["ahorro_estimado"] is None
    assert all(vecina["ahorro"] is None for vecina in resultado["vecinas"])
    assert "verificado: false" in resultado["explicacion"]
    assert "no se calcula ahorro" in resultado["explicacion"]


def test_vecina_con_tarifa_sin_verificar_se_excluye_con_palabras():
    resultado = comparar("León", "turismo_gasolina")

    assert resultado["comunidad"] == "Castilla y León"
    assert all(vecina["comunidad"] != "Galicia" for vecina in resultado["vecinas"])
    assert "No se compara con Lugo (Galicia): tarifa sin verificar (verificado: false)" in (
        resultado["explicacion"]
    )
    assert "No se compara con Ourense (Galicia): tarifa sin verificar (verificado: false)" in (
        resultado["explicacion"]
    )
    # La vecina más barata es Asturias, con tarifa verificada.
    assert resultado["vecina_mas_barata"]["comunidad"] == "Asturias"
    assert resultado["ahorro_estimado"] > 0


@pytest.mark.parametrize("consulta", ["Sevilla", "41001", "Illes Balears", "Ceuta", "Cantabria",
                                      "Asturias", "Navarra"])
def test_comunidad_sin_estaciones_responde_sin_listado_oficial(consulta):
    resultado = comparar(consulta, "turismo_gasolina")

    assert TEXTO_SIN_LISTADO in resultado["explicacion"]
    assert "sin listado oficial" in resultado["explicacion"]
    assert "no hay estaciones" not in resultado["explicacion"].lower()
    assert resultado["estacion_cercana"] is None


def test_comunidad_con_coordenadas_da_estacion_vecina_mas_barata():
    resultado = comparar("La Rioja", "turismo_gasolina")

    barata = resultado["vecina_mas_barata"]
    assert barata["comunidad"] == "Aragón"
    estacion = resultado["estacion_cercana"]
    assert estacion["provincia"] == "Zaragoza"
    # La fuente oficial de Aragón no publica coordenadas: la estación llega sin distancia.
    assert estacion["distancia_km"] is None
    # La Rioja es más barata que su vecina más barata (Zaragoza): no hay ahorro.
    assert resultado["ahorro_estimado"] == 0.0
    assert "Ninguna provincia limítrofe es más barata" in resultado["explicacion"]


def test_comunidad_ya_mas_barata_no_tiene_ahorro():
    resultado = comparar("Asturias", "turismo_gasolina")

    assert resultado["ahorro_estimado"] == 0.0
    assert "Ninguna provincia limítrofe es más barata" in resultado["explicacion"]


def test_comparar_acepta_codigo_postal():
    resultado = comparar("28001", "turismo_diesel", precio_local=50.0)

    assert resultado["provincia"] == "Madrid"
    assert resultado["codigo_postal"] == "28001"
    assert resultado["comunidad"] == "Comunidad de Madrid"
    esperado = TARIFAS["castilla-la-mancha"]["precios"]["turismo_diesel"]
    assert resultado["vecina_mas_barata"]["precio"] == esperado
    assert resultado["ahorro_estimado"] == round(50.0 - esperado, 2)
    assert "precio libre" in resultado["explicacion"]


def test_codigo_postal_de_provincia_desconocida():
    with pytest.raises(ProvinciaDesconocidaError) as error:
        comparar("99999", "turismo_gasolina")
    assert "99999" in str(error.value)
    assert "desconocida" in str(error.value)

    with pytest.raises(ProvinciaDesconocidaError):
        comparar("9", "turismo_gasolina")


def test_provincia_desconocida_sugiere_parecida():
    with pytest.raises(ProvinciaDesconocidaError) as error:
        comparar("Toledoo", "turismo_gasolina")
    assert "Toledo" in str(error.value)


def test_tipo_de_vehiculo_no_soportado():
    with pytest.raises(TipoVehiculoNoSoportadoError) as error:
        comparar("Madrid", "deportivo")
    assert "deportivo" in str(error.value)
    assert "turismo_gasolina" in str(error.value)

    with pytest.raises(TipoVehiculoNoSoportadoError):
        comparar("Madrid", "")


def test_precio_local_invalido():
    with pytest.raises(ValueError):
        comparar("Madrid", "turismo_gasolina", precio_local=-1)
