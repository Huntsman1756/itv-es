"""Extremo a extremo: de los fixtures de entrada al dataset publicado."""

import json
from pathlib import Path

from itv_es.cli import main

MANIFIESTO = Path(__file__).parent / "fixtures" / "fuentes.json"
REGISTROS_ESPERADOS = 81


def _regenerar(salida, capsys):
    codigo = main(["datos", "regenerar", "--fuente", str(MANIFIESTO), "--salida", str(salida)])
    return codigo, json.loads(capsys.readouterr().out)


def test_recoleccion_hasta_dataset_publicado(tmp_path, capsys):
    primera = tmp_path / "primera"
    codigo, resumen = _regenerar(primera, capsys)
    assert codigo == 0
    assert resumen == {"ok": True, "registros": REGISTROS_ESPERADOS, "salida": str(primera)}

    dataset = (primera / "estaciones.json").read_text(encoding="utf-8")
    registros = {registro["id"]: registro for registro in json.loads(dataset)}
    assert len(registros) == REGISTROS_ESPERADOS
    # Una estación publicada por fuente, con su provincia.
    assert registros["es-ct-b16"]["provincia"] == "Barcelona"
    assert registros["es-ct-b16"]["lat"] == 41.399458
    assert registros["es-vc-356"]["provincia"] == "Castellón"
    assert registros["es-ex-0602"]["provincia"] == "Badajoz"
    assert registros["es-ex-0602"]["municipio"] == "Badajoz"
    assert registros["es-ga-itv-ferrol"]["provincia"] == "A Coruña"
    assert registros["es-ri-2602"]["municipio"] == "Santo Domingo de la Calzada"
    assert registros["es-md-2814"]["provincia"] == "Madrid"
    # Solo la fuente gallega publica una URL de cita directa por estación.
    for registro in registros.values():
        if registro["comunidad_autonoma"] == "Galicia":
            assert registro["url_cita"].startswith("https://")
        else:
            assert registro["url_cita"] is None

    cobertura = json.loads((primera / "cobertura.json").read_text(encoding="utf-8"))
    por_id = {entrada["id"]: entrada for entrada in cobertura}
    assert por_id["es-an"]["incluida"] is False and por_id["es-an"]["motivo"]
    assert por_id["es-as"]["incluida"] is False and por_id["es-as"]["motivo"]
    assert por_id["es-ga"]["incluida"] is True and por_id["es-ga"]["registros"] == 26
    assert por_id["es-ct"]["incluida"] is True and por_id["es-ct"]["registros"] == 8

    # Segunda pasada: mismo dataset y misma cobertura, byte a byte.
    codigo, _ = _regenerar(tmp_path / "segunda", capsys)
    assert codigo == 0
    for fichero in ("estaciones.json", "cobertura.json"):
        assert (tmp_path / "segunda" / fichero).read_bytes() == (primera / fichero).read_bytes()

    # El fixture solo cubre parte de las provincias de sus comunidades incluidas:
    # el validador debe señalar esos huecos y fallar.
    assert main(["datos", "validar", "--datos", str(primera)]) == 2
    assert "sin estaciones" in capsys.readouterr().err


def test_comunidad_excluida_e_incluida_de_extremo_a_extremo(capsys):
    import http.client
    import threading
    from urllib.parse import urlencode

    from itv_es.web.server import ServidorWeb

    # Camino CLI: comunidad excluida con su motivo y código 0.
    codigo = main(["estaciones", "--comunidad", "Asturias"])
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "Asturias: no incluida (sin fuente oficial)" in salida
    datos_cli = json.loads(salida)
    assert datos_cli["no_incluida"]["motivo"] in salida
    assert "0 resultados" not in salida

    # Camino CLI: comunidad incluida con registros y su fuente oficial.
    assert main(["estaciones", "--comunidad", "La Rioja", "--limit", "50"]) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["no_incluida"] is None
    assert datos["total"] == len(datos["estaciones"]) > 0
    assert all(e["comunidad_autonoma"] == "La Rioja" for e in datos["estaciones"])
    assert datos["fuente_url"].startswith("https://datos.gob.es/")
    assert all(e["fuente_url"] == datos["fuente_url"] for e in datos["estaciones"])

    # Camino web: la API y la página sirven el mismo motivo.
    httpd = ServidorWeb("127.0.0.1", 0)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    try:
        puerto = httpd.server_address[1]
        conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        try:
            conexion.request("GET", "/api/estaciones?" + urlencode({"provincia": "Asturias"}))
            respuesta = conexion.getresponse()
            api = json.loads(respuesta.read().decode("utf-8"))
            assert respuesta.status == 200
            assert api["no_incluida"] == datos_cli["no_incluida"]

            conexion.request("GET", "/estaciones")
            respuesta = conexion.getresponse()
            html = respuesta.read().decode("utf-8")
            assert respuesta.status == 200
            assert "no incluida (sin fuente oficial)" in html
            assert "País Vasco" in html
            assert datos_cli["no_incluida"]["motivo"] in html
        finally:
            conexion.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        hilo.join(timeout=5)


def test_datos_validar_sobre_el_dataset_publicado(capsys):
    assert main(["datos", "validar"]) == 0
    resumen = json.loads(capsys.readouterr().out)
    assert resumen["ok"] is True and resumen["registros"] == 369
    assert "Comunitat Valenciana" in resumen["comunidades_incluidas"]
    assert "Andalucía" in resumen["comunidades_ausentes"]


def test_datos_validar_falla_con_dataset_invalido(tmp_path, capsys):
    (tmp_path / "estaciones.json").write_text('[{"id":"es-ct-x"}]', encoding="utf-8")
    (tmp_path / "cobertura.json").write_text("[]", encoding="utf-8")
    assert main(["datos", "validar", "--datos", str(tmp_path)]) == 2
    assert "campos" in capsys.readouterr().err
