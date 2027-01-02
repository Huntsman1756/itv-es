import copy
import json
from pathlib import Path

import pytest

from itv_es.data import esquema
from itv_es.data.esquema import (
    CAMPOS_ESTACION_CONGELADOS,
    CAMPOS_TARIFA_CONGELADOS,
    SCHEMA_VERSION,
    esquema_actual,
    validar_registros,
    verificar_compatibilidad,
)
from itv_es.data.tarifas import validar_tarifas

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_ESTACIONES = FIXTURES / "cita_previa" / "estaciones_fixture.json"
FIXTURE_TARIFAS = FIXTURES / "tarifas" / "tarifas.json"
DATOS = Path(esquema.__file__).parent


def _estaciones():
    return json.loads(FIXTURE_ESTACIONES.read_text(encoding="utf-8"))


def _tarifas():
    return json.loads(FIXTURE_TARIFAS.read_text(encoding="utf-8"))["tarifas"]


def test_version_congelada():
    assert SCHEMA_VERSION == "0.1.0"


def test_validador_pasa_con_los_datos_actuales():
    estaciones = _estaciones()
    assert validar_registros(estaciones, "estaciones") == []
    for registro in estaciones:
        assert "fuente_url" in registro
        assert "capturado_en" in registro
    assert validar_registros(_tarifas(), "tarifas") == []


def test_validador_falla_si_se_elimina_un_campo():
    tarifas = copy.deepcopy(_tarifas())
    tarifas[0].pop("fuente_url")
    errores = validar_registros(tarifas, "tarifas")
    assert errores and any("fuente_url" in error for error in errores)


def test_validador_falla_si_se_renombra_un_campo():
    estaciones = copy.deepcopy(_estaciones())
    estaciones[0]["capturado"] = estaciones[0].pop("capturado_en")
    errores = validar_registros(estaciones, "estaciones")
    assert any("capturado_en" in error for error in errores)
    assert any("capturado" in error for error in errores)


def test_esquema_actual_es_compatible_con_el_congelado():
    assert verificar_compatibilidad() == []


def test_compatibilidad_falla_si_el_esquema_elimina_un_campo():
    actual = copy.deepcopy(esquema_actual())
    actual["estaciones"]["obligatorios"] = tuple(
        campo for campo in actual["estaciones"]["obligatorios"] if campo != "fuente_url"
    )
    errores = verificar_compatibilidad(actual)
    assert any("fuente_url" in error for error in errores)


def test_compatibilidad_rechaza_campo_nuevo_obligatorio():
    actual = copy.deepcopy(esquema_actual())
    actual["tarifas"]["obligatorios"] = (*actual["tarifas"]["obligatorios"], "campo_nuevo")
    errores = verificar_compatibilidad(actual)
    assert any("campo_nuevo" in error for error in errores)


def test_compatibilidad_acepta_campo_nuevo_opcional():
    actual = copy.deepcopy(esquema_actual())
    actual["tarifas"]["opcionales"] = (*actual["tarifas"]["opcionales"], "campo_nuevo")
    assert verificar_compatibilidad(actual) == []


def test_los_datos_reales_cumplen_el_esquema_congelado():
    """El dataset publicado (no los fixtures) cumple la instantánea completa."""
    estaciones = json.loads((DATOS / "estaciones.json").read_text(encoding="utf-8"))
    tarifas = json.loads((DATOS / "tarifas.json").read_text(encoding="utf-8"))["tarifas"]
    assert validar_registros(estaciones, "estaciones") == []
    assert validar_registros(tarifas, "tarifas") == []
    for registro in [*estaciones, *tarifas]:
        assert registro["fuente_url"] and registro["capturado_en"]
    assert verificar_compatibilidad() == []


def test_e2e_de_los_json_a_la_respuesta_publicada(monkeypatch, capsys):
    """De la carga de los JSON (CLI y mcp_server) hasta la respuesta publicada."""
    from itv_es import cli, mcp_server
    from itv_es.core import busqueda
    from itv_es.data import tarifas as modulo_tarifas

    # Estaciones: los dos caminos cargan estaciones.json a través de core.busqueda.
    monkeypatch.setattr(busqueda, "RUTA_ESTACIONES", FIXTURE_ESTACIONES)
    busqueda._estaciones.cache_clear()
    try:
        respuesta_mcp = mcp_server.itv_estaciones_cerca(codigo_postal="46001")
        assert cli.main(["estaciones", "--cp", "46001"]) == 0
        respuesta_cli = json.loads(capsys.readouterr().out)
    finally:
        busqueda._estaciones.cache_clear()

    assert respuesta_mcp["total"] == 1
    assert respuesta_cli["estaciones"] == respuesta_mcp["estaciones"]
    assert respuesta_cli["fuente_url"] == respuesta_mcp["fuente_url"]
    for registro in respuesta_mcp["estaciones"]:
        assert validar_registros([registro], "estaciones") == []
        assert registro["fuente_url"] and registro["capturado_en"]
    # Ningún campo congelado desaparece ni se renombra en la respuesta publicada.
    assert set(CAMPOS_ESTACION_CONGELADOS) <= set(respuesta_mcp["estaciones"][0])

    # Tarifas: la CLI acepta --datos y mcp_server las carga con cargar_tarifas().
    monkeypatch.setattr(modulo_tarifas, "RUTA_TARIFAS", FIXTURE_TARIFAS)
    assert cli.main(["tarifas", "cataluna", "--datos", str(FIXTURE_TARIFAS)]) == 0
    tarifa_cli = json.loads(capsys.readouterr().out)
    assert validar_registros([tarifa_cli], "tarifas") == []
    tarifa_mcp = mcp_server.itv_reglas_comunidad("cataluna")
    assert set(CAMPOS_TARIFA_CONGELADOS) <= set(tarifa_mcp)
    assert tarifa_cli["fuente_url"] == tarifa_mcp["fuente_url"]
    assert tarifa_cli["capturado_en"] == tarifa_mcp["capturado_en"]
    assert tarifa_cli["fuente_url"] and tarifa_cli["capturado_en"]


def test_validar_dataset_detecta_campo_congelado_eliminado(monkeypatch):
    """Quitar un campo de la declaración viva y de los datos a la vez sigue fallando."""
    from itv_es.data import estaciones as modulo_estaciones

    registros = json.loads((DATOS / "estaciones.json").read_text(encoding="utf-8"))
    cobertura = json.loads((DATOS / "cobertura.json").read_text(encoding="utf-8"))
    sin_url_cita = [{k: v for k, v in r.items() if k != "url_cita"} for r in registros]
    monkeypatch.setattr(
        modulo_estaciones,
        "CAMPOS_ESTACION",
        tuple(campo for campo in modulo_estaciones.CAMPOS_ESTACION if campo != "url_cita"),
    )
    with pytest.raises(modulo_estaciones.EstacionInvalidaError, match="url_cita"):
        modulo_estaciones.validar_dataset(sin_url_cita, cobertura)


def test_validar_tarifas_detecta_campo_inventado():
    """El flujo real de carga de tarifas rechaza un campo fuera del esquema congelado."""
    tarifa = copy.deepcopy(_tarifas())[0]
    tarifa["campo_inventado"] = 1
    errores = validar_tarifas({"tarifas": [tarifa]})
    assert any("campo_inventado" in error for error in errores)
