import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import pytest

from itv_es.cli import main
from itv_es.data.tarifas import (
    CAMPOS_CONTENEDOR,
    CAMPOS_CONTENEDOR_OBLIGATORIOS,
    CAMPOS_ENTRADA,
    CAMPOS_ENTRADA_OBLIGATORIOS,
    CAMPOS_PRECIO_HORQUILLA,
    CAMPOS_PRECIOS,
    CAMPOS_SEGUNDA_INSPECCION,
    COSTES_SEGUNDA_INSPECCION,
    JURISDICCIONES_LIBERALIZADAS,
    JURISDICCIONES_REGULADAS,
    PRECIO_LIBRE,
    TIPOS_VEHICULO,
    TarifaInvalidaError,
    cargar_tarifas,
    validar_tarifas,
)

FIXTURE_CLI = Path(__file__).parent / "fixtures" / "tarifas" / "tarifas.json"

ESPERADAS_REGULADAS = {
    "andalucia",
    "aragon",
    "asturias",
    "canarias",
    "cantabria",
    "castilla-la-mancha",
    "castilla-y-leon",
    "cataluna",
    "ceuta",
    "comunitat-valenciana",
    "extremadura",
    "galicia",
    "illes-balears",
    "la-rioja",
    "melilla",
    "navarra",
    "pais-vasco",
}
ESPERADAS_LIBERALIZADAS = {"madrid", "murcia"}
ESPERADAS = ESPERADAS_REGULADAS | ESPERADAS_LIBERALIZADAS
LIBERALIZADAS = ("madrid", "murcia")


@pytest.fixture(scope="module")
def tarifas():
    return cargar_tarifas()["tarifas"]


def _problemas_de_esquema(etiqueta, datos):
    """Claves ausentes o inventadas respecto al esquema declarado en el módulo."""
    problemas = []
    if not isinstance(datos, dict):
        return [f"{etiqueta}: se esperaba un objeto JSON"]
    for campo in CAMPOS_CONTENEDOR_OBLIGATORIOS:
        if campo not in datos:
            problemas.append(f"{etiqueta}: falta la clave '{campo}'")
    for campo in sorted(set(datos) - set(CAMPOS_CONTENEDOR)):
        problemas.append(f"{etiqueta}: clave inexistente '{campo}'")
    entradas = datos.get("tarifas") or []
    for idx, entrada in enumerate(entradas):
        if not isinstance(entrada, dict):
            problemas.append(f"{etiqueta} tarifas[{idx}]: se esperaba un objeto JSON")
            continue
        nombre = f"{etiqueta} tarifas[{idx}] ({entrada.get('id')})"
        for campo in CAMPOS_ENTRADA_OBLIGATORIOS:
            if campo not in entrada:
                problemas.append(f"{nombre}: falta la clave '{campo}'")
        for campo in sorted(set(entrada) - set(CAMPOS_ENTRADA)):
            problemas.append(f"{nombre}: clave inexistente '{campo}'")
        precios = entrada.get("precios")
        if isinstance(precios, dict):
            for campo in CAMPOS_PRECIOS:
                if campo not in precios:
                    problemas.append(f"{nombre}.precios: falta la clave '{campo}'")
            for campo in sorted(set(precios) - set(CAMPOS_PRECIOS)):
                problemas.append(f"{nombre}.precios: clave inexistente '{campo}'")
            if entrada.get("regimen") == "liberalizada":
                for tipo in CAMPOS_PRECIOS:
                    valor = precios.get(tipo)
                    if not isinstance(valor, dict):
                        continue
                    for campo in CAMPOS_PRECIO_HORQUILLA:
                        if campo not in valor:
                            problemas.append(
                                f"{nombre}.precios.{tipo}: falta la clave '{campo}'"
                            )
                    for campo in sorted(set(valor) - set(CAMPOS_PRECIO_HORQUILLA)):
                        problemas.append(
                            f"{nombre}.precios.{tipo}: clave inexistente '{campo}'"
                        )
            else:
                for tipo in CAMPOS_PRECIOS:
                    if isinstance(precios.get(tipo), dict):
                        problemas.append(
                            f"{nombre}.precios.{tipo}: régimen regulada no admite horquilla"
                        )
        segunda = entrada.get("segunda_inspeccion")
        if isinstance(segunda, dict):
            for campo in CAMPOS_SEGUNDA_INSPECCION:
                if campo not in segunda:
                    problemas.append(f"{nombre}.segunda_inspeccion: falta la clave '{campo}'")
            for campo in sorted(set(segunda) - set(CAMPOS_SEGUNDA_INSPECCION)):
                problemas.append(f"{nombre}.segunda_inspeccion: clave inexistente '{campo}'")
    return problemas


