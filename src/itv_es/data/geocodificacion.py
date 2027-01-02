"""Geocodificación de estaciones con el geocodificador oficial CartoCiudad.

Consulta la API pública ``candidates`` de CartoCiudad con la dirección,
municipio y provincia de la estación. Devuelve un registro de geocodificación
con ``lat``/``lon``, la procedencia (``geocodificado_fuente`` y ``fuente_url``)
y ``motivo`` si no se pudo resolver. Si CartoCiudad no encuentra la dirección,
devuelve un candidato de otra provincia o falla la petición, las coordenadas
quedan a ``None`` con el motivo documentado y nunca se consulta otro proveedor.
La estación de entrada no se modifica.
"""

from __future__ import annotations

import json
import unicodedata
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

FUENTE_GEOCODIFICADOR = "CartoCiudad"
URL_CARTO_CIUDAD = "https://www.cartociudad.es/geocoder/api/geocoder"
URL_CANDIDATOS = f"{URL_CARTO_CIUDAD}/candidates"
USER_AGENT = "itv-es/0.1 (+https://github.com/Huntsman1756/itv-es)"
TIMEOUT_POR_DEFECTO = 10.0


def _descargar_http(url: str) -> str:
    peticion = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(peticion, timeout=TIMEOUT_POR_DEFECTO) as respuesta:
        return respuesta.read().decode("utf-8", "replace")


def _normalizar(texto: Any) -> str:
    if not isinstance(texto, str):
        return ""
    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto)
        if unicodedata.category(caracter) != "Mn"
    )
    return " ".join(sin_tildes.lower().split())


def _resultado(
    estacion: dict[str, Any],
    *,
    lat: float | None = None,
    lon: float | None = None,
    motivo: str | None = None,
) -> dict[str, Any]:
    return {
        "id": estacion.get("id"),
        "lat": lat,
        "lon": lon,
        "geocodificado_fuente": FUENTE_GEOCODIFICADOR,
        "fuente_url": URL_CARTO_CIUDAD,
        "motivo": motivo,
    }


def _candidato_valido(
    candidatos: list[Any], municipio: str, provincia: str
) -> dict[str, Any] | None:
    for candidato in candidatos:
        if not isinstance(candidato, dict):
            continue
        if _normalizar(candidato.get("province")) != _normalizar(provincia):
            continue
        if _normalizar(candidato.get("muni")) != _normalizar(municipio):
            continue
        return candidato
    return None


def geocodificar_estacion(
    estacion: dict[str, Any],
    *,
    descargar: Callable[[str], str] = _descargar_http,
) -> dict[str, Any]:
    """Geocodifica una estación con CartoCiudad sin modificar el registro de entrada."""
    direccion = estacion.get("direccion") or estacion.get("calle")
    municipio = estacion.get("municipio")
    provincia = estacion.get("provincia")
    textos = (direccion, municipio, provincia)
    if not all(isinstance(valor, str) and valor.strip() for valor in textos):
        return _resultado(estacion, motivo="Dirección, municipio o provincia incompletos")

    consulta = f"{direccion.strip()}, {municipio.strip()}, {provincia.strip()}"
    url = f"{URL_CANDIDATOS}?{urllib.parse.urlencode({'q': consulta})}"
    try:
        datos = json.loads(descargar(url))
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de red deja la estación documentada
        return _resultado(estacion, motivo=f"Error al consultar CartoCiudad: {exc}")
    if not isinstance(datos, list):
        return _resultado(estacion, motivo="Respuesta de CartoCiudad con formato inesperado")

    candidato = _candidato_valido(datos, municipio, provincia)
    if candidato is None:
        if not datos:
            motivo = "CartoCiudad no encontró la dirección"
        else:
            motivo = "CartoCiudad no encontró coincidencia en el municipio y provincia"
        return _resultado(estacion, motivo=motivo)

    try:
        lat = round(float(candidato["lat"]), 6)
        lon = round(float(candidato["lng"]), 6)
    except (KeyError, TypeError, ValueError):
        return _resultado(estacion, motivo="CartoCiudad devolvió coordenadas inválidas")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return _resultado(estacion, motivo="CartoCiudad devolvió coordenadas inválidas")
    return _resultado(estacion, lat=lat, lon=lon)


def geocodificar_estaciones(
    estaciones: list[dict[str, Any]],
    *,
    descargar: Callable[[str], str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Geocodifica con CartoCiudad solo las estaciones sin coordenadas.

    Las que ya tienen ``lat``/``lon`` quedan intactas (ni se consultan ni se
    copian). En las geocodificadas se añaden ``geocodificado_fuente`` y
    ``geocodificado_url`` al final del registro, sin tocar su ``fuente_url``
    original. Las que no se resuelven quedan con ``lat``/``lon`` a ``None`` y su
    motivo en el resumen devuelto.
    """
    if descargar is None:
        descargar = _descargar_http
    nuevas: list[dict[str, Any]] = []
    geocodificadas: list[str] = []
    sin_resolver: dict[str, str] = {}
    for estacion in estaciones:
        if estacion.get("lat") is not None and estacion.get("lon") is not None:
            nuevas.append(estacion)
            continue
        resultado = geocodificar_estacion(estacion, descargar=descargar)
        nueva = dict(estacion)
        if resultado["lat"] is not None and resultado["lon"] is not None:
            nueva["lat"] = resultado["lat"]
            nueva["lon"] = resultado["lon"]
            nueva["geocodificado_fuente"] = resultado["geocodificado_fuente"]
            nueva["geocodificado_url"] = resultado["fuente_url"]
            geocodificadas.append(estacion["id"])
        else:
            sin_resolver[estacion["id"]] = resultado["motivo"]
        nuevas.append(nueva)
    resumen = {
        "fuente": FUENTE_GEOCODIFICADOR,
        "geocodificadas": geocodificadas,
        "sin_resolver": sin_resolver,
    }
    return nuevas, resumen
