import json
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from itv_es.data.estaciones import (
    CAMPOS_FUENTE_OBLIGATORIOS,
    COMUNIDAD_AUTONOMA_CATALUNA,
    COMUNIDAD_DE_PROVINCIA,
    COMUNIDADES,
    FUENTE_URL_CATALUNA,
    EstacionInvalidaError,
    construir_cobertura,
    deduplicar_estaciones,
    extraer_fichas,
    extraer_marcadores,
    recolectar_desde_manifiesto,
    recolectar_estaciones,
    recolectar_estaciones_aeca,
    recolectar_estaciones_andalucia,
    recolectar_estaciones_aragon,
    recolectar_estaciones_baleares,
    recolectar_estaciones_canarias,
    recolectar_estaciones_castilla_la_mancha,
    recolectar_estaciones_castilla_leon,
    recolectar_estaciones_ceuta,
    recolectar_estaciones_extremadura,
    recolectar_estaciones_galicia,
    recolectar_estaciones_madrid,
    recolectar_estaciones_melilla,
    recolectar_estaciones_murcia,
    recolectar_estaciones_rioja,
    recolectar_estaciones_valencia,
    serializar_dataset,
    validar_dataset,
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

FIXTURES_DIR = Path(__file__).parent / "fixtures"
PARTE_3_CAPTURADO = "2027-01-01"

# Comunidades que salieron de AECA en la parte 2 y tienen fuente oficial.
COMUNIDADES_PARTE_2 = ("Galicia", "La Rioja")
CONTEO_PARTE_2 = {"Galicia": 26, "La Rioja": 8}
FUENTE_PREFIJO_PARTE_2 = {
    "Galicia": "https://abertos.xunta.gal/",
    "La Rioja": "https://datos.gob.es/es/catalogo/a17002943-estaciones-itv-autorizadas",
}
# Comunidades ex-AECA que se retiran por no tener fuente oficial reutilizable.
COMUNIDADES_EX_AECA_SIN_FUENTE = ("Asturias", "Cantabria", "Navarra", "País Vasco")
GALICIA = FIXTURES_DIR / "itv_galicia" / "estaciones.csv"
RIOJA = FIXTURES_DIR / "itv_rioja" / "estaciones.geojson"

# Estaciones que publica el índice de AECA por comunidad en la fecha de captura.
CONTEO_AECA = {
    "Galicia": 26,
    "Asturias": 10,
    "Cantabria": 9,
    "País Vasco": 12,
    "Navarra": 10,
    "La Rioja": 9,
}

PARTE_3 = {
    "Castilla y León": (
        "itv_castilla_leon/estaciones.csv", recolectar_estaciones_castilla_leon, "es-cl-",
        "https://analisis.datosabiertos.jcyl.es/",
    ),
    "Aragón": (
        "itv_aragon/estaciones.html", recolectar_estaciones_aragon, "es-ar-",
        "https://www.aragon.es/-/itv-",
    ),
    "Castilla-La Mancha": (
        "itv_castilla_la_mancha/estaciones.csv", recolectar_estaciones_castilla_la_mancha,
        "es-cm-", "https://datosabiertos.castillalamancha.es/",
    ),
    "Comunidad de Madrid": (
        "itv_madrid/estaciones.html", recolectar_estaciones_madrid, "es-md-",
        "https://www.comunidad.madrid/",
    ),
}
# Comunidades de la última parte (Cataluña, C. Valenciana y Extremadura).
PARTE_3_FINAL = {
    "Cataluña": ("itv_cataluna/estaciones.csv", recolectar_estaciones, "es-ct-", 8,
                 "https://analisi.transparenciacatalunya.cat/"),
    "Comunitat Valenciana": ("itv_valencia/estaciones.json", recolectar_estaciones_valencia,
                             "es-vc-", 8, "https://dadesobertes.gva.es/"),
    "Extremadura": ("itv_extremadura/estaciones.xlsx", recolectar_estaciones_extremadura,
                    "es-ex-", 7, "https://www.juntaex.es/"),
}
CONTEO_PARTE_3_FINAL = {"Cataluña": 50, "Comunitat Valenciana": 43, "Extremadura": 22}
COMUNIDADES_PARTE_3 = tuple(PARTE_3)
CONTEO_PARTE_3 = {
    "Castilla y León": 41, "Aragón": 35, "Castilla-La Mancha": 60, "Comunidad de Madrid": 84,
}
FUENTE_PREFIJO_PARTE_3 = {comunidad: datos[3] for comunidad, datos in PARTE_3.items()}
FUENTE_PREFIJO_FINAL = {comunidad: datos[4] for comunidad, datos in PARTE_3_FINAL.items()}
CAMPOS_OBLIGATORIOS = (
    "id", "nombre", "municipio", "provincia", "comunidad_autonoma", "fuente_url", "capturado_en",
)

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
    assert len(registros) == (
        sum(CONTEO_PARTE_2.values())
        + sum(CONTEO_PARTE_3.values())
        + sum(CONTEO_PARTE_3_FINAL.values())
        + sum(CONTEO_PARTE_2_DE_4.values())
        + sum(CONTEO_PARTE_3_DE_4.values())
    )

    geocodificados = 0
    for registro in registros:
        # Esquema 2.1: lat/lon opcionales y, si se geocodificó, la procedencia
        # de CartoCiudad al final del registro sin pisar la fuente original.
        assert list(registro)[: len(CAMPOS)] == CAMPOS
        extras = list(registro)[len(CAMPOS):]
        assert extras in ([], ["geocodificado_fuente", "geocodificado_url"])
        if extras:
            geocodificados += 1
            assert registro["geocodificado_fuente"] == "CartoCiudad"
            assert registro["geocodificado_url"].startswith("https://www.cartociudad.es/")
            assert registro["lat"] is not None and registro["lon"] is not None
        for campo in CAMPOS_OBLIGATORIOS:
            assert registro[campo] not in (None, "")
        comunidad = registro["comunidad_autonoma"]
        assert comunidad in (*COMUNIDADES_PARTE_2, *COMUNIDADES_PARTE_3, *PARTE_3_FINAL,
                              *FUENTE_PREFIJO_PARTE_2_DE_4, *COMUNIDADES_PARTE_3_DE_4)
        assert "aeca-itv.com" not in registro["fuente_url"]
        prefijo = {**FUENTE_PREFIJO_PARTE_2, **FUENTE_PREFIJO_PARTE_3,
                   **FUENTE_PREFIJO_FINAL, **FUENTE_PREFIJO_PARTE_2_DE_4,
                   **FUENTE_PREFIJO_PARTE_3_DE_4}[comunidad]
        assert registro["fuente_url"].startswith(prefijo)

    ids = [registro["id"] for registro in registros]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)
    # El dataset regenerado incluye estaciones geocodificadas por CartoCiudad.
    assert geocodificados > 0
    conteo = Counter(CONTEO_PARTE_2)
    conteo.update(CONTEO_PARTE_3)
    conteo.update(CONTEO_PARTE_3_FINAL)
    conteo.update(CONTEO_PARTE_2_DE_4)
    conteo.update(CONTEO_PARTE_3_DE_4)
    assert Counter(registro["comunidad_autonoma"] for registro in registros) == conteo

    # El fichero incluye, byte a byte, los registros de las fuentes oficiales.
    lineas_registros = {linea.rstrip(",") for linea in lineas[1:-1]}
    capturado = registros[0]["capturado_en"]
    estaciones = [
        *recolectar_estaciones_galicia(GALICIA, capturado_en=capturado),
        *recolectar_estaciones_rioja(RIOJA, capturado_en=capturado),
    ]
    for estacion in estaciones:
        linea = json.dumps(estacion, ensure_ascii=False, separators=(",", ":"))
        assert linea in lineas_registros


