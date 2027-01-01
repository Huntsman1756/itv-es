"""Verificador de enlaces de cita previa con fixtures grabados (cero red)."""

from pathlib import Path

from itv_es.core.cita_previa import VerificadorCitaPrevia, verificar_estaciones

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
