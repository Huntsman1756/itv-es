from datetime import date
from urllib.parse import urlparse

import pytest

from itv_es.data.tarifas import (
    CAMPOS_CONTENEDOR,
    CAMPOS_CONTENEDOR_OBLIGATORIOS,
    CAMPOS_ENTRADA,
    CAMPOS_ENTRADA_OBLIGATORIOS,
    CAMPOS_PRECIOS,
    CAMPOS_SEGUNDA_INSPECCION,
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


def _problemas_de_esquema(etiqueta, datos):
    """Claves ausentes o inventadas respecto al esquema declarado en el módulo."""
    problemas = []
    if not isinstance(datos, dict):
        return [f"{etiqueta}: se esperaba un objeto JSON"]
    for campo in CAMPOS_CONTENEDOR_OBLIGATORIOS:
        if campo not in datos:
            problemas.append(f"{etiqueta}: falta la clave '{campo}'")
    for campo in sorted(set(datos) - set(CAMPOS_CONTENEDOR)):
        problemas.append(f"{etiqueta}: clave inexistente '{campo}'")
    entradas = datos.get("tarifas") or []
    for idx, entrada in enumerate(entradas):
        if not isinstance(entrada, dict):
            problemas.append(f"{etiqueta} tarifas[{idx}]: se esperaba un objeto JSON")
            continue
        nombre = f"{etiqueta} tarifas[{idx}] ({entrada.get('id')})"
        for campo in CAMPOS_ENTRADA_OBLIGATORIOS:
            if campo not in entrada:
                problemas.append(f"{nombre}: falta la clave '{campo}'")
        for campo in sorted(set(entrada) - set(CAMPOS_ENTRADA)):
            problemas.append(f"{nombre}: clave inexistente '{campo}'")
        precios = entrada.get("precios")
        if isinstance(precios, dict):
            for campo in CAMPOS_PRECIOS:
                if campo not in precios:
                    problemas.append(f"{nombre}.precios: falta la clave '{campo}'")
            for campo in sorted(set(precios) - set(CAMPOS_PRECIOS)):
                problemas.append(f"{nombre}.precios: clave inexistente '{campo}'")
        segunda = entrada.get("segunda_inspeccion")
        if isinstance(segunda, dict):
            for campo in CAMPOS_SEGUNDA_INSPECCION:
                if campo not in segunda:
                    problemas.append(f"{nombre}.segunda_inspeccion: falta la clave '{campo}'")
            for campo in sorted(set(segunda) - set(CAMPOS_SEGUNDA_INSPECCION)):
                problemas.append(f"{nombre}.segunda_inspeccion: clave inexistente '{campo}'")
    return problemas


def test_dataset_usa_el_esquema_declarado():
    assert _problemas_de_esquema("tarifas.json", cargar_tarifas()) == []


def test_la_comprobacion_rechaza_claves_inventadas_y_ausentes(tarifas):
    bueno = {"tarifas": [dict(tarifas[0])]}
    assert _problemas_de_esquema("bueno", bueno) == []

    inventado = {"tarifas": [dict(tarifas[0], municipio="Badalona")]}
    problemas = _problemas_de_esquema("inventado", inventado)
    assert any("municipio" in p and "inexistente" in p for p in problemas), problemas

    ausente = {"tarifas": [{k: v for k, v in tarifas[0].items() if k != "capturado_en"}]}
    problemas = _problemas_de_esquema("ausente", ausente)
    assert any("capturado_en" in p and "falta" in p for p in problemas), problemas

    precios = dict(tarifas[0]["precios"])
    precios["turismo_hidrogeno"] = 30.0
    problemas = _problemas_de_esquema("precios", {"tarifas": [{**tarifas[0], "precios": precios}]})
    assert any("turismo_hidrogeno" in p for p in problemas), problemas

    sin_plazo = {"plazo_dias": 60}
    problemas = _problemas_de_esquema(
        "segunda", {"tarifas": [{**tarifas[0], "segunda_inspeccion": sin_plazo}]}
    )
    assert any("coste" in p and "falta" in p for p in problemas), problemas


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
    # Las claves del fixture son las mismas que las del esquema real del
    # dataset: el fixture no inventa ni omite campos del esquema.
    assert _problemas_de_esquema("invalida", invalida) == []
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