def _parte_3(comunidad):
    ruta, recolectar = PARTE_3[comunidad][:2]
    return recolectar(FIXTURES_DIR / ruta, capturado_en=PARTE_3_CAPTURADO)


def test_fuentes_parte_3_esquema_orden_y_comunidades():
    for comunidad, (_, _, prefijo, _) in PARTE_3.items():
        estaciones = _parte_3(comunidad)
        ids = [e["id"] for e in estaciones]
        assert len(estaciones) == 6 and ids == sorted(ids) and len(set(ids)) == 6
        for e in estaciones:
            assert list(e) == CAMPOS
            assert all(e[c] not in (None, "") for c in CAMPOS_OBLIGATORIOS)
            assert e["comunidad_autonoma"] == comunidad and e["id"].startswith(prefijo)
            assert e["capturado_en"] == PARTE_3_CAPTURADO


def test_fixtures_parte_3_usan_campos_reales():
    cyl = (FIXTURES_DIR / PARTE_3["Castilla y León"][0]).read_text(encoding="utf-8-sig")
    clm = (FIXTURES_DIR / PARTE_3["Castilla-La Mancha"][0]).read_bytes().decode("latin-1")
    assert {"codigo_de_estacion", "localidad"} <= set(cyl.splitlines()[0].split(";"))
    assert {"CODIGO", "SOCIEDAD", "DIRECCIÓN"} <= set(clm.splitlines()[0].split(";"))
    for comunidad, marcas in (
        ("Comunidad de Madrid", ("A continuación, se incluye un listado", "<br>")),
        ("Aragón", ('rel="canonical"', "Estación número", "Empresa")),
    ):
        texto = (FIXTURES_DIR / PARTE_3[comunidad][0]).read_text(encoding="utf-8")
        assert all(marca in texto for marca in marcas)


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



