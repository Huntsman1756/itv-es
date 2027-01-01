"""Extremo a extremo de la librería core desde su API pública.

Recorre con un fixture propio (``tests/fixtures/e2e_core/caso.json``) las tres
partes de la fase 2a: la próxima ITV (``caducidad``), la estación más cercana
por coordenadas (``busqueda``) y el ahorro con la provincia vecina más barata
(``comparador``), y comprueba el resultado compuesto completo.
"""

import json
from datetime import date
from pathlib import Path

from itv_es.core import busqueda, caducidad, comparador

CASO = json.loads(
    (Path(__file__).parent / "fixtures" / "e2e_core" / "caso.json").read_text(encoding="utf-8")
)


def test_flujo_core_completo_con_fixture_propio():
    vehiculo = CASO["vehiculo"]
    localizacion = CASO["localizacion"]
    consulta = CASO["comparacion"]
    esperado = CASO["esperado"]

    # Parte 1: próxima ITV del vehículo.
    itv = caducidad.proxima_itv(
        date.fromisoformat(vehiculo["fecha_primera_matriculacion"]),
        vehiculo["tipo_vehiculo"],
        date.fromisoformat(vehiculo["fecha_referencia"]),
        fecha_ultima_itv=date.fromisoformat(vehiculo["fecha_ultima_itv"]),
    )
    assert itv.fecha_proxima == date.fromisoformat(esperado["fecha_proxima"])
    assert itv.estado == esperado["estado_itv"]
    assert itv.tramo == esperado["tramo"]

    # Parte 2: estación más cercana por coordenadas (Haversine en km).
    cercanas = busqueda.buscar_cercanas(
        localizacion["lat"], localizacion["lon"], limite=localizacion["limite"]
    )
    assert len(cercanas) == localizacion["limite"]
    mas_cercana = cercanas[0]
    assert mas_cercana["id"] == esperado["estacion_mas_cercana"]
    assert mas_cercana["distancia_km"] == 0.0

    # Parte 3: ahorro frente a la provincia limítrofe más barata.
    resultado = comparador.comparar(
        consulta["provincia_o_cp"],
        consulta["tipo_vehiculo"],
        precio_local=consulta["precio_local"],
    )
    barata = resultado["vecina_mas_barata"]
    assert resultado["precio_local"] == esperado["precio_local"]
    assert barata["provincia"] == esperado["provincia_vecina"]
    assert barata["precio"] == esperado["precio_vecina"]
    assert resultado["ahorro_estimado"] == esperado["ahorro_estimado"]
    assert resultado["procedencia"]["local"]["id"] == esperado["procedencia_local"]
    assert barata["procedencia"]["id"] == esperado["procedencia_vecina"]
    assert resultado["estacion_cercana"] is None
    assert resultado["estacion_provincia"] is not None
    assert resultado["explicacion"]

    # Resultado compuesto: la estación más cercana localizada por coordenadas
    # está en la provincia consultada (la vecina más barata no publica
    # coordenadas) y la ITV calculada es posterior a la fecha de referencia.
    assert mas_cercana["provincia"] == resultado["provincia"]
    assert itv.fecha_proxima > date.fromisoformat(vehiculo["fecha_referencia"])
    compuesto = {
        "fecha_proxima": itv.fecha_proxima.isoformat(),
        "estado_itv": itv.estado,
        "tramo": itv.tramo,
        "estacion_mas_cercana": mas_cercana["id"],
        "provincia_vecina": barata["provincia"],
        "precio_local": resultado["precio_local"],
        "precio_vecina": barata["precio"],
        "ahorro_estimado": resultado["ahorro_estimado"],
        "procedencia_local": resultado["procedencia"]["local"]["id"],
        "procedencia_vecina": barata["procedencia"]["id"],
    }
    assert compuesto == esperado
