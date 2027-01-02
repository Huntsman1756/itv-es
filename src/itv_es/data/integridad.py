"""Comprobación de integridad del dataset publicado y del manifiesto ``server.json``.

Se ejecuta desde ``scripts/ci/run-checks.sh`` y desde GitHub Actions:

    python -m itv_es.data.integridad              # estaciones, cobertura y tarifas
    python -m itv_es.data.integridad --manifiesto # server.json

Devuelve un resumen JSON y sale con 0; ante cualquier problema describe el
fallo por stderr y sale con 1.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from itv_es import __version__
from itv_es.data.esquema import verificar_compatibilidad
from itv_es.data.estaciones import EstacionInvalidaError, validar_ficheros
from itv_es.data.tarifas import validar_tarifas

DIRECTORIO_DATOS = Path(__file__).resolve().parent
RUTA_MANIFIESTO = Path(__file__).resolve().parents[3] / "server.json"

CAMPOS_MANIFIESTO = ("$schema", "name", "description", "version", "repository", "packages")
TRANSPORTES = ("stdio", "streamable-http")
PATRON_NOMBRE = re.compile(r"^io\.github\.(?P<repositorio>[\w.-]+/[\w.-]+)$")


class IntegridadError(RuntimeError):
    """El dataset o el manifiesto publicado no cumplen el contrato esperado."""


def validar_datos(directorio: str | Path | None = None) -> dict[str, Any]:
    """Valida ``estaciones.json``, ``cobertura.json`` y ``tarifas.json`` de un directorio."""
    ruta = DIRECTORIO_DATOS if directorio is None else Path(directorio)
    try:
        estaciones = validar_ficheros(ruta)
    except EstacionInvalidaError as exc:
        raise IntegridadError(f"estaciones.json/cobertura.json: {exc}") from exc
    try:
        tarifas = json.loads((ruta / "tarifas.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntegridadError(f"tarifas.json: {exc}") from exc
    errores = validar_tarifas(tarifas)
    if errores:
        raise IntegridadError("tarifas.json: " + "; ".join(errores))
    incompatibles = verificar_compatibilidad()
    if incompatibles:
        raise IntegridadError("esquema congelado: " + "; ".join(incompatibles))
    return {
        "ok": True,
        "estaciones": estaciones["registros"],
        "tarifas": len(tarifas["tarifas"]),
        "comunidades_incluidas": estaciones["comunidades_incluidas"],
        "comunidades_ausentes": estaciones["comunidades_ausentes"],
        "informe_cobertura": estaciones["informe_cobertura"],
    }


def _validar_paquete(paquete: Any, indice: int, repositorio: str) -> list[str]:
    etiqueta = f"packages[{indice}]"
    if not isinstance(paquete, dict):
        return [f"{etiqueta}: debe ser un objeto JSON"]
    errores = [
        f"{etiqueta}: falta {campo!r}"
        for campo in ("registryType", "identifier", "version", "transport")
        if not paquete.get(campo)
    ]
    if errores:
        return errores
    if paquete["registryType"] != "git":
        errores.append(f"{etiqueta}: registryType debe ser 'git'")
    if paquete["identifier"] != f"git+{repositorio}":
        errores.append(f"{etiqueta}: identifier debe ser 'git+{repositorio}'")
    if paquete["version"] != __version__:
        errores.append(f"{etiqueta}: version {paquete['version']!r} != {__version__!r}")
    transporte = paquete["transport"]
    if not isinstance(transporte, dict) or transporte.get("type") not in TRANSPORTES:
        errores.append(f"{etiqueta}: transport.type debe ser uno de {list(TRANSPORTES)}")
    return errores


def validar_manifiesto(ruta: str | Path | None = None) -> dict[str, Any]:
    """Valida el manifiesto MCP ``server.json`` contra el contrato del registro."""
    origen = RUTA_MANIFIESTO if ruta is None else Path(ruta)
    try:
        manifiesto = json.loads(origen.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntegridadError(f"server.json: {exc}") from exc
    if not isinstance(manifiesto, dict):
        raise IntegridadError("server.json: el manifiesto debe ser un objeto JSON")
    errores = [f"falta {campo!r}" for campo in CAMPOS_MANIFIESTO if not manifiesto.get(campo)]
    if errores:
        raise IntegridadError("server.json: " + "; ".join(errores))
    nombre = PATRON_NOMBRE.match(manifiesto["name"])
    if not nombre:
        raise IntegridadError("server.json: 'name' debe ser 'io.github.<propietario>/<repo>'")
    if manifiesto["version"] != __version__:
        raise IntegridadError(
            f"server.json: version {manifiesto['version']!r} != {__version__!r} del paquete"
        )
    repositorio = manifiesto["repository"]
    if not isinstance(repositorio, dict) or repositorio.get("source") != "github":
        raise IntegridadError("server.json: 'repository.source' debe ser 'github'")
    url = repositorio.get("url")
    if not isinstance(url, str) or url.rstrip("/") != f"https://github.com/{nombre['repositorio']}":
        raise IntegridadError(
            f"server.json: 'repository.url' debe ser https://github.com/{nombre['repositorio']}"
        )
    paquetes = manifiesto["packages"]
    if not isinstance(paquetes, list) or not paquetes:
        raise IntegridadError("server.json: 'packages' debe ser una lista JSON no vacía")
    errores = []
    for indice, paquete in enumerate(paquetes):
        errores.extend(_validar_paquete(paquete, indice, url.rstrip("/")))
    if errores:
        raise IntegridadError("server.json: " + "; ".join(errores))
    return {
        "ok": True,
        "name": manifiesto["name"],
        "version": manifiesto["version"],
        "paquetes": len(paquetes),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m itv_es.data.integridad",
        description="Valida el dataset publicado y el manifiesto MCP del repositorio.",
    )
    parser.add_argument(
        "--datos",
        default=None,
        help=f"Directorio del dataset a validar (por defecto {DIRECTORIO_DATOS}).",
    )
    parser.add_argument(
        "--manifiesto",
        nargs="?",
        const=str(RUTA_MANIFIESTO),
        default=None,
        help="Valida el manifiesto server.json (ruta opcional) en vez del dataset.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Valida el dataset o el manifiesto y resume el resultado en JSON."""
    args = build_parser().parse_args(argv)
    try:
        if args.manifiesto is not None:
            resumen = validar_manifiesto(args.manifiesto)
        else:
            resumen = validar_datos(args.datos)
    except IntegridadError as exc:
        print(f"Integridad: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