DATOS = Path(__file__).resolve().parents[1] / "src" / "itv_es" / "data"
MANIFIESTO = FIXTURES_DIR / "fuentes.json"
COMUNIDADES_AUSENTES = {"Asturias", "Cantabria", "Navarra", "País Vasco"}
CONTEO_PARTE_2_DE_4 = {"Andalucía": 8, "Canarias": 2, "Illes Balears": 1}
FUENTE_PREFIJO_PARTE_2_DE_4 = {
    "Andalucía": "https://www.veiasa.es/",
    "Canarias": "https://www.gobiernodecanarias.org/",
    "Illes Balears": "https://www.conselldemallorca.es/",
}
# Estaciones de Murcia, Ceuta y Melilla publicadas en la parte 3 de 4 (#90).
COMUNIDADES_PARTE_3_DE_4 = ("Región de Murcia", "Ceuta", "Melilla")
CONTEO_PARTE_3_DE_4 = {"Región de Murcia": 1, "Ceuta": 1, "Melilla": 2}
FUENTE_PREFIJO_PARTE_3_DE_4 = {
    "Región de Murcia": "https://mui.carm.es/",
    "Ceuta": "https://www.itevelesa.com/",
    "Melilla": "https://melilla.ivesur.es/",
}


def _parte_3_final(comunidad):
    ruta, recolectar = PARTE_3_FINAL[comunidad][:2]
    return recolectar(FIXTURES_DIR / ruta, capturado_en=PARTE_3_CAPTURADO)


def test_fuentes_parte_3_final_normalizan_y_ordenan():
    for comunidad, (_, _, prefijo, esperadas, _) in PARTE_3_FINAL.items():
        estaciones = _parte_3_final(comunidad)
        ids = [e["id"] for e in estaciones]
        assert len(estaciones) == esperadas and ids == sorted(ids) and len(set(ids)) == esperadas
        for e in estaciones:
            assert list(e) == CAMPOS and e["id"].startswith(prefijo)
            assert all(e[c] not in (None, "") for c in CAMPOS_OBLIGATORIOS)
            assert e["comunidad_autonoma"] == comunidad


def test_cataluna_csv_puntos_de_millar_y_ceros_perdidos():
    estaciones = {e["id"]: e for e in _parte_3_final("Cataluña")}
    # En el CSV, 41.399.458 son 41399458 microgrados (41,399458).
    assert estaciones["es-ct-b16"]["lat"] == 41.399458
    assert estaciones["es-ct-b16"]["lon"] == 2.163486
    assert estaciones["es-ct-b16"]["telefono"] is None  # la fuente no lo publica
    # La fuente pierde ceros finales (413.028 es 41,302800): manda el enlace del mapa.
    assert estaciones["es-ct-b07"]["lat"] == 41.3028
    assert estaciones["es-ct-b07"]["lon"] == 2.019474


