"""Recolector idempotente de estaciones ITV con procedencia.

Fuente implementada: portal de datos abiertos de Cataluña
(``analisi.transparenciacatalunya.cat``, dataset Socrata ``7dyp-y4dd``),
listado en ``docs/autopilot/fuentes.md``. La fuente publica JSON con campos en
catalán (``estaci``, ``denominaci``, ``adre_a``, ``cp``, ``municipi``,
``serveis_territorials``, ``lat``, ``long``, ``tel_atenc_public``) y no
publica URL de cita previa directa, por lo que ``url_cita`` queda en ``null``.

La salida se ordena por ``id`` y no depende del orden ni del número de
ejecuciones; cualquier registro incompleto o con formato inesperado aborta la
recolección con ``EstacionInvalidaError`` en vez de devolver datos a medias.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

FUENTE_URL_CATALUNA = "https://analisi.transparenciacatalunya.cat/resource/7dyp-y4dd.json"
COMUNIDAD_AUTONOMA_CATALUNA = "Cataluña"

_RE_CENTRO = re.compile(r"^[A-Za-z0-9-]+$")
_RE_CP = re.compile(r"^\d{5}$")
_RE_ENTERO = re.compile(r"^-?\d+$")

# Campos que deben venir como texto no vacío en cada fila de la fuente.
_CAMPOS_TEXTO = {
    "estaci": "código de centro",
    "denominaci": "nombre",
    "operador": "operador",
    "adre_a": "dirección",
    "cp": "código postal",
    "municipi": "municipio",
    "serveis_territorials": "provincia",
}


# Esquema esperado de la fuente: campos que el recolector lee por nombre en cada fila.
CAMPOS_FUENTE_OBLIGATORIOS = (*_CAMPOS_TEXTO, "lat", "long", "tel_atenc_public")


class EstacionInvalidaError(ValueError):
    """La fuente no cumple el esquema esperado o trae registros incompletos."""


def _texto(fila: dict[str, Any], campo: str, idx: int) -> str:
    valor = fila.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        etiqueta = fila.get("estaci") or f"fila {idx}"
        raise EstacionInvalidaError(
            f"Registro {etiqueta} (índice {idx}): campo obligatorio '{campo}' "
            f"({_CAMPOS_TEXTO[campo]}) ausente, vacío o no textual"
        )
    return " ".join(valor.split())


def _coordenada(fila: dict[str, Any], campo: str, idx: int, limite: float) -> float:
    valor = fila.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo obligatorio "
            f"'{campo}' ausente, vacío o no textual: {valor!r}"
        )
    if not _RE_ENTERO.match(valor.strip()):
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo '{campo}' "
            f"no es un entero de microgrados: {valor!r}"
        )
    numero = round(int(valor) / 1_000_000, 6)
    if not -limite <= numero <= limite:
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo '{campo}' "
            f"fuera de rango: {numero!r}"
        )
    return numero


def _telefono(fila: dict[str, Any], idx: int) -> str:
    valor = fila.get("tel_atenc_public")
    if not isinstance(valor, str) or not valor.strip():
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo obligatorio "
            f"'tel_atenc_public' (teléfono) ausente, vacío o no textual: {valor!r}"
        )
    return " ".join(valor.split())


def _es_ruta(texto: str) -> bool:
    if not texto or len(texto) >= 4096 or "\n" in texto:
        return False
    try:
        return Path(texto).is_file()
    except OSError:
        return False


def _cargar_filas(origen: str | Path | list[dict[str, Any]]) -> list[Any]:
    if isinstance(origen, list):
        return origen
    try:
        if isinstance(origen, Path):
            contenido = origen.read_text(encoding="utf-8")
        elif isinstance(origen, str):
            contenido = (
                Path(origen).read_text(encoding="utf-8") if _es_ruta(origen) else origen
            )
        else:
            raise EstacionInvalidaError(
                f"Entrada no soportada: {type(origen).__name__}; se espera ruta, JSON o lista"
            )
        return json.loads(contenido)
    except (OSError, json.JSONDecodeError) as exc:
        raise EstacionInvalidaError(f"No se pudo leer el JSON de la fuente: {exc}") from exc


def _normalizar(
    fila: Any, idx: int, fuente_url: str, capturado_en: str
) -> dict[str, Any]:
    if not isinstance(fila, dict):
        raise EstacionInvalidaError(
            f"Registro índice {idx}: se esperaba un objeto JSON, no {type(fila).__name__}"
        )
    centro = _texto(fila, "estaci", idx)
    if not _RE_CENTRO.match(centro):
        raise EstacionInvalidaError(
            f"Registro índice {idx}: código de centro inesperado: {centro!r}"
        )
    codigo_postal = _texto(fila, "cp", idx)
    if not _RE_CP.match(codigo_postal):
        raise EstacionInvalidaError(
            f"Registro {centro} (índice {idx}): código postal inesperado: {codigo_postal!r}"
        )
    return {
        "id": f"es-ct-{centro.lower()}",
        "nombre": _texto(fila, "denominaci", idx),
        "operador": _texto(fila, "operador", idx),
        "direccion": _texto(fila, "adre_a", idx),
        "codigo_postal": codigo_postal,
        "municipio": _texto(fila, "municipi", idx),
        "provincia": _texto(fila, "serveis_territorials", idx),
        "comunidad_autonoma": COMUNIDAD_AUTONOMA_CATALUNA,
        "lat": _coordenada(fila, "lat", idx, 90),
        "lon": _coordenada(fila, "long", idx, 180),
        "telefono": _telefono(fila, idx),
        "url_cita": None,
        "fuente_url": fuente_url,
        "capturado_en": capturado_en,
    }


def recolectar_estaciones(
    origen: str | Path | list[dict[str, Any]],
    *,
    capturado_en: str,
    fuente_url: str = FUENTE_URL_CATALUNA,
) -> list[dict[str, Any]]:
    """Recolecta, valida, normaliza y ordena por ``id`` las estaciones ITV.

    ``origen`` puede ser una ruta local, el texto JSON de la fuente o la lista
    ya parseada. Cualquier registro inválido lanza ``EstacionInvalidaError``
    con el registro problemático; no se devuelve una lista parcial.
    """
    try:
        capturado = date.fromisoformat(capturado_en).isoformat()
    except (TypeError, ValueError) as exc:
        raise EstacionInvalidaError(
            f"capturado_en no es una fecha ISO (YYYY-MM-DD): {capturado_en!r}"
        ) from exc
    if not isinstance(fuente_url, str) or not fuente_url.startswith(("http://", "https://")):
        raise EstacionInvalidaError(f"fuente_url inválida: {fuente_url!r}")

    filas = _cargar_filas(origen)
    if not isinstance(filas, list) or not filas:
        raise EstacionInvalidaError(
            "La fuente debe ser una lista JSON no vacía de estaciones; "
            f"recibido: {type(filas).__name__}"
        )

    estaciones = [_normalizar(fila, idx, fuente_url, capturado) for idx, fila in enumerate(filas)]
    vistos: set[str] = set()
    for estacion in estaciones:
        if estacion["id"] in vistos:
            raise EstacionInvalidaError(
                f"Registro {estacion['id']}: identificador duplicado en la fuente"
            )
        vistos.add(estacion["id"])
    return sorted(estaciones, key=lambda estacion: estacion["id"])
