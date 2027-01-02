import copy
import json
from pathlib import Path

from itv_es.data.esquema import (
    SCHEMA_VERSION,
    esquema_actual,
    validar_registros,
    verificar_compatibilidad,
)

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_ESTACIONES = FIXTURES / "cita_previa" / "estaciones_fixture.json"
FIXTURE_TARIFAS = FIXTURES / "tarifas" / "tarifas.json"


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
