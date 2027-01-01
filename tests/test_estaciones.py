import json
from collections import Counter
from pathlib import Path

import pytest

from itv_es.data.estaciones import (
    CAMPOS_FUENTE_OBLIGATORIOS,
    COMUNIDAD_AUTONOMA_CATALUNA,
    FUENTE_URL_CATALUNA,
    EstacionInvalidaError,
    extraer_fichas,
    extraer_marcadores,
    recolectar_estaciones,
    recolectar_estaciones_aeca,
    serializar_dataset,
)

FIXTURES = Path(__file__).parent / "fixtures" / "itv_cataluna"
FIXTURE = FIXTURES / "estaciones.json"
CORRUPTO = FIXTURES / "corrupto.json"
CAPTURADO_EN = "2026-12-31"

DATASET = Path(__file__).resolve().parents[1] / "src" / "itv_es" / "data" / "estaciones.json"

AECA = Path(__file__).parent / "fixtures" / "itv_aeca"
AECA_INDICE = AECA / "indice.html"
AECA_FICHAS = AECA / "fichas.html"
AECA_CAPTURADO = "2027-01-01"

# Comunidades que cubre la parte 2 del dataset.
COMUNIDADES_PARTE_2 = ("Asturias", "Cantabria", "Galicia", "La Rioja", "Navarra", "País Vasco")

# Estaciones que publica el índice de AECA por comunidad en la fecha de captura.
CONTEO_AECA = {
    "Galicia": 26,
    "Asturias": 10,
    "Cantabria": 9,
    "País Vasco": 12,
    "Navarra": 10,
    "La Rioja": 9,
}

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


# Claves reales del dataset Socrata 7dyp-y4dd, tal como vienen en la captura del
# fixture (ver README.txt): un fixture con otro nombre de campo está mal.
CAMPOS_FUENTE_REALES = {
    "adre_a",
    "codi_municipi",
    "correu_electr_nic",
    "cp",
    "denominaci",
    "estaci",
    "geocoded_column",
    "horari_de_servei",
    "lat",
    "localitzador_a_google_maps",
    "long",
    "municipi",
    "operador",
    "serveis_territorials",
    "tel_atenc_public",
    "web",
}

# Fixture que rompe el esquema a propósito para probar la validación estricta.
FIXTURES_INVALIDOS_A_PROPOSITO = {CORRUPTO}


def _problemas_de_esquema(nombre, filas):
    """Campos que el recolector lee por nombre y faltan, o claves inventadas."""
    problemas = []
    for idx, fila in enumerate(filas):
        faltan = [campo for campo in CAMPOS_FUENTE_OBLIGATORIOS if campo not in fila]
        inventados = sorted(set(fila) - CAMPOS_FUENTE_REALES)
        if faltan:
            problemas.append(f"{nombre} fila {idx}: faltan campos reales {faltan}")
        if inventados:
            problemas.append(f"{nombre} fila {idx}: campos inexistentes {inventados}")
    return problemas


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


def test_fixtures_usan_los_campos_reales_de_la_fuente():
    rutas = sorted(FIXTURES.rglob("*.json"))
    assert FIXTURE in rutas and CORRUPTO in rutas
    for ruta in rutas:
        if ruta in FIXTURES_INVALIDOS_A_PROPOSITO:
            continue
        filas = json.loads(ruta.read_text(encoding="utf-8"))
        assert _problemas_de_esquema(ruta.name, filas) == []
        assert len(recolectar_estaciones(ruta, capturado_en=CAPTURADO_EN)) == len(filas)


def test_la_comprobacion_detecta_fixtures_con_campos_inventados():
    # El fixture malo conocido sí es detectado por la comprobación.
    corrupto = json.loads(CORRUPTO.read_text(encoding="utf-8"))
    assert _problemas_de_esquema(CORRUPTO.name, corrupto)

    filas = json.loads(FIXTURE.read_text(encoding="utf-8"))
    malo = [dict(fila) for fila in filas]
    malo[0]["municipio"] = malo[0].pop("municipi")  # nombre inventado por analogía
    problemas = _problemas_de_esquema(FIXTURE.name, malo)
    assert problemas
    assert "municipi" in problemas[0]
    assert "municipio" in problemas[1]
    with pytest.raises(EstacionInvalidaError, match="municipi"):
        recolectar_estaciones(malo, capturado_en=CAPTURADO_EN)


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