def test_valencia_extremadura_y_fixtures_usan_campos_reales():
    valencia = {e["id"]: e for e in _parte_3_final("Comunitat Valenciana")}
    assert valencia["es-vc-356"]["provincia"] == "Castellón"
    assert valencia["es-vc-356"]["codigo_postal"] == "12006"
    assert valencia["es-vc-354"]["municipio"] == "Pilar de la Horadada"
    assert valencia["es-vc-354"]["codigo_postal"] is None  # la fuente publica 0
    assert valencia["es-vc-354"]["telefono"] is None
    recurso = json.loads((FIXTURES_DIR / PARTE_3_FINAL["Comunitat Valenciana"][0]).read_text())
    assert list(recurso) == ["data"] and set(recurso["data"][0]) == {
        "tipo_estacion", "provincia", "municipio", "cp", "direccion", "num_estacion",
        "horarios", "email"}

    extremadura = {e["id"]: e for e in _parte_3_final("Extremadura")}
    assert extremadura["es-ex-0602"]["direccion"] == (
        "Polígono Industrial El Nevero, Avda. Miguel Fabra, s/n")
    assert extremadura["es-ex-0602"]["telefono"] == "924 01 37 06 / 924 01 37 07"
    assert extremadura["es-ex-1009"]["provincia"] == "Cáceres"
    # El CP de Almendralejo solo aparece en la fila de su estación móvil adscrita.
    assert extremadura["es-ex-0607"]["municipio"] == "Almendralejo"
    assert extremadura["es-ex-0607"]["codigo_postal"] == "06200"
    # Las estaciones móviles adscritas no tienen dirección ni teléfono propios.
    assert not {"es-ex-0652", "es-ex-0656", "es-ex-0654"} & set(extremadura)

    with zipfile.ZipFile(FIXTURES_DIR / PARTE_3_FINAL["Extremadura"][0]) as libro:
        hoja = libro.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert all(c in hoja for c in ("NOMBRE", "GESTIÓN", "Nº ESTACIÓN", "DIRECCIÓN"))
    cabecera = (FIXTURES_DIR / PARTE_3_FINAL["Cataluña"][0]).read_text(encoding="utf-8")
    assert '"Estació","Denominació"' in cabecera
    assert '"Localitzador a Google Maps"' in cabecera


def test_cobertura_publicada_ordenada_y_con_motivos():
    cobertura = json.loads((DATOS / "cobertura.json").read_text(encoding="utf-8"))
    ids = [entrada["id"] for entrada in cobertura]
    assert ids == sorted(ids) and len(set(ids)) == len(ids) == 19
    ausentes = {e["comunidad"]: e["motivo"] for e in cobertura if not e["incluida"]}
    assert set(ausentes) == COMUNIDADES_AUSENTES and all(ausentes.values())
    incluidas = {e["comunidad"]: e["registros"] for e in cobertura if e["incluida"]}
    assert incluidas == {**incluidas, **CONTEO_PARTE_3_FINAL, **CONTEO_PARTE_2_DE_4,
                         **CONTEO_PARTE_3_DE_4}


def test_manifiesto_llama_a_todas_las_fuentes():
    estaciones = recolectar_desde_manifiesto(MANIFIESTO)
    comunidades = Counter(e["comunidad_autonoma"] for e in estaciones)
    assert set(comunidades) == {c[0] for c in COMUNIDADES.values()} - COMUNIDADES_AUSENTES
    for comunidad, (_, _, _, esperadas, _) in PARTE_3_FINAL.items():
        assert comunidades[comunidad] == esperadas
    assert comunidades["Castilla-La Mancha"] == 6 and comunidades["Aragón"] == 6
    assert {c: comunidades[c] for c in COMUNIDADES_PARTE_2} == CONTEO_PARTE_2
    ids = [e["id"] for e in estaciones]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    validar_dataset(estaciones, construir_cobertura(estaciones))


def test_manifiesto_falla_si_falta_una_fuente(tmp_path):
    datos = json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    del datos["fuentes"]["extremadura"]
    ruta = tmp_path / "fuentes.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    with pytest.raises(EstacionInvalidaError, match="Faltan fuentes"):
        recolectar_desde_manifiesto(ruta)