def test_dataset_usa_el_esquema_declarado():
    assert _problemas_de_esquema("tarifas.json", cargar_tarifas()) == []


def test_la_comprobacion_rechaza_claves_inventadas_y_ausentes(tarifas):
    bueno = {"tarifas": [dict(tarifas[0])]}
    assert _problemas_de_esquema("bueno", bueno) == []

    inventado = {"tarifas": [dict(tarifas[0], municipio="Badalona")]}
    problemas = _problemas_de_esquema("inventado", inventado)
    assert any("municipio" in p and "inexistente" in p for p in problemas), problemas

    ausente = {"tarifas": [{k: v for k, v in tarifas[0].items() if k != "capturado_en"}]}
    problemas = _problemas_de_esquema("ausente", ausente)
    assert any("capturado_en" in p and "falta" in p for p in problemas), problemas

    precios = dict(tarifas[0]["precios"])
    precios["turismo_hidrogeno"] = 30.0
    problemas = _problemas_de_esquema("precios", {"tarifas": [{**tarifas[0], "precios": precios}]})
    assert any("turismo_hidrogeno" in p for p in problemas), problemas

    sin_plazo = {"plazo_dias": 60}
    problemas = _problemas_de_esquema(
        "segunda", {"tarifas": [{**tarifas[0], "segunda_inspeccion": sin_plazo}]}
    )
    assert any("coste" in p and "falta" in p for p in problemas), problemas


def test_dataset_es_valido():
    assert validar_tarifas(cargar_tarifas()) == []


COMUNIDADES_TAREA = (
    "andalucia",
    "aragon",
    "asturias",
    "canarias",
    "cantabria",
    "castilla-la-mancha",
    "castilla-y-leon",
    "cataluna",
    "ceuta",
    "comunitat-valenciana",
)


def test_comunidades_tarea_verificadas_con_fuente_concreta(tarifas):
    por_id = {entrada["id"]: entrada for entrada in tarifas}
    for identificador in COMUNIDADES_TAREA:
        entrada = por_id[identificador]
        assert entrada["verificado"] is True, identificador
        url = urlparse(entrada["fuente_url"])
        assert url.path.strip("/") not in ("", "index.html", "index.htm"), (
            identificador,
            entrada["fuente_url"],
        )
        assert entrada["referencia"].strip(), identificador
        date.fromisoformat(entrada["capturado_en"])


COMUNIDADES_TAREA_2_VERIFICADAS = (
    "extremadura",
    "illes-balears",
    "la-rioja",
    "melilla",
    "pais-vasco",
    "madrid",
)
COMUNIDADES_TAREA_2_SIN_FUENTE = ("galicia", "navarra", "murcia")


def test_comunidades_tarea_2_verificadas_con_fuente_concreta(tarifas):
    por_id = {entrada["id"]: entrada for entrada in tarifas}
    for identificador in COMUNIDADES_TAREA_2_VERIFICADAS:
        entrada = por_id[identificador]
        assert entrada["verificado"] is True, identificador
        url = urlparse(entrada["fuente_url"])
        assert url.path.strip("/") not in ("", "index.html", "index.htm"), (
            identificador,
            entrada["fuente_url"],
        )
        assert entrada["referencia"].strip(), identificador
        date.fromisoformat(entrada["capturado_en"])


def test_comunidades_tarea_2_sin_fuente_llevan_nota(tarifas):
    por_id = {entrada["id"]: entrada for entrada in tarifas}
    for identificador in COMUNIDADES_TAREA_2_SIN_FUENTE:
        entrada = por_id[identificador]
        assert entrada["verificado"] is False, identificador
        assert entrada["nota"].strip(), identificador
        date.fromisoformat(entrada["capturado_en"])


