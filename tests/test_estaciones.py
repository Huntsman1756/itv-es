import json
from pathlib import Path

import pytest

from itv_es.data.estaciones import (
    COMUNIDAD_AUTONOMA_CATALUNA,
    FUENTE_URL_CATALUNA,
    EstacionInvalidaError,
    recolectar_estaciones,
)

FIXTURES = Path(__file__).parent / "fixtures" / "itv_cataluna"
FIXTURE = FIXTURES / "estaciones.json"
CORRUPTO = FIXTURES / "corrupto.json"
CAPTURADO_EN = "2026-12-31"

CAMPOS = [
    "id",
    "nombre",
    "operador",
    "direccion",
    "codigo_postal",
    "municipio",
    "provincia",
    "comunidad_autonoma",
    "lat",
    "lon",
    "telefono",
    "url_cita",
    "fuente_url",
    "capturado_en",
]


def _serializar(estaciones):
    return json.dumps(estaciones, ensure_ascii=False)


def test_idempotencia():
    primera = _serializar(recolectar_estaciones(FIXTURE, capturado_en=CAPTURADO_EN))
    segunda = _serializar(
        recolectar_estaciones(FIXTURE.read_text(encoding="utf-8"), capturado_en=CAPTURADO_EN)
    )
    assert primera.encode("utf-8") == segunda.encode("utf-8")

    estaciones = json.loads(primera)
    assert len(estaciones) == 5
    assert [e["id"] for e in estaciones] == sorted(e["id"] for e in estaciones)
    assert [e["id"] for e in estaciones] == [
        "es-ct-b02",
        "es-ct-b03",
        "es-ct-b04",
        "es-ct-b05",
        "es-ct-b06",
    ]

    # El orden de origen no altera la salida.
    filas = json.loads(FIXTURE.read_text(encoding="utf-8"))
    invertida = _serializar(
        recolectar_estaciones(list(reversed(filas)), capturado_en=CAPTURADO_EN)
    )
    assert invertida == primera


def test_registro_normalizado_con_procedencia():
    estaciones = recolectar_estaciones(FIXTURE, capturado_en=CAPTURADO_EN)
    b02 = estaciones[0]
    assert list(b02) == CAMPOS
    assert b02 == {
        "id": "es-ct-b02",
        "nombre": "Badalona",
        "operador": "APPLUS ITV",
        "direccion": "Carrer INDÚSTRIA 427-449",
        "codigo_postal": "08918",
        "municipio": "Badalona",
        "provincia": "Barcelona",
        "comunidad_autonoma": COMUNIDAD_AUTONOMA_CATALUNA,
        "lat": 41.435358,
        "lon": 2.237464,
        "telefono": "902930200",
        "url_cita": None,
        "fuente_url": FUENTE_URL_CATALUNA,
        "capturado_en": CAPTURADO_EN,
    }


def test_falla_con_datos_incompletos():
    with pytest.raises(EstacionInvalidaError) as excinfo:
        recolectar_estaciones(CORRUPTO, capturado_en=CAPTURADO_EN)
    mensaje = str(excinfo.value)
    assert "B02" in mensaje
    assert "municipi" in mensaje


def test_falla_si_cambia_el_formato():
    with pytest.raises(EstacionInvalidaError, match="lista JSON no vacía"):
        recolectar_estaciones('{"data": []}', capturado_en=CAPTURADO_EN)
    with pytest.raises(EstacionInvalidaError, match="JSON"):
        recolectar_estaciones("{no es json", capturado_en=CAPTURADO_EN)

    filas = json.loads(FIXTURE.read_text(encoding="utf-8"))
    filas[0]["lat"] = "41,435"
    with pytest.raises(EstacionInvalidaError, match="microgrados"):
        recolectar_estaciones(filas, capturado_en=CAPTURADO_EN)


def test_falla_sin_coordenada_o_telefono():
    filas = json.loads(FIXTURE.read_text(encoding="utf-8"))
    sin_lat = [dict(fila) for fila in filas]
    del sin_lat[0]["lat"]
    with pytest.raises(EstacionInvalidaError) as excinfo:
        recolectar_estaciones(sin_lat, capturado_en=CAPTURADO_EN)
    mensaje = str(excinfo.value)
    assert "B02" in mensaje
    assert "índice 0" in mensaje
    assert "lat" in mensaje

    sin_telefono = [dict(fila) for fila in filas]
    sin_telefono[1]["tel_atenc_public"] = ""
    with pytest.raises(EstacionInvalidaError) as excinfo:
        recolectar_estaciones(sin_telefono, capturado_en=CAPTURADO_EN)
    mensaje = str(excinfo.value)
    assert "B03" in mensaje
    assert "índice 1" in mensaje
    assert "tel_atenc_public" in mensaje
