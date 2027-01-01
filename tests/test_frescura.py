"""Informe de frescura por fuente: capturado_en antiguo/reciente y trazabilidad."""

import json
from datetime import date

import pytest

from itv_es import cli
from itv_es.data.frescura import (
    FrescuraInvalidaError,
    cargar_frescura,
    informe_frescura,
)
from itv_es.data.tarifas import RUTA_TARIFAS
from itv_es.web.server import ParametroInvalidoError, _informe_frescura


def _fixture_tarifas(tmp_path):
    """tarifas.json con dos fuentes reales: una antigua y otra reciente."""
    datos = json.loads(RUTA_TARIFAS.read_text(encoding="utf-8"))
    vieja, reciente = datos["tarifas"][0], datos["tarifas"][1]
    vieja = {**vieja, "capturado_en": "2025-01-01"}
    reciente = {**reciente, "capturado_en": "2027-01-01"}
    fixture = {**datos, "tarifas": [vieja, reciente]}
    ruta = tmp_path / "tarifas.json"
    ruta.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    return ruta, vieja, reciente


def test_informe_marca_fuente_antigua_y_no_reciente(tmp_path):
    ruta, vieja, reciente = _fixture_tarifas(tmp_path)
    informe = cargar_frescura(ruta, hoy=date(2027, 1, 1), umbral_dias=180)
    por_fuente = {f["fuente_url"]: f for f in informe["fuentes"]}
    antigua = por_fuente[vieja["fuente_url"]]
    nueva = por_fuente[reciente["fuente_url"]]
    assert antigua["registros"] == 1
    assert antigua["capturado_en_antiguo"] == "2025-01-01"
    assert antigua["capturado_en_reciente"] == "2025-01-01"
    assert antigua["desactualizada"] is True
    assert nueva["capturado_en_antiguo"] == "2027-01-01"
    assert nueva["desactualizada"] is False
    assert informe["desactualizadas"] == [vieja["fuente_url"]]


def test_umbral_configurable(tmp_path):
    ruta, vieja, reciente = _fixture_tarifas(tmp_path)
    informe = cargar_frescura(ruta, hoy=date(2027, 1, 1), umbral_dias=800)
    assert vieja["fuente_url"] not in informe["desactualizadas"]
    assert reciente["fuente_url"] not in informe["desactualizadas"]


def test_agrupa_varios_registros_de_la_misma_fuente():
    datos = {
        "tarifas": [
            {"fuente_url": "https://ejemplo.gob.es/norma", "capturado_en": "2025-03-01"},
            {"fuente_url": "https://ejemplo.gob.es/norma", "capturado_en": "2026-12-01"},
        ]
    }
    informe = informe_frescura(datos, hoy=date(2027, 1, 1), umbral_dias=180)
    fuente = informe["fuentes"][0]
    assert fuente["registros"] == 2
    assert fuente["capturado_en_antiguo"] == "2025-03-01"
    assert fuente["capturado_en_reciente"] == "2026-12-01"
    assert fuente["desactualizada"] is False


@pytest.mark.parametrize("campo", ["capturado_en", "fuente_url"])
def test_registro_sin_trazabilidad_invalida_el_informe(campo):
    registro = {"fuente_url": "https://ejemplo.gob.es/norma", "capturado_en": "2027-01-01"}
    sin_campo = {k: v for k, v in registro.items() if k != campo}
    with pytest.raises(FrescuraInvalidaError) as error:
        informe_frescura({"tarifas": [sin_campo]}, hoy=date(2027, 1, 1))
    assert campo in str(error.value)


def test_cli_informe_frescura_lee_fixture(tmp_path, capsys):
    ruta, vieja, _reciente = _fixture_tarifas(tmp_path)
    codigo = cli.main(
        ["informe-frescura", "--datos", str(ruta), "--umbral-dias", "180"]
    )
    assert codigo == 0
    datos = json.loads(capsys.readouterr().out)
    assert vieja["fuente_url"] in datos["desactualizadas"]


def test_ruta_web_informe_frescura_coherente_contar_tarifas():
    datos = json.loads(RUTA_TARIFAS.read_text(encoding="utf-8"))
    informe = _informe_frescura({})
    assert "fuentes" in informe and "desactualizadas" in informe
    assert sum(f["registros"] for f in informe["fuentes"]) == len(datos["tarifas"])


def test_ruta_web_informe_frescura_rechaza_umbral_negativo():
    with pytest.raises(ParametroInvalidoError):
        _informe_frescura({"umbral_dias": ["-5"]})