def test_validador_rechaza_verificado_true_con_portada(tarifas):
    base = next(entrada for entrada in tarifas if entrada["id"] == "cataluna")
    for portada in ("https://dogc.gencat.cat/", "https://bocyl.jcyl.es"):
        datos = {"tarifas": [{**base, "fuente_url": portada, "verificado": True}]}
        errores = validar_tarifas(datos)
        assert any(
            "verificado" in error and "fuente_url" in error for error in errores
        ), (portada, errores)

    sin_nota = {"tarifas": [{**base, "verificado": False}]}
    errores = validar_tarifas(sin_nota)
    assert any("verificado" in error and "nota" in error for error in errores), errores

    con_nota = {
        "tarifas": [
            {**base, "verificado": False, "nota": "La fuente oficial no se pudo abrir."}
        ]
    }
    assert validar_tarifas(con_nota) == []


def test_19_jurisdicciones_reguladas_y_liberalizadas(tarifas):
    assert len(ESPERADAS) == 19
    assert set(JURISDICCIONES_REGULADAS) == ESPERADAS_REGULADAS
    assert set(JURISDICCIONES_LIBERALIZADAS) == ESPERADAS_LIBERALIZADAS
    assert len(tarifas) == 19
    assert {entrada["id"] for entrada in tarifas} == ESPERADAS
    por_id = {entrada["id"]: entrada for entrada in tarifas}
    for identificador in LIBERALIZADAS:
        assert por_id[identificador]["regimen"] == "liberalizada"
    for identificador in ESPERADAS_REGULADAS:
        assert por_id[identificador]["regimen"] == "regulada"


def test_liberalizadas_usan_precio_libre_y_aviso(tarifas):
    por_id = {entrada["id"]: entrada for entrada in tarifas}
    for identificador in LIBERALIZADAS:
        entrada = por_id[identificador]
        assert entrada["regimen"] == "liberalizada"
        assert entrada.get("horquilla_orientativa") is not True
        assert isinstance(entrada["aviso_estacion"], str)
        assert entrada["aviso_estacion"].strip() != ""
        assert "estaci" in entrada["aviso_estacion"].lower()
        assert entrada["fuente_url"].startswith("https://")
        date.fromisoformat(entrada["vigente_desde"])
        date.fromisoformat(entrada["capturado_en"])
        for tipo in TIPOS_VEHICULO:
            assert entrada["precios"][tipo] == PRECIO_LIBRE, (identificador, tipo)
    for entrada in tarifas:
        if entrada["regimen"] == "liberalizada":
            continue
        for tipo in TIPOS_VEHICULO:
            assert not isinstance(entrada["precios"][tipo], dict)


def test_validador_rechaza_regimen_con_precios_incompatibles(tarifas):
    por_id = {entrada["id"]: entrada for entrada in tarifas}
    liberalizada_ok = {
        "tarifas": [
            {
                **por_id["madrid"],
                "precios": {tipo: PRECIO_LIBRE for tipo in TIPOS_VEHICULO},
            }
        ]
    }
    assert validar_tarifas(liberalizada_ok) == []
    liberalizada_con_precio_unico = {
        "tarifas": [
            {
                **por_id["madrid"],
                "precios": {tipo: 30.0 for tipo in TIPOS_VEHICULO},
            }
        ]
    }
    errores = validar_tarifas(liberalizada_con_precio_unico)
    assert any("liberalizada" in e and "precio_min" in e for e in errores), errores

    regulada_con_horquilla = {
        "tarifas": [
            {
                **por_id["cataluna"],
                "precios": {
                    tipo: {"precio_min": 20.0, "precio_max": 30.0}
                    for tipo in TIPOS_VEHICULO
                },
            }
        ]
    }
    errores = validar_tarifas(regulada_con_horquilla)
    assert any("regulada" in e and "horquilla" in e for e in errores), errores


def test_precios_por_tipo_vehiculo(tarifas):
    for entrada in tarifas:
        precios = entrada["precios"]
        assert set(precios) == set(TIPOS_VEHICULO)
        if entrada["regimen"] == "regulada":
            for tipo in TIPOS_VEHICULO:
                valor = precios[tipo]
                assert isinstance(valor, (int, float)) and not isinstance(valor, bool)
                assert valor > 0, f"{entrada['id']}:{tipo}={valor!r}"
        iva = entrada["iva_incluido"]
        assert isinstance(iva, bool)
        tasa = entrada["tasa_dgt"]
        assert tasa == "incluida" or (
            isinstance(tasa, (int, float)) and not isinstance(tasa, bool) and tasa >= 0
        )


def test_segunda_inspeccion(tarifas):
    assert "desconocida" not in COSTES_SEGUNDA_INSPECCION
    for entrada in tarifas:
        segunda = entrada["segunda_inspeccion"]
        assert isinstance(segunda["plazo_dias"], int) and segunda["plazo_dias"] > 0
        assert segunda["coste"] in COSTES_SEGUNDA_INSPECCION
        assert segunda["coste"] != "desconocida"