def test_idempotencia_aeca():
    primera = serializar_dataset(
        recolectar_estaciones_aeca(AECA_INDICE, AECA_FICHAS, capturado_en=AECA_CAPTURADO)
    )
    segunda = serializar_dataset(
        recolectar_estaciones_aeca(
            AECA_INDICE.read_text(encoding="utf-8"),
            AECA_FICHAS.read_text(encoding="utf-8"),
            capturado_en=AECA_CAPTURADO,
        )
    )
    assert primera == segunda

    estaciones = json.loads(primera)
    assert len(estaciones) == len(AECA_FICHAS.read_text(encoding="utf-8").splitlines())
    ids = [estacion["id"] for estacion in estaciones]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)
    assert {estacion["comunidad_autonoma"] for estacion in estaciones} == set(CONTEO_AECA)

    # El orden de las fichas no altera la salida.
    bloques = AECA_FICHAS.read_text(encoding="utf-8").splitlines()
    invertidas = serializar_dataset(
        recolectar_estaciones_aeca(
            AECA_INDICE, "\n".join(reversed(bloques)), capturado_en=AECA_CAPTURADO
        )
    )
    assert invertidas == primera

    por_id = {estacion["id"]: estacion for estacion in estaciones}
    # Sin addressRegion la provincia sale del código postal publicado.
    assert por_id["es-pv-itv-zarautz"]["provincia"] == "Guipúzcoa"
    assert por_id["es-nc-itv-huarte"]["provincia"] == "Navarra"
    # AECA publica addressRegion = Asturias para esta estación de Cantabria.
    assert por_id["es-cb-itv-maliano"]["provincia"] == "Cantabria"
    assert por_id["es-cb-itv-maliano"]["codigo_postal"] == "39600"


def test_dataset_esquema_y_orden():
    lineas = DATASET.read_text(encoding="utf-8").splitlines()
    assert lineas[0] == "[" and lineas[-1] == "]"
    registros = [json.loads(linea.rstrip(",")) for linea in lineas[1:-1]]
    # Un registro por línea, sin sangrado.
    assert len(lineas) == len(registros) + 2
    assert len(registros) == sum(CONTEO_AECA.values())

    for registro in registros:
        assert list(registro) == CAMPOS
        for campo in (
            "id",
            "nombre",
            "municipio",
            "provincia",
            "comunidad_autonoma",
            "fuente_url",
            "capturado_en",
        ):
            assert registro[campo] not in (None, "")
        assert registro["comunidad_autonoma"] in COMUNIDADES_PARTE_2
        assert registro["fuente_url"].startswith("https://www.aeca-itv.com/map-location/")

    ids = [registro["id"] for registro in registros]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)
    assert Counter(registro["comunidad_autonoma"] for registro in registros) == Counter(CONTEO_AECA)

    # El fichero incluye, byte a byte, los registros que produce el módulo.
    lineas_registros = {linea.rstrip(",") for linea in lineas[1:-1]}
    estaciones = recolectar_estaciones_aeca(
        AECA_INDICE, AECA_FICHAS, capturado_en=registros[0]["capturado_en"]
    )
    for estacion in estaciones:
        linea = json.dumps(estacion, ensure_ascii=False, separators=(",", ":"))
        assert linea in lineas_registros


def test_aeca_falla_si_falta_la_ficha_o_cambia_el_formato():
    indice = AECA_INDICE.read_text(encoding="utf-8")
    fichas = AECA_FICHAS.read_text(encoding="utf-8")

    # El índice publica una estación cuya ficha no llega: no se publica a medias.
    sin_ultima = "\n".join(fichas.splitlines()[:-1])
    with pytest.raises(EstacionInvalidaError, match="sin ficha"):
        recolectar_estaciones_aeca(indice, sin_ultima, capturado_en=AECA_CAPTURADO)

    # Código postal de otra comunidad autónoma que la etiqueta del índice.
    cp_ajeno = fichas.replace('"postalCode":"32500"', '"postalCode":"39600"')
    assert cp_ajeno != fichas
    with pytest.raises(EstacionInvalidaError, match="no pertenece a"):
        recolectar_estaciones_aeca(indice, cp_ajeno, capturado_en=AECA_CAPTURADO)

    # La fuente cambia de formato.
    with pytest.raises(EstacionInvalidaError, match="MapifyPro"):
        recolectar_estaciones_aeca("<html></html>", fichas, capturado_en=AECA_CAPTURADO)
    with pytest.raises(EstacionInvalidaError, match="LocalBusiness"):
        recolectar_estaciones_aeca(indice, "<html></html>", capturado_en=AECA_CAPTURADO)
    with pytest.raises(EstacionInvalidaError, match="fecha ISO"):
        recolectar_estaciones_aeca(indice, fichas, capturado_en="ayer")


def test_aeca_usa_los_campos_reales_de_la_fuente():
    # Claves reales del JSON-LD y del índice de AECA: un fixture con otro
    # nombre de campo estaría mal (lección del repo #18).
    nodo = extraer_fichas(AECA_FICHAS)[0]
    assert {"name", "telephone", "address", "geo", "parentOrganization", "url"} <= set(nodo)
    assert {"streetAddress", "postalCode", "addressLocality", "addressRegion"} <= set(nodo["address"])
    assert {"latitude", "longitude"} <= set(nodo["geo"])
    assert {"name"} <= set(nodo["parentOrganization"])

    marcador = extraer_marcadores(AECA_INDICE)[0]
    assert {"post_name", "post_title", "data_tags", "pin_city"} <= set(marcador)
    assert "63" in marcador["data_tags"]  # etiqueta de Galicia en el filtro del índice
