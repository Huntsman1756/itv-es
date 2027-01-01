"""Búsqueda pura de estaciones ITV por texto y por proximidad geográfica.

``buscar`` consulta el dataset publicado por código postal, municipio y provincia
normalizando tildes y mayúsculas («merida» encuentra «Mérida»). ``sugerencias``
propone municipios o provincias parecidos (distancia de edición) cuando la
consulta no coincide con nada, y ``buscar_cercanas`` ordena las estaciones con
coordenadas por distancia Haversine en km de más cercana a más lejana.
"""

from __future__ import annotations

import difflib
import json
import math
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

RUTA_ESTACIONES = Path(__file__).resolve().parents[1] / "data" / "estaciones.json"
RADIO_TIERRA_KM = 6371.0
CORTE_SUGERENCIAS = 0.6


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(letra)
    )
    return " ".join(sin_tildes.lower().split())


@lru_cache(maxsize=1)
def _estaciones() -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(RUTA_ESTACIONES.read_text(encoding="utf-8")))


def buscar(texto: str) -> list[dict[str, Any]]:
    """Estaciones cuyo código postal, municipio o provincia coincide con ``texto``."""
    consulta = _normalizar(texto)
    if not consulta:
        return []
    es_cp = consulta.isdigit()
    resultados = []
    for estacion in _estaciones():
        nombres = (_normalizar(estacion["municipio"]), _normalizar(estacion["provincia"]))
        cp = estacion["codigo_postal"]
        if any(consulta in nombre for nombre in nombres) or (
            es_cp and cp is not None and cp.startswith(consulta)
        ):
            resultados.append(dict(estacion))
    return resultados


def buscar_comunidad(comunidad: str) -> list[dict[str, Any]]:
    """Estaciones cuya comunidad autónoma coincide con ``comunidad``."""
    filtro = _normalizar(comunidad)
    if not filtro:
        return []
    return [
        dict(estacion)
        for estacion in _estaciones()
        if filtro in _normalizar(estacion["comunidad_autonoma"])
    ]


def sugerencias(texto: str, limite: int = 5) -> list[str]:
    """Municipios y provincias parecidos a ``texto``, de más a menos semejante."""
    consulta = _normalizar(texto)
    if not consulta or limite < 1:
        return []
    nombres: dict[str, str] = {}
    for estacion in _estaciones():
        for nombre in (estacion["municipio"], estacion["provincia"]):
            nombres.setdefault(_normalizar(nombre), nombre)
    parecidos = difflib.get_close_matches(
        consulta, sorted(nombres), n=limite, cutoff=CORTE_SUGERENCIAS
    )
    return [nombres[clave] for clave in parecidos]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    rad = math.radians
    dlat = rad(lat2 - lat1)
    dlon = rad(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(rad(lat1)) * math.cos(rad(lat2)) * math.sin(dlon / 2) ** 2
    )
    return 2 * RADIO_TIERRA_KM * math.asin(math.sqrt(a))


def buscar_cercanas(lat: float, lon: float, limite: int = 10) -> list[dict[str, Any]]:
    """Estaciones con coordenadas ordenadas por distancia Haversine en km.

    Cada resultado incluye ``distancia_km`` redondeada a dos decimales. Las
    estaciones sin coordenadas en el dataset no se devuelven.
    """
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError(f"Coordenadas fuera de rango: lat={lat!r}, lon={lon!r}")
    if limite < 1:
        return []
    cercanas = []
    for estacion in _estaciones():
        if estacion["lat"] is None or estacion["lon"] is None:
            continue
        distancia = _haversine_km(lat, lon, estacion["lat"], estacion["lon"])
        cercanas.append({**estacion, "distancia_km": round(distancia, 2)})
    cercanas.sort(key=lambda estacion: (estacion["distancia_km"], estacion["id"]))
    return cercanas[:limite]


def fuente_comun(estaciones: list[dict[str, Any]]) -> str | None:
    """URL de la fuente de los registros devueltos, o ``None`` si no hay registros."""
    fuentes = sorted({estacion["fuente_url"] for estacion in estaciones
                      if estacion.get("fuente_url")})
    return fuentes[0] if fuentes else None
