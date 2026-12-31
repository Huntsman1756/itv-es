"""Punto de entrada del servidor MCP de itv-es (se implementa en Fase 2b)."""

from __future__ import annotations

import json
import sys

from itv_es import __version__


def main() -> int:
    print(
        json.dumps(
            {
                "name": "itv-es-mcp",
                "version": __version__,
                "status": "placeholder",
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