def test_validar_dataset_detecta_dataset_invalido():
    estaciones = recolectar_desde_manifiesto(MANIFIESTO)
    cobertura = construir_cobertura(estaciones)
    with pytest.raises(EstacionInvalidaError, match="ordenado"):
        validar_dataset(list(reversed(estaciones)), cobertura)
    with pytest.raises(EstacionInvalidaError, match="duplicado"):
        validar_dataset(estaciones + [estaciones[0]], cobertura)
    sin_url_cita = [{k: v for k, v in estaciones[0].items() if k != "url_cita"}, *estaciones[1:]]
    with pytest.raises(EstacionInvalidaError, match="campos"):
        validar_dataset(sin_url_cita, cobertura)
    sin_motivo = [dict(e, motivo=None) if not e["incluida"] else e for e in cobertura]
    with pytest.raises(EstacionInvalidaError, match="motivo"):
        validar_dataset(estaciones, sin_motivo)


def test_galicia_y_rioja_usan_campos_reales_de_su_fuente():
    cabecera = GALICIA.read_bytes().decode("latin-1").splitlines()[0].split(";")
    assert cabecera == [
        "NOME DA ESTACIÓN", "ENDEREZO", "CONCELLO", "CÓDIGO POSTAL", "PROVINCIA", "TELÉFONO",
        "HORARIO", "SOLICITUDE DE CITA PREVIA", "CORREO ELECTRÓNICO", "COORDENADAS GMAPS"]

    galicia = {
        e["id"]: e for e in recolectar_estaciones_galicia(GALICIA, capturado_en=PARTE_3_CAPTURADO)
    }
    assert len(galicia) == CONTEO_PARTE_2["Galicia"]
    assert galicia["es-ga-itv-coruna-sabon"]["provincia"] == "A Coruña"
    # 43° 18.856' en grados y minutos decimales; Nigrán publica decimales directos.
    assert galicia["es-ga-itv-espirito-santo"]["lat"] == 43.314267
    assert galicia["es-ga-itv-nigran"]["lat"] == 42.135887
    assert galicia["es-ga-itv-nigran"]["lon"] == -8.788971
    assert galicia["es-ga-itv-nigran"]["telefono"] is None  # la fuente no lo publica
    assert galicia["es-ga-itv-allo"]["url_cita"].startswith("https://www.sycitv.com/")
    assert all(e["operador"] is None for e in galicia.values())  # no publicado
    assert all(e["fuente_url"].startswith(FUENTE_PREFIJO_PARTE_2["Galicia"])
               for e in galicia.values())

    propiedades = json.loads(RIOJA.read_text(encoding="utf-8"))["features"][0]["properties"]
    assert {"Identificador", "Estacion", "Nombre", "Direccion", "Municipio"} <= set(propiedades)
    rioja = {
        e["id"]: e for e in recolectar_estaciones_rioja(RIOJA, capturado_en=PARTE_3_CAPTURADO)
    }
    assert len(rioja) == CONTEO_PARTE_2["La Rioja"]
    assert rioja["es-ri-2602"]["municipio"] == "Santo Domingo de la Calzada"
    assert rioja["es-ri-2602"]["operador"] == "OCA INSPECCION TECNICA DE VEHICULOS, S.A."
    assert rioja["es-ri-2602"]["lat"] == 42.4437 and rioja["es-ri-2602"]["lon"] == -2.9663
    assert rioja["es-ri-2602"]["codigo_postal"] is None  # la fuente no lo publica
    assert rioja["es-ri-2602"]["telefono"] is None
    assert all(e["fuente_url"] == FUENTE_PREFIJO_PARTE_2["La Rioja"] for e in rioja.values())


def test_ningun_registro_publicado_menciona_aeca():
    texto = DATASET.read_text(encoding="utf-8")
    assert "aeca-itv.com" not in texto.lower()
    for registro in json.loads(texto):
        assert "aeca-itv.com" not in json.dumps(registro, ensure_ascii=False).lower()


def test_comunidad_excluida_devuelve_lista_vacia_sin_filtrar_la_fuente_retirada():
    from itv_es.mcp_server import itv_estaciones_cerca

    publicadas = {e["comunidad_autonoma"] for e in json.loads(DATASET.read_text("utf-8"))}
    for comunidad in COMUNIDADES_EX_AECA_SIN_FUENTE:
        assert comunidad not in publicadas
        resultado = itv_estaciones_cerca(provincia=comunidad, limite=50)
        assert resultado["estaciones"] == [] and resultado["total"] == 0
        assert "aeca-itv.com" not in json.dumps(resultado, ensure_ascii=False).lower()


