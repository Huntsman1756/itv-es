"""Comprueba el validador de integridad del dataset y del manifiesto MCP."""

import json
import shutil
from pathlib import Path

import pytest

from itv_es import __version__
from itv_es.data.integridad import (
    DIRECTORIO_DATOS,
    RUTA_MANIFIESTO,
    IntegridadError,
    main,
    validar_datos,
    validar_manifiesto,
)


def _copia_dataset(destino: Path) -> Path:
    for nombre in ("estaciones.json", "cobertura.json", "tarifas.json"):
        shutil.copy(DIRECTORIO_DATOS / nombre, destino / nombre)
    return destino


def _manifiesto_modificado(destino: Path, cambio) -> Path:
    manifiesto = json.loads(RUTA_MANIFIESTO.read_text(encoding="utf-8"))
    cambio(manifiesto)
    ruta = destino / "server.json"
    ruta.write_text(json.dumps(manifiesto, ensure_ascii=False), encoding="utf-8")
    return ruta


def test_valida_el_dataset_publicado():
    resumen = validar_datos()
    estaciones = json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))
    tarifas = json.loads((DIRECTORIO_DATOS / "tarifas.json").read_text(encoding="utf-8"))
    assert resumen["ok"] is True
    assert resumen["estaciones"] == len(estaciones) > 0
    assert resumen["tarifas"] == len(tarifas["tarifas"]) > 0


def test_detecta_tarifas_invalidas(tmp_path):
    datos = _copia_dataset(tmp_path)
    (datos / "tarifas.json").write_text(json.dumps({"tarifas": []}), encoding="utf-8")
    with pytest.raises(IntegridadError) as error:
        validar_datos(datos)
    assert "tarifas.json" in str(error.value)


def test_detecta_estaciones_inexistentes(tmp_path):
    with pytest.raises(IntegridadError) as error:
        validar_datos(tmp_path)
    assert "estaciones.json" in str(error.value)


def test_detecta_esquema_congelado_incompatible(monkeypatch):
    """La comprobación de integridad también valida la instantánea congelada."""
    from itv_es.data import esquema

    roto = esquema.esquema_actual()
    roto["estaciones"]["obligatorios"] = tuple(
        campo for campo in roto["estaciones"]["obligatorios"] if campo != "fuente_url"
    )
    monkeypatch.setattr(esquema, "esquema_actual", lambda: roto)
    with pytest.raises(IntegridadError, match="fuente_url"):
        validar_datos()


def test_valida_el_manifiesto_del_repositorio():
    resumen = validar_manifiesto()
    assert resumen["ok"] is True
    assert resumen["version"] == __version__
    assert resumen["paquetes"] >= 1


def test_detecta_version_desincronizada_del_paquete(tmp_path):
    def cambio(manifiesto):
        manifiesto["version"] = "9.9.9"

    with pytest.raises(IntegridadError) as error:
        validar_manifiesto(_manifiesto_modificado(tmp_path, cambio))
    assert "version" in str(error.value)


def test_detecta_transporte_no_soportado(tmp_path):
    def cambio(manifiesto):
        manifiesto["packages"][0]["transport"]["type"] = "http"

    with pytest.raises(IntegridadError) as error:
        validar_manifiesto(_manifiesto_modificado(tmp_path, cambio))
    assert "transport.type" in str(error.value)


def test_detecta_identificador_que_no_apunta_al_repositorio(tmp_path):
    def cambio(manifiesto):
        manifiesto["packages"][0]["identifier"] = "git+https://example.com/otro/repo"

    with pytest.raises(IntegridadError) as error:
        validar_manifiesto(_manifiesto_modificado(tmp_path, cambio))
    assert "identifier" in str(error.value)


def test_detecta_manifiesto_sin_campos_obligatorios(tmp_path):
    definido = _manifiesto_modificado(tmp_path, lambda manifiesto: manifiesto.pop("packages"))
    with pytest.raises(IntegridadError) as error:
        validar_manifiesto(definido)
    assert "packages" in str(error.value)


def test_main_sale_con_cero_y_resume_en_json(capsys):
    assert main([]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert main(["--manifiesto"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_main_sale_con_uno_si_el_manifiesto_no_es_valido(tmp_path, capsys):
    def cambio(manifiesto):
        manifiesto["repository"]["source"] = "pypi"

    roto = _manifiesto_modificado(tmp_path, cambio)
    assert main(["--manifiesto", str(roto)]) == 1
    assert "server.json" in capsys.readouterr().err
