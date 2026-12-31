from datetime import date
from urllib.parse import urlparse

import pytest

from itv_es.data.tarifas import (
    COSTES_SEGUNDA_INSPECCION,
    JURISDICCIONES_REGULADAS,
    TIPOS_VEHICULO,
    TarifaInvalidaError,
    cargar_tarifas,
    validar_tarifas,
)

ESPERADAS = {
    "andalucia",
    "aragon",
    "asturias",
    "canarias",
    "cantabria",
    "castilla-la-mancha",
    "castilla-y-leon",
    "cataluna",
    "ceuta",
    "comunitat-valenciana",
    "extremadura",
    "galicia",
    "illes-balears",
    "la-rioja",
    "melilla",
    "navarra",
    "pais-vasco",
}


@pytest.fixture(scope="module")
def tarifas():
    return cargar_tarifas()["tarifas"]


def test_dataset_es_valido():
    assert validar_tarifas(cargar_tarifas()) == []


def test_17_jurisdicciones_reguladas(tarifas):
    assert len(ESPERADAS) == 17
    assert set(JURISDICCIONES_REGULADAS) == ESPERADAS
    assert len(tarifas) == 17
    assert {entrada["id"] for entrada in tarifas} == ESPERADAS
    assert all(entrada["regimen"] == "regulada" for entrada in tarifas)


def test_precios_por_tipo_vehiculo(tarifas):
    for entrada in tarifas:
        precios = entrada["precios"]
        assert set(precios) == set(TIPOS_VEHICULO)
        for tipo in TIPOS_VEHICULO:
            valor = precios[tipo]
            assert isinstance(valor, (int, float)) and not isinstance(valor, bool)
            assert valor > 0, f"{entrada['id']}:{tipo}={valor!r}"
        iva = entrada["iva_incluido"]
        assert isinstance(iva, bool)
        tasa = entrada["tasa_dgt"]
        assert tasa == "incluida" or (
            isinstance(tasa, (int, float)) and not isinstance(tasa, bool) and tasa >= 0
        )


def test_segunda_inspeccion(tarifas):
    assert "desconocida" not in COSTES_SEGUNDA_INSPECCION
    for entrada in tarifas:
        segunda = entrada["segunda_inspeccion"]
        assert isinstance(segunda["plazo_dias"], int) and segunda["plazo_dias"] > 0
        assert segunda["coste"] in COSTES_SEGUNDA_INSPECCION
        assert segunda["coste"] != "desconocida"


def test_procedencia_y_fechas(tarifas):
    for entrada in tarifas:
        url = urlparse(entrada["fuente_url"])
        assert url.scheme == "https" and url.netloc, entrada["fuente_url"]
        assert entrada["fuente_url"].startswith("https://")
        date.fromisoformat(entrada["vigente_desde"])
        date.fromisoformat(entrada["capturado_en"])
    # Las fechas de vigencia salen de la norma/fuente de cada comunidad,
    # no de la fecha del inventario común.
    assert len({entrada["vigente_desde"] for entrada in tarifas}) > 1
    assert all(entrada["vigente_desde"] != "2026-12-31" for entrada in tarifas)


def test_validar_tarifas_describe_entrada_malformada(tarifas):
    invalida = {
        "tarifas": [
            {
                "id": "andalucia",
                "regimen": "regulada",
                "precios": {tipo: None for tipo in TIPOS_VEHICULO},
                "iva_incluido": "sí",
                "tasa_dgt": "incluida",
                "segunda_inspeccion": {"plazo_dias": 0, "coste": "desconocida"},
                "fuente_url": "http://ejemplo.invalid",
                "vigente_desde": "2026-13-45",
                "capturado_en": "ayer",
            }
        ]
    }
    # Las claves del fixture son las mismas que las de una ficha real del
    # dataset: el fixture no inventa campos que el código no lea.
    assert set(invalida["tarifas"][0]) <= set(tarifas[0])
    assert set(invalida["tarifas"][0]["precios"]) == set(tarifas[0]["precios"])
    errores = validar_tarifas(invalida)
    assert errores and all(isinstance(error, str) for error in errores)
    texto = " ".join(errores)
    for campo in (
        "iva_incluido",
        "plazo_dias",
        "coste",
        "fuente_url",
        "vigente_desde",
        "capturado_en",
    ):
        assert campo in texto, errores


def test_cargar_tarifas_falla_si_el_dataset_es_invalido(tmp_path):
    ruta = tmp_path / "tarifas.json"
    ruta.write_text('{"tarifas": [{"id": "andalucia"}]}', encoding="utf-8")
    with pytest.raises(TarifaInvalidaError):
        cargar_tarifas(ruta)
