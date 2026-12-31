"""Interfaz de línea de comandos JSON-first para itv-es."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from itv_es import __version__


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(json.dumps({"name": "itv-es", "version": __version__}, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
