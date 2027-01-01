"""Tests del servidor MCP: esquemas de las herramientas y llamadas directas."""

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest

from itv_es.core.caducidad import proxima_itv
from itv_es.data.tarifas import TIPOS_VEHICULO, cargar_tarifas
from itv_es.mcp_server import (
    itv_comparar_precios,
    itv_cuando_toca,
    itv_estaciones_cerca,
    itv_estado_datos,
    itv_reglas_comunidad,
    server,
)

DATOS = Path(__file__).resolve().parents[1] / "src" / "itv_es" / "data"
PARAMETROS_ESPERADOS = {
    "itv_cuando_toca": {"tipo_vehiculo", "fecha_matriculacion", "fecha_ultima_itv"},
    "itv_estaciones_cerca": {
        "codigo_postal",
        "municipio",
        "provincia",
        "lat",
        "lon",
        "limite",
    },
    "itv_comparar_precios": {"tipo_vehiculo", "provincia", "codigo_postal", "incluir_vecinas"},
    "itv_reglas_comunidad": {"comunidad"},
    "itv_estado_datos": set(),
}


def _es_url(valor):
    return isinstance(valor, str) and valor.startswith("https://")


def test_list_tools_expone_las_cinco_herramientas_con_esquema_tipado():
    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert set(tools) == set(PARAMETROS_ESPERADOS)
    for nombre, parametros in PARAMETROS_ESPERADOS.items():
        tool = tools[nombre]
        assert tool.description and len(tool.description) > 20
        propiedades = tool.input_schema["properties"]
        assert parametros <= set(propiedades), nombre
        for esquema in propiedades.values():
            assert "type" in esquema or "anyOf" in esquema
        if nombre == "itv_comparar_precios":
            assert propiedades["incluir_vecinas"]["type"] == "boolean"
        if nombre == "itv_estaciones_cerca":
            assert propiedades["limite"]["type"] == "integer"


def test_cuando_toca_matriculacion_conocida():
    resultado = itv_cuando_toca("turismo", "2021-06-10")
    esperado = proxima_itv(date(2021, 6, 10), "turismo")

    assert resultado["fecha_proxima"] == esperado.fecha_proxima.isoformat()
    assert resultado["estado"] == esperado.estado == "proxima_cita"
    assert resultado["tramo"] == "bienal_4_10"
    assert _es_url(resultado["fuente_url"])


def test_cuando_toca_con_ultima_itv_vencida():
    resultado = itv_cuando_toca("turismo", "2000-01-01", "2020-01-01")

    assert resultado["estado"] == "caducada"
    assert resultado["fecha_proxima"] == "2021-01-01"
    assert resultado["tramo"] == "anual_mas_10"
    assert _es_url(resultado["fuente_url"])


def test_estaciones_cerca_por_codigo_postal_conocido():
    resultado = itv_estaciones_cerca(codigo_postal="45600", provincia="Toledo")

    assert resultado["estaciones"]
    assert all(e["codigo_postal"] == "45600" for e in resultado["estaciones"])
    assert all(e["municipio"] == "Talavera de la Reina" for e in resultado["estaciones"])
    assert all(_es_url(e["fuente_url"]) for e in resultado["estaciones"])
    assert _es_url(resultado["fuente_url"])


def test_estaciones_cerca_por_coordenadas():
    resultado = itv_estaciones_cerca(lat=43.5031, lon=-5.66744, limite=1)

    assert resultado["total"] == 1
    estacion = resultado["estaciones"][0]
    assert estacion["id"] == "es-as-itv-granda-gijon"
    assert estacion["distancia_km"] == 0.0
    assert _es_url(resultado["fuente_url"])


def test_comparar_precios_provincia_con_tarifas():
    tarifas = {t["id"]: t for t in cargar_tarifas()["tarifas"]}
    resultado = itv_comparar_precios("turismo_gasolina", provincia="Huesca")

    assert resultado["provincia"] == "Huesca"
    assert resultado["comunidad"] == "Aragón"
    assert resultado["precio_local"] == tarifas["aragon"]["precios"]["turismo_gasolina"]
    assert resultado["vecinas"]
    assert resultado["vecina_mas_barata"] is not None
    assert resultado["aviso"] is None
    assert _es_url(resultado["fuente_url"])
    assert resultado["fuente_url"] == tarifas["aragon"]["fuente_url"]


def test_comparar_precios_sin_vecinas():
    resultado = itv_comparar_precios(
        "turismo_gasolina", provincia="Huesca", incluir_vecinas=False
    )

    assert resultado["vecinas"] == []
    assert resultado["vecina_mas_barata"] is None
    assert resultado["ahorro_estimado"] is None
    assert "incluir_vecinas=false" in resultado["explicacion"]


def test_comparar_precios_comunidad_liberalizada_incluye_aviso():
    resultado = itv_comparar_precios("turismo_gasolina", codigo_postal="28001")

    assert resultado["comunidad"] == "Comunidad de Madrid"
    assert resultado["precio_local"] is None
    assert resultado["ahorro_estimado"] is None
    assert "libre" in resultado["aviso"]
    assert "precio libre" in resultado["explicacion"]
    assert _es_url(resultado["fuente_url"])


def test_reglas_comunidad_regulada():
    resultado = itv_reglas_comunidad("Andalucía")
    tarifas = {t["id"]: t for t in cargar_tarifas()["tarifas"]}
    entrada = tarifas["andalucia"]

    assert resultado["regimen"] == "regulada"
    assert resultado["precios"] == entrada["precios"]
    assert set(resultado["precios"]) == set(TIPOS_VEHICULO)
    assert resultado["tasa_dgt"] == entrada["tasa_dgt"] == 4.18
    assert resultado["segunda_inspeccion"] == entrada["segunda_inspeccion"]
    assert resultado["aviso"] is None
    assert _es_url(resultado["fuente_url"])


def test_reglas_comunidad_liberalizada_incluye_aviso():
    resultado = itv_reglas_comunidad("Madrid")

    assert resultado["regimen"] == "liberalizada"
    assert resultado["aviso"] == resultado["aviso_estacion"]
    assert "libre" in resultado["aviso"]
    assert _es_url(resultado["fuente_url"])


def test_estado_datos():
    estaciones = json.loads((DATOS / "estaciones.json").read_text(encoding="utf-8"))
    resultado = itv_estado_datos()

    assert resultado["total_estaciones"] == len(estaciones)
    assert resultado["comunidades_cubiertas"]
    assert resultado["fechas_actualizacion"]
    assert resultado["fuentes"]
    assert isinstance(resultado["cobertura"], list)
    assert _es_url(resultado["fuente_url"])


def test_herramienta_desconocida_falla_con_error_claro():
    with pytest.raises(ValueError, match="Comunidad desconocida"):
        itv_reglas_comunidad("Narnia")
    with pytest.raises(ValueError, match="codigo_postal"):
        itv_estaciones_cerca()