# Comunidades sin cobertura: fixture grabado en el formato real de cada fuente.
COMUNIDADES_SIN_COBERTURA = {
    "Andalucía": ("itv_andalucia/estaciones.html", recolectar_estaciones_andalucia, "es-an-",
                  "https://www.veiasa.es/itv/estaciones-itv/estaciones-fijas"),
    "Canarias": (
        "itv_canarias/estaciones.json", recolectar_estaciones_canarias, "es-cn-",
        "https://www.gobiernodecanarias.org/industria/temas/itv/Estaciones_ITV/itv_canarias.json",
    ),
    "Illes Balears": ("itv_baleares/estaciones.html", recolectar_estaciones_baleares, "es-ib-",
                      "https://www.conselldemallorca.es/itv"),
    "Región de Murcia": ("itv_murcia/estaciones.html", recolectar_estaciones_murcia, "es-mc-",
                         "https://mui.carm.es/web/mui/listado-de-estaciones-itv-autorizadas"),
    "Ceuta": ("itv_ceuta/estaciones.html", recolectar_estaciones_ceuta, "es-ce-",
              "https://www.itevelesa.com/es/nuestras-estaciones/itv-ceuta"),
    "Melilla": ("itv_melilla/estaciones.html", recolectar_estaciones_melilla, "es-ml-",
                "https://melilla.ivesur.es/?page_id=247"),
}


def _comprobar_comunidad(comunidad):
    ruta, recolectar, prefijo, fuente_url = COMUNIDADES_SIN_COBERTURA[comunidad]
    estaciones = recolectar(FIXTURES_DIR / ruta, capturado_en=CAPTURADO_EN)
    assert estaciones
    ids = [e["id"] for e in estaciones]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    for estacion in estaciones:
        assert list(estacion) == CAMPOS
        assert all(estacion[c] not in (None, "") for c in CAMPOS_OBLIGATORIOS)
        assert estacion["comunidad_autonoma"] == comunidad
        assert estacion["id"].startswith(prefijo)
        assert estacion["fuente_url"] == fuente_url
        assert estacion["capturado_en"] == CAPTURADO_EN
        assert estacion["provincia"]
    return estaciones


def test_recolectar_estaciones_andalucia():
    estaciones = _comprobar_comunidad("Andalucía")
    assert {e["provincia"] for e in estaciones} == {
        "Almería", "Cádiz", "Córdoba", "Granada", "Huelva", "Jaén", "Málaga", "Sevilla"
    }
    antequera = next(e for e in estaciones if e["id"] == "es-an-5116969")
    assert antequera["municipio"] == "Antequera" and antequera["codigo_postal"] == "29200"
    assert antequera["lat"] == 37.038465 and antequera["lon"] == -4.530294


def test_recolectar_estaciones_canarias():
    estaciones = _comprobar_comunidad("Canarias")
    assert {e["provincia"] for e in estaciones} == {"Las Palmas", "Santa Cruz de Tenerife"}


def test_recolectar_estaciones_baleares():
    estaciones = _comprobar_comunidad("Illes Balears")
    assert estaciones[0]["municipio"] == "Inca"
    assert estaciones[0]["lat"] == 39.72457 and estaciones[0]["lon"] == 2.92099


def test_recolectar_estaciones_murcia():
    estaciones = _comprobar_comunidad("Región de Murcia")
    assert estaciones[0]["municipio"] == "Lorquí"


def test_recolectar_estaciones_ceuta():
    estaciones = _comprobar_comunidad("Ceuta")
    assert estaciones[0]["municipio"] == "Ceuta" and estaciones[0]["lat"] == 35.876197


def test_recolectar_estaciones_melilla():
    estaciones = _comprobar_comunidad("Melilla")
    assert {e["id"] for e in estaciones} == {"es-ml-5201", "es-ml-5202"}


def test_estaciones_comunidad_falla_si_el_cp_no_es_de_la_comunidad():
    datos = (FIXTURES_DIR / COMUNIDADES_SIN_COBERTURA["Canarias"][0]).read_text("utf-8")
    with pytest.raises(EstacionInvalidaError, match="CP fuera de Canarias"):
        recolectar_estaciones_canarias(datos.replace("38900", "28001"),
                                       capturado_en=CAPTURADO_EN)


