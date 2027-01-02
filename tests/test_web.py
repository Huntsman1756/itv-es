"""Tests del visor web local: endpoints JSON con http.client real."""

import http.client
import json
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import pytest

from itv_es import __version__
from itv_es.cli import main
from itv_es.web.server import ServidorWeb, build_handler


@pytest.fixture()
def servidor():
    httpd = ServidorWeb("127.0.0.1", 0)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    try:
        yield httpd.server_address[1]
    finally:
        httpd.shutdown()
        httpd.server_close()
        hilo.join(timeout=5)


def _get(puerto, ruta):
    conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
    try:
        conexion.request("GET", ruta)
        respuesta = conexion.getresponse()
        return respuesta.status, respuesta.getheader("Content-Type"), respuesta.read()
    finally:
        conexion.close()


def _get_json(puerto, ruta):
    estado, tipo, cuerpo = _get(puerto, ruta)
    return estado, tipo, json.loads(cuerpo.decode("utf-8"))


def test_build_handler_no_abre_puerto():
    manejador = build_handler()
    assert isinstance(manejador, type)


def test_cuando_devuelve_200_json(servidor):
    query = urlencode({"matricula": "1234ABC", "fecha_matriculacion": "2020-03-15"})
    estado, tipo, datos = _get_json(servidor, f"/api/cuando?{query}")
    assert estado == 200
    assert tipo == "application/json; charset=utf-8"
    assert datos["matricula"] == "1234ABC"
    assert datos["tipo_vehiculo"] == "turismo"
    assert datos["fecha_proxima"].startswith("2")
    assert datos["estado"]


def test_estaciones_devuelve_200_json(servidor):
    query = urlencode({"provincia": "Valencia"})
    estado, tipo, datos = _get_json(servidor, f"/api/estaciones?{query}")
    assert estado == 200
    assert tipo == "application/json; charset=utf-8"
    assert datos["total"] == len(datos["estaciones"]) > 0
    for estacion in datos["estaciones"]:
        assert estacion["enlace_cita"] is None
    query = urlencode({"provincia": "A Coruña"})
    estado, _tipo, datos = _get_json(servidor, f"/api/estaciones?{query}")
    assert estado == 200
    assert any(
        (e["enlace_cita"] or "").startswith("https://") for e in datos["estaciones"]
    )


def test_estaciones_comunidad_excluida_devuelve_no_incluida_con_motivo(servidor):
    cobertura = json.loads(
        (Path(__file__).resolve().parents[1] / "src" / "itv_es" / "data" / "cobertura.json")
        .read_text(encoding="utf-8")
    )
    motivos = {e["comunidad"]: e["motivo"] for e in cobertura if not e["incluida"]}
    for provincia in ("País Vasco", "Asturias"):
        query = urlencode({"provincia": provincia})
        estado, _tipo, datos = _get_json(servidor, f"/api/estaciones?{query}")
        assert estado == 200
        assert datos["estaciones"] == [] and datos["total"] == 0
        assert datos["sugerencias"] == [] and datos["fuente_url"] is None
        assert datos["no_incluida"]["comunidad"] == provincia
        assert datos["no_incluida"]["motivo"] == motivos[provincia]
        assert datos["no_incluida"]["texto"] == (
            f"{provincia}: no incluida (sin fuente oficial). {motivos[provincia]}"
        )


def test_pagina_lista_comunidades_excluidas_con_su_motivo(servidor):
    for ruta in ("/", "/estaciones"):
        estado, tipo, cuerpo = _get(servidor, ruta)
        assert estado == 200 and tipo == "text/html; charset=utf-8"
        html = cuerpo.decode("utf-8")
        assert "no incluida (sin fuente oficial)" in html
        assert "País Vasco" in html
        assert "sin listado oficial reutilizable" in html.lower()


def test_estaciones_fuente_url_es_la_de_los_registros_devueltos(servidor):
    query = urlencode({"provincia": "Castellón"})
    estado, _tipo, datos = _get_json(servidor, f"/api/estaciones?{query}")
    assert estado == 200
    assert datos["estaciones"]
    assert datos["fuente_url"] == datos["estaciones"][0]["fuente_url"]
    assert "abertos.xunta.gal" not in datos["fuente_url"]
    assert all(e["fuente_url"] == datos["fuente_url"] for e in datos["estaciones"])


def test_comparar_devuelve_200_json(servidor):
    query = urlencode({"provincia": "Valencia"})
    estado, tipo, datos = _get_json(servidor, f"/api/comparar?{query}")
    assert estado == 200
    assert tipo == "application/json; charset=utf-8"
    assert datos["provincia"] == "Valencia"
    assert "vecinas" in datos
    assert "vecinas_mas_caras" in datos
    assert datos["fuente_url"].startswith("https://")


