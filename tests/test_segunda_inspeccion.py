"""Tests del cálculo de segunda inspección por comunidad (RD 920/2017)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from itv_es.core.segunda_inspeccion import (
    ORIGEN_COMUNIDAD,
    ORIGEN_RD920_2017,
    PLAZO_GENERICO_DIAS,
    REGLAS,
    RESULTADO_GRAVE,
    RESULTADO_MUY_GRAVE,
    RESULTADO_NO_SUBSANABLE,
    ResultadoDesconocidoError,
    segunda_inspeccion,
)
from itv_es.data.tarifas import cargar_tarifas

FECHA = date(2027, 3, 10)


@pytest.mark.parametrize("comunidad", sorted(REGLAS))
def test_plazo_grave_por_comunidad(comunidad):
    regla = REGLAS[comunidad]
    res = segunda_inspeccion(comunidad, RESULTADO_GRAVE, FECHA)
    assert res.comunidad == comunidad
    assert res.origen == ORIGEN_COMUNIDAD
    assert res.plazo_dias == regla.plazo_grave_dias
    assert res.fecha_limite == FECHA + timedelta(days=regla.plazo_grave_dias)
    assert res.prohibida_circulacion is False


@pytest.mark.parametrize("comunidad", sorted(REGLAS))
def test_plazo_muy_grave_por_comunidad(comunidad):
    regla = REGLAS[comunidad]
    res = segunda_inspeccion(comunidad, RESULTADO_MUY_GRAVE, FECHA)
    assert res.plazo_dias == regla.plazo_muy_grave_dias
    assert res.fecha_limite == FECHA + timedelta(days=regla.plazo_muy_grave_dias)
    # RD 920/2017: con defectos muy graves el vehículo no puede circular.
    assert res.prohibida_circulacion is True


@pytest.mark.parametrize("comunidad", sorted(REGLAS))
def test_plazos_de_la_tabla_coinciden_con_el_dataset(comunidad):
    entrada = next(t for t in cargar_tarifas()["tarifas"] if t["id"] == comunidad)
    assert REGLAS[comunidad].plazo_grave_dias == entrada["segunda_inspeccion"]["plazo_dias"]
    assert REGLAS[comunidad].plazo_muy_grave_dias == entrada["segunda_inspeccion"]["plazo_dias"]


def test_toda_comunidad_del_dataset_tiene_regla():
    ids = {t["id"] for t in cargar_tarifas()["tarifas"]}
    assert ids == set(REGLAS)


def test_fecha_limite_se_mueve_con_la_fecha_de_inspeccion():
    otra = date(2027, 12, 20)
    assert segunda_inspeccion("cataluna", RESULTADO_GRAVE, otra).fecha_limite == (
        otra + timedelta(days=15)
    )


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Cataluña", "cataluna"),
        ("Cataluna", "cataluna"),
        ("  CASTILLA Y LEÓN ", "castilla-y-leon"),
        ("Comunidad de Madrid", "madrid"),
        ("illes balears", "illes-balears"),
        ("País Vasco", "pais-vasco"),
    ],
)
def test_nombres_y_tildes_resuelven_la_regla(entrada, esperado):
    assert segunda_inspeccion(entrada, RESULTADO_GRAVE, FECHA).comunidad == esperado


@pytest.mark.parametrize("comunidad", ["Narnia", "", "   ", "desconocida"])
def test_comunidad_desconocida_cae_al_plazo_generico(comunidad):
    res = segunda_inspeccion(comunidad, RESULTADO_GRAVE, FECHA)
    assert res.comunidad is None
    assert res.origen == ORIGEN_RD920_2017
    assert res.plazo_dias == PLAZO_GENERICO_DIAS
    assert res.fecha_limite == FECHA + timedelta(days=PLAZO_GENERICO_DIAS)


def test_comunidad_desconocida_muy_grave_cae_al_plazo_generico():
    res = segunda_inspeccion("Narnia", RESULTADO_MUY_GRAVE, FECHA)
    assert res.plazo_dias == PLAZO_GENERICO_DIAS
    assert res.prohibida_circulacion is True


@pytest.mark.parametrize("comunidad", ["cataluna", "Narnia"])
def test_resultado_no_subsanable_no_tiene_fecha_limite(comunidad):
    res = segunda_inspeccion(comunidad, RESULTADO_NO_SUBSANABLE, FECHA)
    assert res.resultado == RESULTADO_NO_SUBSANABLE
    assert res.fecha_limite is None
    assert res.plazo_dias is None
    assert res.prohibida_circulacion is True


def test_resultado_desconocido_falla():
    with pytest.raises(ResultadoDesconocidoError):
        segunda_inspeccion("cataluna", "leve", FECHA)