# Dataset publicado con las estaciones de Andalucía, Canarias y Baleares (#89).
COMUNIDADES_PARTE_2_DE_4 = ("Andalucía", "Canarias", "Illes Balears")


def _nuevas_parte_2():
    estaciones = []
    for comunidad in COMUNIDADES_PARTE_2_DE_4:
        ruta, recolectar, _, _ = COMUNIDADES_SIN_COBERTURA[comunidad]
        estaciones += recolectar(FIXTURES_DIR / ruta, capturado_en=PARTE_3_CAPTURADO)
    return estaciones


def test_dataset_publicado_cubre_cada_provincia_de_andalucia_canarias_y_baleares():
    estaciones = json.loads(DATASET.read_text(encoding="utf-8"))
    por_comunidad = {}
    for estacion in estaciones:
        por_comunidad.setdefault(estacion["comunidad_autonoma"], []).append(estacion)
    for comunidad in COMUNIDADES_PARTE_2_DE_4:
        provincias = {p for p, c in COMUNIDAD_DE_PROVINCIA.items() if c == comunidad}
        presentes = {e["provincia"] for e in por_comunidad.get(comunidad, [])}
        assert presentes == provincias, comunidad
    for estacion in _nuevas_parte_2():
        assert estacion["id"] in {e["id"] for e in estaciones}
        assert estacion["fuente_url"].startswith("https://") and estacion["capturado_en"]


def _nuevas_parte_3_de_4():
    estaciones = []
    for comunidad in COMUNIDADES_PARTE_3_DE_4:
        ruta, recolectar, _, _ = COMUNIDADES_SIN_COBERTURA[comunidad]
        estaciones += recolectar(FIXTURES_DIR / ruta, capturado_en=PARTE_3_CAPTURADO)
    return estaciones


def test_dataset_publicado_incluye_murcia_ceuta_y_melilla():
    estaciones = json.loads(DATASET.read_text(encoding="utf-8"))
    conteo = Counter(e["comunidad_autonoma"] for e in estaciones)
    assert conteo["Región de Murcia"] >= 1
    assert conteo["Ceuta"] >= 1 and conteo["Melilla"] >= 1
    por_id = {e["id"]: e for e in estaciones}
    for estacion in _nuevas_parte_3_de_4():
        publicada = por_id[estacion["id"]]
        assert publicada["fuente_url"].startswith("https://")
        assert publicada["capturado_en"]


def test_las_estaciones_nuevas_son_buscables_por_municipio_y_codigo_postal():
    from itv_es.core.busqueda import buscar

    for estacion in _nuevas_parte_3_de_4():
        por_municipio = {e["id"] for e in buscar(estacion["municipio"])}
        por_cp = {e["id"] for e in buscar(estacion["codigo_postal"])}
        assert estacion["id"] in por_municipio, estacion["id"]
        assert estacion["id"] in por_cp, estacion["id"]


def test_dedup_no_reporta_duplicados_entre_las_estaciones_nuevas_y_el_dataset():
    estaciones = json.loads(DATASET.read_text(encoding="utf-8"))
    nuevas = _nuevas_parte_2() + _nuevas_parte_3_de_4()
    ids_nuevos = {e["id"] for e in nuevas}
    existentes = [e for e in estaciones if e["id"] not in ids_nuevos]
    assert deduplicar_estaciones(nuevas, existentes=existentes) == sorted(
        nuevas, key=lambda e: e["id"]
    )


def test_dedup_descarta_repetidas_por_direccion_o_coordenadas():
    estaciones = json.loads(DATASET.read_text(encoding="utf-8"))
    nuevas = json.loads(
        (FIXTURES_DIR / "dedup" / "estaciones_nuevas.json").read_text(encoding="utf-8")
    )
    assert [e["id"] for e in nuevas] == ["es-an-9001", "es-an-9002", "es-an-9003"]
    resultado = deduplicar_estaciones(nuevas, existentes=estaciones)
    # 9001 repite dirección y CP de es-ar-2201; 9002, sus coordenadas.
    assert [e["id"] for e in resultado] == ["es-an-9003"]
