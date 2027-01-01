"""Resumen del estado del dataset publicado: cobertura, fechas y fuentes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DIRECTORIO_DATOS = Path(__file__).resolve().parents[1] / "data"
RUTA_ESTACIONES = DIRECTORIO_DATOS / "estaciones.json"
RUTA_COBERTURA = DIRECTORIO_DATOS / "cobertura.json"


def resumen() -> dict[str, Any]:
    """Total de estaciones, comunidades cubiertas, fechas y fuentes del dataset.

    Las comunidades cubiertas salen de ``cobertura.json`` (entradas con
    ``incluida: true``) y las fechas y fuentes de los metadatos de cada estación.
    """
    estaciones = json.loads(RUTA_ESTACIONES.read_text(encoding="utf-8"))
    cobertura = json.loads(RUTA_COBERTURA.read_text(encoding="utf-8"))
    return {
        "total_estaciones": len(estaciones),
        "comunidades_cubiertas": sorted(
            entrada["comunidad"] for entrada in cobertura if entrada["incluida"]
        ),
        "fechas_actualizacion": sorted({e["capturado_en"] for e in estaciones}),
        "fuentes": sorted({e["fuente_url"] for e in estaciones}),
    }
