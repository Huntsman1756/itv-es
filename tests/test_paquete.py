"""Comprueba que los artefactos publicados incluyen los datos JSON de `itv_es/data`."""

import json
import os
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
        check=False,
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


def test_wheel_declara_los_entrypoints(artefactos):
    with zipfile.ZipFile(artefactos["wheel"]) as zf:
        entrypoints = [n for n in zf.namelist() if n.endswith("entry_points.txt")]
        assert entrypoints, "el wheel no incluye entry_points.txt"
        texto = zf.read(entrypoints[0]).decode("utf-8")

    assert "[console_scripts]" in texto
    assert "itv = itv_es.cli:main" in texto
    assert "itv-mcp = itv_es.mcp_server:main" in texto


@pytest.fixture(scope="module")
def instalado(tmp_path_factory, artefactos):
    destino = tmp_path_factory.mktemp("instalado")
    proceso = subprocess.run(
        [sys.executable, "-m", "venv", str(destino)],
        capture_output=True,
        check=False,
        text=True,
    )
    assert proceso.returncode == 0, (
        "no se pudo crear el entorno aislado:\n"
        f"{proceso.stdout[-1000:]}\n{proceso.stderr[-1000:]}"
    )
    proceso = subprocess.run(
        [
            str(destino / "bin" / "python"),
            "-m",
            "pip",
            "install",
            str(artefactos["wheel"]),
        ],
        capture_output=True,
        check=False,
        text=True,
    )
    assert proceso.returncode == 0, (
        "no se pudo instalar el wheel con sus dependencias:\n"
        f"{proceso.stdout[-1000:]}\n{proceso.stderr[-1000:]}"
    )
    return destino


def _ejecutar_instalado(destino, script, *args):
    entorno = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    return subprocess.run(
        [str(destino / "bin" / script), *args],
        cwd=destino,
        env=entorno,
        capture_output=True,
        check=False,
        text=True,
    )


def test_paquete_instalado_ejecuta_cli_y_mcp_sin_faltar_datos(instalado):
    version = _ejecutar_instalado(instalado, "itv", "--version")
    assert version.returncode == 0, version.stderr
    assert json.loads(version.stdout)["name"] == "itv-es"

    tarifas = _ejecutar_instalado(instalado, "itv", "tarifas", "castilla-la-mancha")
    assert tarifas.returncode == 0, tarifas.stderr
    datos_tarifas = json.loads(tarifas.stdout)
    assert datos_tarifas["id"] == "castilla-la-mancha"
    assert datos_tarifas["precios"]["turismo_diesel"] > 0

    estaciones = _ejecutar_instalado(
        instalado, "itv", "estaciones", "--municipio", "Madrid", "--limit", "1"
    )
    assert estaciones.returncode == 0, estaciones.stderr
    assert json.loads(estaciones.stdout)["total"] >= 1

    ayuda_mcp = _ejecutar_instalado(instalado, "itv-mcp", "--help")
    assert ayuda_mcp.returncode == 0, ayuda_mcp.stderr
    assert "itv-mcp" in ayuda_mcp.stdout


GIT_URL = "git+https://github.com/Huntsman1756/itv-es"


def test_skill_llms_server_y_guias_para_agentes():
    skill = (RAIZ / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: itv-es" in skill
    assert "description:" in skill and "ITV" in skill
    assert "itv-mcp" in skill and "itv estaciones" in skill
    assert GIT_URL in skill

    llms = (RAIZ / "llms.txt").read_text(encoding="utf-8")
    assert llms.startswith("# itv-es")
    assert "itv-mcp" in llms and "itv cuando" in llms and "itv estaciones" in llms
    assert GIT_URL in llms
    assert "uvx --from itv-es" not in llms.replace(f"uvx --from {GIT_URL}", "")

    server = json.loads((RAIZ / "server.json").read_text(encoding="utf-8"))
    assert server["name"] and server["description"] and server["version"]
    assert server["repository"]["url"] == "https://github.com/Huntsman1756/itv-es"
    assert any(
        p["registryType"] == "git"
        and p["identifier"] == GIT_URL
        and p["transport"]["type"] == "stdio"
        for p in server["packages"]
    )

    guias = (RAIZ / "docs" / "agentes.md").read_text(encoding="utf-8")
    for cliente in (
        "Claude Desktop",
        "Claude Code",
        "Cursor",
        "Windsurf",
        "VS Code Copilot",
        "Codex CLI",
    ):
        assert cliente in guias, f"falta la configuración de {cliente}"
    assert f"{GIT_URL} itv-mcp" in guias
    assert f"{GIT_URL} itv " in guias
    assert guias.count(GIT_URL) >= 7


def test_readme_y_contributing_documentan_instalacion_mcp_y_datos():
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "actions/workflows/ci.yml/badge.svg" in readme
    assert "MIT" in readme
    assert GIT_URL in readme
    assert "uvx --from itv-es" not in readme.replace(f"uvx --from {GIT_URL}", "")
    for via in ("uv tool install", "uvx", "pip install", "docker"):
        assert via in readme, f"falta la vía de instalación {via!r}"
    # Ejemplos reales de salida CLI: JSON por defecto y modo tabla legible.
    assert '"fecha_proxima": "2028-05-10"' in readme
    assert '"precio": 41.72' in readme
    assert "itv estaciones --municipio Madrid --limit 2 --table" in readme
    assert "es-md-2802" in readme
    # Configuración MCP copiar-y-pegar de los cinco clientes.
    for cliente in ("Claude Desktop", "Claude Code", "Cursor", "Windsurf", "Codex CLI"):
        assert cliente in readme, f"falta la configuración MCP de {cliente}"
    assert '"mcpServers"' in readme
    assert "[mcp_servers.itv-es]" in readme
    assert '"command": "uvx"' in readme
    # Preguntas reales para agentes y visor web con enlace a las fuentes.
    assert "Preguntas reales para un agente IA" in readme
    assert "itv web" in readme and "docs/autopilot/fuentes.md" in readme
    # Resumen en inglés con marcadores concretos.
    assert "## English summary" in readme
    assert "MCP server" in readme and "Royal Decree 920/2017" in readme

    contrib = (RAIZ / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "bash scripts/ci/run-checks.sh" in contrib
    assert "tarifas.json" in contrib and "estaciones.json" in contrib
    assert "itv datos regenerar" in contrib and "itv datos validar" in contrib
    assert "docs/autopilot/fuentes.md" in contrib
    assert "liberalizado" in contrib


def test_guia_de_nuevas_fuentes_documenta_alta_de_fuentes():
    guia = RAIZ / "docs" / "nuevas-fuentes.md"
    assert guia.exists(), "falta la guía de contribución de nuevas fuentes"
    texto = guia.read_text(encoding="utf-8")
    # Secciones mínimas para dar de alta una fuente.
    for seccion in (
        "docs/autopilot/fuentes.md",
        "robots.txt",
        "fixture",
        "licencia",
        "fuente_url",
        "capturado_en",
    ):
        assert seccion in texto, f"la guía no menciona {seccion!r}"
    # Campos obligatorios por registro y comprobación de licencia explícitos.
    assert "fuente_url" in texto and "capturado_en" in texto
    assert "licencia y condiciones" in texto.lower()
    assert "sin red ni claves" in texto
    # Enlazada desde la guía de contribución para que sea descubrible.
    contrib = (RAIZ / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "docs/nuevas-fuentes.md" in contrib
