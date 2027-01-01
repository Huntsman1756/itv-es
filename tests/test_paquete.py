"""Comprueba que los artefactos publicados incluyen los datos JSON de `itv_es/data`."""

import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
DIRECTORIO_DATOS = RAIZ / "src" / "itv_es" / "data"
ARCHIVOS_BASE = ("pyproject.toml", "README.md", "LICENSE")


def _json_de_datos() -> list[str]:
    nombres = sorted(p.name for p in DIRECTORIO_DATOS.glob("*.json"))
    assert nombres, f"no hay ficheros *.json en {DIRECTORIO_DATOS}"
    return nombres


@pytest.fixture(scope="module")
def artefactos(tmp_path_factory):
    salida = tmp_path_factory.mktemp("dist")
    # Copia limpia para no reutilizar build/ ni egg-info de compilaciones previas.
    proyecto = tmp_path_factory.mktemp("proyecto")
    for nombre in ARCHIVOS_BASE:
        shutil.copy(RAIZ / nombre, proyecto / nombre)
    shutil.copytree(
        RAIZ / "src",
        proyecto / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"),
    )
    proceso = subprocess.run(
        [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(salida)],
        cwd=proyecto,
        capture_output=True,
        text=True,
    )
    assert proceso.returncode == 0, (
        "la construcción del paquete falló (requiere el módulo 'build': pip install build; "
        f"código {proceso.returncode}):\n"
        f"{proceso.stdout[-1000:]}\n{proceso.stderr[-1000:]}"
    )

    wheels = list(salida.glob("*.whl"))
    sdists = list(salida.glob("*.tar.gz"))
    assert len(wheels) == 1, f"se esperaba un wheel en {salida}: {wheels}"
    assert len(sdists) == 1, f"se esperaba un sdist en {salida}: {sdists}"
    return {"wheel": wheels[0], "sdist": sdists[0]}


def test_wheel_incluye_los_json_de_datos(artefactos):
    with zipfile.ZipFile(artefactos["wheel"]) as zf:
        nombres = set(zf.namelist())

    esperados = {f"itv_es/data/{nombre}" for nombre in _json_de_datos()}
    assert "itv_es/data/tarifas.json" in nombres
    assert esperados <= nombres, f"faltan en el wheel: {sorted(esperados - nombres)}"


def test_sdist_incluye_los_json_de_datos(artefactos):
    with tarfile.open(artefactos["sdist"]) as tar:
        contenido = {name.split("/", 1)[1] for name in tar.getnames() if "/" in name}

    esperados = {f"src/itv_es/data/{nombre}" for nombre in _json_de_datos()}
    assert "src/itv_es/data/tarifas.json" in contenido
    assert esperados <= contenido, f"faltan en el sdist: {sorted(esperados - contenido)}"
