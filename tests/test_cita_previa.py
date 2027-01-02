"""Verificador de enlaces de cita previa con fixtures grabados (cero red)."""

import http.client
import json
import threading
from pathlib import Path

from itv_es.cli import main
from itv_es.core.cita_previa import VerificadorCitaPrevia, verificar_estaciones
from itv_es.web.server import ServidorWeb

FIXTURES = Path(__file__).parent / "fixtures" / "cita_previa"
DOMINIO = "https://itv.example"


def _fixture(nombre: str) -> str:
    return (FIXTURES / nombre).read_text(encoding="utf-8")


class DescargaGrabada:
    """Simula la red leyendo respuestas grabadas y anotando cada petición."""

    def __init__(
        self, paginas: dict[str, tuple[int, str, str]], robots: str = "robots_permite.txt"
    ):
        self.paginas = paginas
        self.robots = _fixture(robots)
        self.peticiones: list[str] = []

    def __call__(self, url: str) -> tuple[int, str, str]:
        self.peticiones.append(url)
        if url.endswith("/robots.txt"):
            return 200, url, self.robots
        if url in self.paginas:
            return self.paginas[url]
        return 404, url, ""


def _verificador(descarga, **opciones):
    return VerificadorCitaPrevia(descargar=descarga, espera=0, **opciones)


def test_enlace_ok_y_estacion_sin_url_cita():
    url = f"{DOMINIO}/cita-previa"
    descarga = DescargaGrabada({url: (200, url, _fixture("pagina_cita.html"))})
    resultados = verificar_estaciones(
        [{"id": "a", "url_cita": url}, {"id": "b", "url_cita": None}],
        descargar=descarga,
        espera=0,
    )
    assert [r.estado for r in resultados] == ["ok", "sin_cita"]
    assert resultados[1].url is None
    assert url in descarga.peticiones


def test_404_y_redireccion_a_portada_son_sin_cita():
    roto = f"{DOMINIO}/cita-previa/roto"
    redirigida = f"{DOMINIO}/cita-previa/antigua"
    descarga = DescargaGrabada(
        {
            redirigida: (200, f"{DOMINIO}/", _fixture("pagina_portada.html")),
        }
    )
    resultados = _verificador(descarga).verificar_estaciones(
        [{"id": "roto", "url_cita": roto}, {"id": "redirigida", "url_cita": redirigida}]
    )
    assert [r.estado for r in resultados] == ["sin_cita", "sin_cita"]
    assert resultados[1].url_final == f"{DOMINIO}/"


def test_robots_prohibido_da_error_sin_pedir_la_pagina():
    url = f"{DOMINIO}/cita-previa"
    descarga = DescargaGrabada(
        {url: (200, url, _fixture("pagina_cita.html"))}, robots="robots_prohibe.txt"
    )
    resultados = _verificador(descarga).verificar_estaciones([{"id": "a", "url_cita": url}])
    assert resultados[0].estado == "error"
    assert "robots.txt" in resultados[0].motivo
    assert url not in descarga.peticiones
    assert descarga.peticiones == [f"{DOMINIO}/robots.txt"]


def test_cache_evita_repetir_peticiones(tmp_path):
    url = f"{DOMINIO}/cita-previa"
    cache = tmp_path / "cache.json"
    paginas = {url: (200, url, _fixture("pagina_cita.html"))}

    primera = DescargaGrabada(paginas)
    r1 = _verificador(primera, cache_path=cache).verificar_estaciones(
        [{"id": "a", "url_cita": url}]
    )
    assert r1[0].estado == "ok"
    assert primera.peticiones.count(url) == 1

    segunda = DescargaGrabada(paginas)
    r2 = _verificador(segunda, cache_path=cache).verificar_estaciones(
        [{"id": "a", "url_cita": url}]
    )
    assert r2[0].estado == "ok"
    assert segunda.peticiones == []
    assert cache.exists()


def test_espaciado_entre_peticiones_al_mismo_dominio():
    url1 = f"{DOMINIO}/cita-previa/1"
    url2 = f"{DOMINIO}/cita-previa/2"
    descarga = DescargaGrabada(
        {
            url1: (200, url1, _fixture("pagina_cita.html")),
            url2: (200, url2, _fixture("pagina_cita.html")),
        }
    )
    esperas: list[float] = []
    verificador = VerificadorCitaPrevia(
        descargar=descarga,
        espera=2.0,
        dormir=esperas.append,
        ahora=lambda: 1000.0,
    )
    resultados = verificador.verificar_estaciones(
        [{"id": "1", "url_cita": url1}, {"id": "2", "url_cita": url2}]
    )
    assert [r.estado for r in resultados] == ["ok", "ok"]
    assert esperas and all(e == 2.0 for e in esperas)


