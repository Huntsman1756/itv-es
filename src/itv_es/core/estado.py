"""Resumen del estado del dataset publicado: cobertura, fechas y fuentes."""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from itv_es.core.comparador import COMUNIDAD_DE_PROVINCIA, PROVINCIAS_POR_CP

DIRECTORIO_DATOS = Path(__file__).resolve().parents[1] / "data"
RUTA_ESTACIONES = DIRECTORIO_DATOS / "estaciones.json"
RUTA_COBERTURA = DIRECTORIO_DATOS / "cobertura.json"
TEXTO_NO_INCLUIDA = "no incluida (sin fuente oficial)"


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(letra)
    )
    return " ".join(sin_tildes.lower().split())


@lru_cache(maxsize=1)
def _cobertura() -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(RUTA_COBERTURA.read_text(encoding="utf-8")))


def comunidades_excluidas() -> list[dict[str, Any]]:
    """Entradas de ``cobertura.json`` de las comunidades sin fuente oficial."""
    return [dict(entrada) for entrada in _cobertura() if not entrada.get("incluida")]


def _comunidad_de(texto: str) -> str | None:
    """Comunidad a la que pertenece una provincia, un código postal o un nombre."""
    if texto.isdigit():
        provincia = PROVINCIAS_POR_CP.get(texto[:2]) if len(texto) >= 2 else None
        return provincia[1] if provincia else None
    for provincia, comunidad in COMUNIDAD_DE_PROVINCIA.items():
        if _normalizar(provincia) == texto:
            return comunidad
    return None


def texto_no_incluida(entrada: dict[str, Any]) -> str:
    """Mensaje visible de una comunidad excluida con el motivo de la cobertura."""
    return f"{entrada['comunidad']}: {TEXTO_NO_INCLUIDA}. {entrada['motivo']}"


def comunidad_no_incluida(consulta: str | None) -> dict[str, Any] | None:
    """Entrada de cobertura si ``consulta`` (comunidad, provincia o CP) está excluida.

    Devuelve ``None`` cuando la consulta no identifica una comunidad excluida.
    """
    if not isinstance(consulta, str) or not consulta.strip():
        return None
    texto = _normalizar(consulta)
    excluidas = {_normalizar(entrada["comunidad"]): entrada for entrada in comunidades_excluidas()}
    if texto in excluidas:
        entrada = excluidas[texto]
    else:
        comunidad = _comunidad_de(texto)
        entrada = excluidas.get(_normalizar(comunidad)) if comunidad else None
    if entrada is None:
        return None
    return {
        "comunidad": entrada["comunidad"],
        "motivo": entrada["motivo"],
        "texto": texto_no_incluida(entrada),
    }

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
