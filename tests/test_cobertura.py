"""Informe de cobertura por provincia: huecos, anomalías y fallo de validación."""

import json
import shutil

import pytest

from itv_es import cli
from itv_es.data.estaciones import (
    COMUNIDAD_DE_PROVINCIA,
    EstacionInvalidaError,
    construir_cobertura,
    informe_cobertura_provincias,
    validar_ficheros,
)
from itv_es.data.integridad import DIRECTORIO_DATOS
from itv_es.data.integridad import main as integridad_main
from itv_es.web.server import _informe_cobertura


def _dataset_sin_provincia(destino, provincia="Soria"):
    """Copia el dataset publicado y le quita todas las estaciones de una provincia."""
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    cobertura = json.loads((DIRECTORIO_DATOS / "cobertura.json").read_text(encoding="utf-8"))
    recortadas = [e for e in estaciones if e["provincia"] != provincia]
    assert len(recortadas) < len(estaciones), f"la provincia {provincia} no está en el dataset"
    shutil.copy(DIRECTORIO_DATOS / "tarifas.json", destino / "tarifas.json")
    (destino / "estaciones.json").write_text(
        json.dumps(recortadas, ensure_ascii=False), encoding="utf-8"
    )
    (destino / "cobertura.json").write_text(
        json.dumps(construir_cobertura(recortadas), ensure_ascii=False), encoding="utf-8"
    )
    return recortadas, cobertura


def test_informe_lista_la_provincia_sin_estaciones_como_hueco(tmp_path):
    estaciones, cobertura = _dataset_sin_provincia(tmp_path)
    informe = informe_cobertura_provincias(estaciones, cobertura)
    assert "Soria" in informe["huecos"]
    assert "Soria" in informe["huecos_en_comunidades_incluidas"]
    assert "Soria" not in informe["provincias_cubiertas"]
    assert informe["estaciones_por_provincia"]["Soria"] == 0
    assert informe["estaciones_por_provincia"]["Madrid"] > 0
    assert "Madrid" in informe["provincias_cubiertas"]


def test_validar_ficheros_falla_con_hueco_en_comunidad_incluida(tmp_path):
    _dataset_sin_provincia(tmp_path)
    with pytest.raises(EstacionInvalidaError) as error:
        validar_ficheros(tmp_path)
    assert "Soria" in str(error.value)
    assert "sin estaciones" in str(error.value)


def test_comando_de_validacion_devuelve_salida_no_nula_con_hueco(tmp_path, capsys):
    _dataset_sin_provincia(tmp_path)
    codigo = cli.main(["datos", "validar", "--datos", str(tmp_path)])
    assert codigo != 0
    assert "Soria" in capsys.readouterr().err


def test_validador_de_integridad_falla_con_hueco(tmp_path, capsys):
    _dataset_sin_provincia(tmp_path)
    assert integridad_main(["--datos", str(tmp_path)]) != 0
    assert "Soria" in capsys.readouterr().err


def test_informe_del_dataset_publicado_sin_red():
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    cobertura = json.loads((DIRECTORIO_DATOS / "cobertura.json").read_text(encoding="utf-8"))
    informe = informe_cobertura_provincias(estaciones, cobertura)
    assert informe["huecos_en_comunidades_incluidas"] == []
    assert "Asturias" in informe["huecos"] and "Almería" not in informe["huecos"]
    assert sum(informe["estaciones_por_provincia"].values()) <= len(estaciones)
    assert validar_ficheros(DIRECTORIO_DATOS)["informe_cobertura"] == informe


COMUNIDADES_PARTE_4 = ("es-an", "es-cn", "es-ib", "es-mc", "es-ce", "es-ml")