def test_red_caida_da_error_y_no_lanza():
    def descarga_caida(url: str):
        raise OSError("sin conexión")

    resultados = _verificador(descarga_caida).verificar_estaciones(
        [{"id": "a", "url_cita": f"{DOMINIO}/cita-previa"}]
    )
    assert resultados[0].estado == "error"


def test_extremo_a_extremo_citas_dataset_cli_y_web(tmp_path, monkeypatch, capsys):
    """CLI con fixtures: deja null la estación sin cita y la web la marca."""
    datos = tmp_path / "datos"
    datos.mkdir()
    estaciones = json.loads(_fixture("estaciones_fixture.json"))
    (datos / "estaciones.json").write_text(
        json.dumps(estaciones, ensure_ascii=False), encoding="utf-8"
    )
    url_ok = f"{DOMINIO}/cita-previa"
    descarga = DescargaGrabada({url_ok: (200, url_ok, _fixture("pagina_cita.html"))})
    monkeypatch.setattr("itv_es.core.cita_previa._descargar_http", descarga)

    codigo = main(
        [
            "datos",
            "verificar-citas",
            "--datos",
            str(datos),
            "--cache",
            str(tmp_path / "cache.json"),
            "--espera",
            "0",
        ]
    )
    assert codigo == 0
    resumen = json.loads(capsys.readouterr().out)
    assert resumen["actualizadas"] == ["es-test-sin"]

    guardadas = json.loads((datos / "estaciones.json").read_text(encoding="utf-8"))
    por_id = {e["id"]: e for e in guardadas}
    assert por_id["es-test-sin"]["url_cita"] is None
    assert por_id["es-test-con"]["url_cita"] == url_ok

    import itv_es.web.server as servidor_mod

    monkeypatch.setattr(servidor_mod, "DIRECTORIO_DATOS", datos)
    httpd = ServidorWeb("127.0.0.1", 0)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    try:
        puerto = httpd.server_address[1]
        conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        try:
            conexion.request("GET", "/estaciones")
            respuesta = conexion.getresponse()
            html = respuesta.read().decode("utf-8")
            assert respuesta.status == 200
            assert '<span class="sin-cita">Sin cita previa directa</span>' in html
            assert f'href="{url_ok}"' in html

            conexion.request("GET", "/estaciones/con-cita")
            respuesta = conexion.getresponse()
            html_con_cita = respuesta.read().decode("utf-8")
            assert respuesta.status == 200
            assert "Cita previa" in html_con_cita
            assert f'href="{url_ok}"' in html_con_cita
            assert "Estación sin cita" not in html_con_cita
        finally:
            conexion.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        hilo.join(timeout=5)


def test_regenerar_con_verificacion_de_citas_aplica_el_verificador(tmp_path, monkeypatch, capsys):
    manifiesto = Path(__file__).parent / "fixtures" / "fuentes.json"

    def descarga(url: str):
        if url.endswith("/robots.txt"):
            return 200, url, _fixture("robots_permite.txt")
        if "cita-previa" in url:
            return 200, url, _fixture("pagina_cita.html")
        return 404, url, ""

    monkeypatch.setattr("itv_es.core.cita_previa._descargar_http", descarga)
    codigo = main(
        [
            "datos",
            "regenerar",
            "--fuente",
            str(manifiesto),
            "--salida",
            str(tmp_path),
            "--verificar-citas",
            "--cache",
            str(tmp_path / "cache.json"),
            "--espera",
            "0",
        ]
    )
    assert codigo == 0
    resumen = json.loads(capsys.readouterr().out)
    assert "es-ga-itv-coruna-sabon" in resumen["citas"]["actualizadas"]
    assert "es-ga-itv-allo" not in resumen["citas"]["actualizadas"]
    publicadas = {
        e["id"]: e
        for e in json.loads((tmp_path / "estaciones.json").read_text(encoding="utf-8"))
    }
    assert publicadas["es-ga-itv-coruna-sabon"]["url_cita"] is None
    assert publicadas["es-ga-itv-allo"]["url_cita"].startswith("https://")
