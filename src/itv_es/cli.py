"""Interfaz de línea de comandos JSON-first para itv-es."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import unicodedata

from itv_es import __version__
from itv_es.data.estaciones import (
    DIRECTORIO_DATOS,
    EstacionInvalidaError,
    construir_cobertura,
    escribir_dataset,
    recolectar_desde_manifiesto,
    validar_dataset,
    validar_ficheros,
)
from itv_es.data.tarifas import TarifaInvalidaError, cargar_tarifas


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _buscar_tarifa(tarifas: list[dict], comunidad: str) -> dict | None:
    buscado = _normalizar(comunidad)
    slug = buscado.replace(" ", "-")
    for entrada in tarifas:
        claves = {
            _normalizar(entrada.get("id", "")),
            _normalizar(entrada.get("nombre", "")),
            _normalizar(entrada.get("nombre", "")).replace(" ", "-"),
        }
        if buscado in claves or slug in claves:
            return entrada
    return None


def _cmd_tarifas(args: argparse.Namespace) -> int:
    try:
        tarifas = cargar_tarifas(args.datos)["tarifas"]
    except TarifaInvalidaError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    entrada = _buscar_tarifa(tarifas, args.comunidad)
    if entrada is None:
        disponibles = ", ".join(t["id"] for t in tarifas)
        print(
            f"Comunidad desconocida: {args.comunidad!r}. Disponibles: {disponibles}",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(entrada, ensure_ascii=False, indent=2))
    return 0


def _cmd_datos(args: argparse.Namespace) -> int:
    directorio = Path(getattr(args, "datos", None) or DIRECTORIO_DATOS)
    try:
        if args.accion == "regenerar":
            destino = Path(args.salida) if args.salida else directorio
            estaciones = recolectar_desde_manifiesto(args.fuente)
            cobertura = construir_cobertura(estaciones)
            validar_dataset(estaciones, cobertura)
            escribir_dataset(destino, estaciones, cobertura)
            resumen = {"ok": True, "registros": len(estaciones), "salida": str(destino)}
        elif args.accion == "validar":
            resumen = validar_ficheros(directorio)
        else:
            print("Uso: itv datos {validar,regenerar}", file=sys.stderr)
            return 1
    except EstacionInvalidaError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="itv",
        description="CLI JSON-first para consultar estaciones, tarifas y plazos de la ITV en España.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Muestra la versión en JSON y termina.",
    )
    subcomandos = parser.add_subparsers(dest="comando")
    tarifas = subcomandos.add_parser(
        "tarifas",
        help="Consulta la tarifa o horquilla por tipo de vehículo de una comunidad.",
    )
    tarifas.add_argument(
        "comunidad",
        help="Identificador o nombre de la comunidad (p. ej. cataluna, madrid).",
    )
    tarifas.add_argument(
        "--datos",
        default=None,
        help="Ruta alternativa al JSON de tarifas (por defecto, el dataset del paquete).",
    )
    datos = subcomandos.add_parser("datos", help="Valida o regenera el dataset de estaciones ITV.")
    acciones = datos.add_subparsers(dest="accion")
    validar = acciones.add_parser("validar", help="Valida estaciones.json y cobertura.json.")
    validar.add_argument("--datos", default=None, help="Directorio del dataset a validar.")
    regenerar = acciones.add_parser("regenerar", help="Reconstruye el dataset desde sus fuentes.")
    regenerar.add_argument("--fuente", required=True, help="Manifiesto JSON con las fuentes.")
    regenerar.add_argument("--salida", default=None, help="Directorio donde escribir el dataset.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(json.dumps({"name": "itv-es", "version": __version__}, ensure_ascii=False))
        return 0
    if args.comando == "tarifas":
        return _cmd_tarifas(args)
    if args.comando == "datos":
        return _cmd_datos(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