def test_comparar_guadalajara_y_segovia_en_visor(servidor):
    query = urlencode({"provincia": "Guadalajara", "tipo_vehiculo": "turismo_diesel"})
    estado, _tipo, datos = _get_json(servidor, f"/api/comparar?{query}")
    assert estado == 200
    assert datos["vecinas"] == []
    assert datos["vecina_mas_barata"] is None
    assert "ya es la más barata de la zona" in datos["explicacion"]
    assert all(vecina["precio"] > datos["precio_local"]
               for vecina in datos["vecinas_mas_caras"])
    assert all(vecina["estacion_cercana"] is None
               for vecina in datos["vecinas_mas_caras"])
    assert all(vecina["estacion_provincia"] is not None
               for vecina in datos["vecinas_mas_caras"])

    query = urlencode({"provincia": "Segovia", "tipo_vehiculo": "turismo_gasolina"})
    estado, _tipo, datos = _get_json(servidor, f"/api/comparar?{query}")
    assert estado == 200
    assert [vecina["provincia"] for vecina in datos["vecinas"]] == ["Guadalajara"]
    assert datos["vecina_mas_barata"]["provincia"] == "Guadalajara"
    assert datos["ahorro_estimado"] == 6.2
    assert datos["estacion_cercana"] is None
    assert datos["estacion_provincia"]["provincia"] == "Guadalajara"
    assert "no incluyen el coste del desplazamiento" in datos["explicacion"]
    assert "no incluyen IVA/IGIC" in datos["explicacion"]


def test_estado_devuelve_200_json(servidor):
    estado, tipo, datos = _get_json(servidor, "/api/estado")
    assert estado == 200
    assert tipo == "application/json; charset=utf-8"
    assert datos["ok"] is True
    assert datos["version"] == __version__
    assert datos["datos"]["total_estaciones"] > 0


def test_cuando_sin_parametro_obligatorio_devuelve_400_json(servidor):
    estado, tipo, datos = _get_json(servidor, "/api/cuando?matricula=1234ABC")
    assert estado == 400
    assert tipo == "application/json; charset=utf-8"
    assert "error" in datos


def test_ruta_desconocida_devuelve_404_json(servidor):
    estado, tipo, datos = _get_json(servidor, "/no-existe")
    assert estado == 404
    assert tipo == "application/json; charset=utf-8"
    assert "error" in datos


def test_raiz_devuelve_html_con_calculadora(servidor):
    estado, tipo, cuerpo = _get(servidor, "/")
    assert estado == 200
    assert tipo == "text/html; charset=utf-8"
    html = cuerpo.decode("utf-8")
    assert b"itv-es" in cuerpo
    assert "¿Cuándo me toca la ITV?" in html
    assert "Fuente oficial" in html
    assert '<form id="form-cuando"' in html
    assert '<form id="form-estaciones"' in html
    assert '<form id="form-comparar"' in html
    assert "/api/cuando" in html
    assert "/api/estaciones" in html
    assert "/api/comparar" in html
    assert "Vecinas más caras" in html


def test_raiz_sin_recursos_ni_urls_externas(servidor):
    _, _, cuerpo = _get(servidor, "/")
    html = cuerpo.decode("utf-8")
    assert "http://" not in html
    assert "https://" not in html
    assert "<script src=" not in html
    assert "<link" not in html


def test_raiz_incluye_css_responsive_y_tema_oscuro(servidor):
    _, _, cuerpo = _get(servidor, "/")
    html = cuerpo.decode("utf-8")
    assert "@media (prefers-color-scheme: dark)" in html
    assert "@media (max-width: 480px)" in html
    assert ":focus-visible" in html


def _puerto_libre():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_cli_web_sirve_html_y_api_estado():
    puerto = _puerto_libre()
    hilo = threading.Thread(target=main, args=(["web", "--port", str(puerto)],), daemon=True)
    hilo.start()
    estado, tipo, cuerpo = None, None, None
    for _ in range(100):
        try:
            estado, tipo, cuerpo = _get(puerto, "/")
            break
        except OSError:
            time.sleep(0.05)
    assert estado == 200, "el servidor web no arrancó a tiempo"
    assert tipo == "text/html; charset=utf-8"
    assert "¿Cuándo me toca la ITV?" in cuerpo.decode("utf-8")
    estado_api, tipo_api, datos = _get_json(puerto, "/api/estado")
    assert estado_api == 200
    assert tipo_api == "application/json; charset=utf-8"
    assert datos["ok"] is True


def test_estaciones_html_conserva_telefono_y_marcado_sin_cita(servidor):
    estado, tipo, cuerpo = _get(servidor, "/estaciones")
    assert estado == 200 and tipo == "text/html; charset=utf-8"
    html = cuerpo.decode("utf-8")
    assert "Teléfono" in html
    assert 'querySelector("#bloque-listado-estaciones' not in html
    assert '<span class="sin-cita">Sin cita previa directa</span>' in html
    assert html.count("Sin cita previa directa") >= 2