def test_procedencia_y_fechas(tarifas):
    for entrada in tarifas:
        url = urlparse(entrada["fuente_url"])
        assert url.scheme == "https" and url.netloc, entrada["fuente_url"]
        assert entrada["fuente_url"].startswith("https://")
        date.fromisoformat(entrada["vigente_desde"])
        date.fromisoformat(entrada["capturado_en"])
    # Las fechas de vigencia salen de la norma/fuente de cada comunidad,
    # no de la fecha del inventario común.
    assert len({entrada["vigente_desde"] for entrada in tarifas}) > 1
    assert all(entrada["vigente_desde"] != "2026-12-31" for entrada in tarifas)


def test_validar_tarifas_describe_entrada_malformada(tarifas):
    invalida = {
        "tarifas": [
            {
                "id": "andalucia",
                "regimen": "regulada",
                "precios": {tipo: None for tipo in TIPOS_VEHICULO},
                "iva_incluido": "sí",
                "tasa_dgt": "incluida",
                "segunda_inspeccion": {"plazo_dias": 0, "coste": "desconocida"},
                "fuente_url": "http://ejemplo.invalid",
                "vigente_desde": "2026-13-45",
                "capturado_en": "ayer",
            }
        ]
    }
    # Las claves del fixture son las mismas que las del esquema real del
    # dataset: el fixture no inventa ni omite campos del esquema.
    assert _problemas_de_esquema("invalida", invalida) == []
    errores = validar_tarifas(invalida)
    assert errores and all(isinstance(error, str) for error in errores)
    texto = " ".join(errores)
    for campo in (
        "iva_incluido",
        "plazo_dias",
        "coste",
        "fuente_url",
        "vigente_desde",
        "capturado_en",
    ):
        assert campo in texto, errores


def test_cli_tarifas_extremo_a_extremo(capsys):
    assert FIXTURE_CLI.is_file()
    assert main(["tarifas", "cataluna", "--datos", str(FIXTURE_CLI)]) == 0
    salida_regulada = capsys.readouterr().out
    datos_regulada = json.loads(salida_regulada)
    assert "Cataluña" in salida_regulada
    assert datos_regulada["regimen"] == "regulada"
    assert isinstance(datos_regulada["precios"]["turismo_gasolina"], (int, float))
    assert datos_regulada["segunda_inspeccion"]["plazo_dias"] > 0
    assert datos_regulada["fuente_url"] in salida_regulada
    assert datos_regulada["fuente_url"].startswith("https://")
    assert datos_regulada["verificado"] is True
    assert datos_regulada["capturado_en"]

    assert main(["tarifas", "madrid", "--datos", str(FIXTURE_CLI)]) == 0
    salida_liberalizada = capsys.readouterr().out
    datos_liberalizada = json.loads(salida_liberalizada)
    assert "Comunidad de Madrid" in salida_liberalizada
    assert datos_liberalizada["regimen"] == "liberalizada"
    assert PRECIO_LIBRE in salida_liberalizada
    assert "precio_min" not in salida_liberalizada
    assert "precio_max" not in salida_liberalizada
    assert datos_liberalizada["aviso_estacion"] in salida_liberalizada
    assert "estaci" in datos_liberalizada["aviso_estacion"].lower()
    assert datos_liberalizada["fuente_url"] in salida_liberalizada

    assert main(["tarifas", "comunidad-inexistente", "--datos", str(FIXTURE_CLI)]) == 1
    assert capsys.readouterr().err


def test_cli_tarifas_lee_el_dataset_del_paquete(capsys):
    assert main(["tarifas", "murcia"]) == 0
    salida = capsys.readouterr().out
    datos = json.loads(salida)
    assert datos["id"] == "murcia"
    assert datos["regimen"] == "liberalizada"
    assert datos["fuente_url"].startswith("https://")
    assert PRECIO_LIBRE in salida
    assert "precio_min" not in salida


def test_cargar_tarifas_falla_si_el_dataset_es_invalido(tmp_path):
    ruta = tmp_path / "tarifas.json"
    ruta.write_text('{"tarifas": [{"id": "andalucia"}]}', encoding="utf-8")
    with pytest.raises(TarifaInvalidaError):
        cargar_tarifas(ruta)