def test_dataset_regenerado_cubre_las_seis_comunidades_nuevas():
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    cobertura = json.loads((DIRECTORIO_DATOS / "cobertura.json").read_text(encoding="utf-8"))
    informe = informe_cobertura_provincias(estaciones, cobertura)
    regenerada = {entrada["id"]: entrada for entrada in construir_cobertura(estaciones)}
    publicada = {entrada["id"]: entrada for entrada in cobertura}
    for cid in COMUNIDADES_PARTE_4:
        entrada = publicada[cid]
        assert entrada["incluida"] is True and entrada["registros"] > 0, cid
        assert entrada["motivo"] is None, cid
        assert {k: entrada[k] for k in regenerada[cid]} == regenerada[cid], cid
        comunidad = entrada["comunidad"]
        provincias = [p for p, c in COMUNIDAD_DE_PROVINCIA.items() if c == comunidad]
        assert provincias, comunidad
        sin_estaciones = [p for p in provincias if not informe["estaciones_por_provincia"][p]]
        assert sin_estaciones == [], comunidad
        assert not set(provincias) & set(informe["huecos"]), comunidad
    assert informe["huecos_en_comunidades_incluidas"] == []
    incluidas = validar_ficheros(DIRECTORIO_DATOS)["comunidades_incluidas"]
    assert {publicada[cid]["comunidad"] for cid in COMUNIDADES_PARTE_4} <= set(incluidas)


def test_ruta_web_informe_cobertura():
    informe = _informe_cobertura({})
    assert "huecos" in informe and "estaciones_por_provincia" in informe


def test_marca_anomalia_de_provincia_que_no_coincide_con_el_codigo_postal():
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    madrid = next(e for e in estaciones if e["provincia"] == "Huesca" and e["codigo_postal"])
    mal_asignada = dict(madrid, provincia="Zaragoza")
    informe = informe_cobertura_provincias([mal_asignada], [])
    anomalia = next(a for a in informe["anomalias"] if a["id"] == madrid["id"])
    assert anomalia["provincia"] == "Zaragoza"
    assert anomalia["codigo_postal"] == madrid["codigo_postal"]
    assert "código postal" in anomalia["motivo"]
    assert "no de" in anomalia["motivo"]


def test_marca_anomalia_de_comunidad_que_no_coincide_con_la_provincia():
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    madrid = next(e for e in estaciones if e["provincia"] == "Madrid")
    mal_asignada = dict(madrid, comunidad_autonoma="Andalucía")
    informe = informe_cobertura_provincias([mal_asignada], [])
    anomalia = next(a for a in informe["anomalias"] if a["id"] == madrid["id"])
    assert anomalia["comunidad_autonoma"] == "Andalucía"
    assert "comunidad" in anomalia["motivo"] and "no coincide" in anomalia["motivo"]


COMUNIDADES_EX_AECA = {"es-as", "es-cb", "es-ga", "es-nc", "es-pv", "es-ri"}


def test_cobertura_publicada_sin_licencia_no_reutilizable():
    cobertura = json.loads((DIRECTORIO_DATOS / "cobertura.json").read_text(encoding="utf-8"))
    for entrada in cobertura:
        if entrada["incluida"]:
            assert "sin licencia de reutilización" not in (entrada["licencia"] or "").lower(), (
                entrada["id"]
            )
        else:
            assert entrada.get("motivo"), entrada["id"]
    for entrada in cobertura:
        if entrada["id"] not in COMUNIDADES_EX_AECA:
            continue
        if entrada["incluida"]:
            assert entrada.get("fuente"), entrada["id"]
            assert entrada["fuente_url"].startswith("https://"), entrada["id"]
        else:
            assert entrada.get("motivo"), entrada["id"]


def test_marca_anomalia_de_provincia_desconocida():
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    madrid = next(e for e in estaciones if e["provincia"] == "Madrid")
    informe = informe_cobertura_provincias([dict(madrid, provincia="Terres de l'Ebre")], [])
    anomalia = next(a for a in informe["anomalias"] if a["id"] == madrid["id"])
    assert "desconocida" in anomalia["motivo"]
    assert "Madrid" in informe["huecos"]
