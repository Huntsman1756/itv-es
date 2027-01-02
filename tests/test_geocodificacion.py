"""Geocodificación con CartoCiudad usando una respuesta grabada (cero red)."""

import json
from pathlib import Path

from itv_es.data.geocodificacion import geocodificar_estacion, geocodificar_estaciones

FIXTURES = Path(__file__).parent / "fixtures" / "geocodificacion"
FUENTE_ORIGINAL = (
    "https://datosabiertos.castillalamancha.es/conjunto-datos/"
    "estaciones-de-itv-autorizadas-en-el-territorio-de-castilla-la-mancha"
)


def _estacion():
    return {
        "id": "es-cm-4501",
        "nombre": "ITV 4501",
        "operador": "TÜV RHEINLAND IBERICA,S.A.",
        "direccion": "C/ Río Jarama 112",
        "codigo_postal": "45007",
        "municipio": "Toledo",
        "provincia": "Toledo",
        "comunidad_autonoma": "Castilla-La Mancha",
        "lat": None,
        "lon": None,
        "telefono": "925 230 063",
        "url_cita": None,
        "fuente_url": FUENTE_ORIGINAL,
        "capturado_en": "2027-01-01",
    }


def _descarga_grabada():
    cuerpo = (FIXTURES / "carto_ciudad_rio_jarama.json").read_text(encoding="utf-8")
    peticiones = []

    def descargar(url):
        peticiones.append(url)
        return cuerpo

    return descargar, peticiones


def test_geocodifica_estacion_sin_coordenadas_con_cartociudad():
    estacion = _estacion()
    descargar, peticiones = _descarga_grabada()

    resultado = geocodificar_estacion(estacion, descargar=descargar)

    assert resultado["lat"] == 39.874002
    assert resultado["lon"] == -3.946452
    assert resultado["geocodificado_fuente"] == "CartoCiudad"
    assert resultado["fuente_url"] == "https://www.cartociudad.es/geocoder/api/geocoder"
    assert resultado["motivo"] is None
    assert len(peticiones) == 1
    assert peticiones[0].startswith(
        "https://www.cartociudad.es/geocoder/api/geocoder/candidates?"
    )
    assert estacion["fuente_url"] == FUENTE_ORIGINAL
    assert estacion["lat"] is None and estacion["lon"] is None


def test_cartociudad_sin_resultados_deja_coordenadas_nulas_y_motivo():
    estacion = _estacion()

    resultado = geocodificar_estacion(estacion, descargar=lambda url: "[]")

    assert resultado["lat"] is None and resultado["lon"] is None
    assert resultado["geocodificado_fuente"] == "CartoCiudad"
    assert resultado["fuente_url"] == "https://www.cartociudad.es/geocoder/api/geocoder"
    assert resultado["motivo"] == "CartoCiudad no encontró la dirección"
    assert estacion["fuente_url"] == FUENTE_ORIGINAL


def test_cartociudad_caido_deja_coordenadas_nulas_y_motivo():
    def descargar(url):
        raise OSError("sin conexión")

    resultado = geocodificar_estacion(_estacion(), descargar=descargar)

    assert resultado["lat"] is None and resultado["lon"] is None
    assert "Error al consultar CartoCiudad" in resultado["motivo"]


def test_descarta_candidato_de_otra_provincia():
    cuerpo = json.dumps([
        {"province": "Madrid", "muni": "Madrid", "lat": 40.416775, "lng": -3.70379}
    ])

    resultado = geocodificar_estacion(_estacion(), descargar=lambda url: cuerpo)

    assert resultado["lat"] is None and resultado["lon"] is None
    assert "municipio y provincia" in resultado["motivo"]


def test_geocodificar_estaciones_solo_toca_las_sin_coordenadas():
    sin_coordenadas = _estacion()
    con_coordenadas = {**_estacion(), "id": "es-cm-4502", "lat": 39.5, "lon": -3.5}
    descargar, peticiones = _descarga_grabada()

    estaciones, resumen = geocodificar_estaciones(
        [sin_coordenadas, con_coordenadas], descargar=descargar
    )

    assert len(peticiones) == 1
    assert resumen["geocodificadas"] == ["es-cm-4501"]
    assert resumen["sin_resolver"] == {}
    assert resumen["fuente"] == "CartoCiudad"
    assert estaciones[1] is con_coordenadas
    geocodificada = estaciones[0]
    assert (geocodificada["lat"], geocodificada["lon"]) == (39.874002, -3.946452)
    assert geocodificada["geocodificado_fuente"] == "CartoCiudad"
    assert geocodificada["geocodificado_url"] == (
        "https://www.cartociudad.es/geocoder/api/geocoder"
    )
    assert geocodificada["fuente_url"] == FUENTE_ORIGINAL
    assert list(geocodificada)[: len(sin_coordenadas)] == list(sin_coordenadas)
    assert sin_coordenadas["lat"] is None and sin_coordenadas["lon"] is None


def test_geocodificar_estaciones_documenta_las_que_no_resuelven():
    estaciones, resumen = geocodificar_estaciones(
        [_estacion()], descargar=lambda url: "[]"
    )

    assert resumen["geocodificadas"] == []
    assert resumen["sin_resolver"] == {
        "es-cm-4501": "CartoCiudad no encontró la dirección"
    }
    assert estaciones[0]["lat"] is None and estaciones[0]["lon"] is None
    assert estaciones[0]["fuente_url"] == FUENTE_ORIGINAL
    assert "geocodificado_fuente" not in estaciones[0]
