"""Recolector idempotente de estaciones ITV con procedencia.

Fuente implementada: portal de datos abiertos de Cataluña
(``analisi.transparenciacatalunya.cat``, dataset Socrata ``7dyp-y4dd``),
listado en ``docs/autopilot/fuentes.md``. La fuente publica JSON con campos en
catalán (``estaci``, ``denominaci``, ``adre_a``, ``cp``, ``municipi``,
``serveis_territorials``, ``lat``, ``long``, ``tel_atenc_public``) y no
publica URL de cita previa directa, por lo que ``url_cita`` queda en ``null``.

Fuente implementada en la parte 2: directorio «Dónde pasar la ITV» de AECA-ITV
(``www.aeca-itv.com``, listado en ``docs/autopilot/fuentes.md``), que publica el
índice de las estaciones de toda España con la comunidad etiquetada en el
filtro del mapa y, en cada página de estación, un bloque JSON-LD con nombre,
dirección, código postal, provincia, coordenadas, teléfono y operador. En esa
fuente ``url_cita`` queda en ``null``: el botón de cita solo aparece en cada
página de estación y este dataset se reconstruye desde el índice y el JSON-LD.

La salida se ordena por ``id`` y no depende del orden ni del número de
ejecuciones; cualquier registro incompleto o con formato inesperado aborta la
recolección con ``EstacionInvalidaError`` en vez de devolver datos a medias.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from itv_es.core.comparador import COMUNIDAD_DE_PROVINCIA, PROVINCIAS_POR_CP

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
    # La exportación CSV publica puntos de millar: 41.399.458 son 41399458 microgrados.
    limpio = valor.strip().replace(".", "")
    if not _RE_ENTERO.match(limpio):
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo '{campo}' "
            f"no es un entero de microgrados: {valor!r}"
        )
    numero = round(int(limpio) / 1_000_000, 6)
    if not -limite <= numero <= limite:
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo '{campo}' "
            f"fuera de rango: {numero!r}"
        )
    return numero


def _telefono(fila: dict[str, Any], idx: int) -> str | None:
    if "tel_atenc_public" not in fila:
        # La fuente no publica teléfono para algunas estaciones (2 de 50 en Cataluña).
        return None
    valor = fila.get("tel_atenc_public")
    if not isinstance(valor, str) or not valor.strip():
        raise EstacionInvalidaError(
            f"Registro {fila.get('estaci') or idx} (índice {idx}): campo obligatorio "
            f"'tel_atenc_public' (teléfono) ausente, vacío o no textual: {valor!r}"
        )
    return " ".join(valor.split())


_RE_MAPA = re.compile(r"q=(-?\d+(?:\.\d+)?)\+(-?\d+(?:\.\d+)?)")


def _coordenadas(fila: dict[str, Any], idx: int) -> tuple[float, float]:
    """Latitud y longitud en grados decimales: la fuente publica los microgrados
    sin ceros finales (``4.189.709`` es 41,897090), y el enlace de Google Maps del
    registro conserva los decimales originales cuando está."""
    lat = _coordenada(fila, "lat", idx, 90)
    lon = _coordenada(fila, "long", idx, 180)
    enlace = fila.get("localitzador_a_google_maps")
    if isinstance(enlace, dict):
        enlace = enlace.get("url")
    coincide = _RE_MAPA.search(enlace) if isinstance(enlace, str) else None
    if coincide is None:
        return lat, lon
    return round(float(coincide.group(1)), 6), round(float(coincide.group(2)), 6)


def _validar_capturado(capturado_en: str) -> str:
    try:
        return date.fromisoformat(capturado_en).isoformat()
    except (TypeError, ValueError) as exc:
        raise EstacionInvalidaError(
            f"capturado_en no es una fecha ISO (YYYY-MM-DD): {capturado_en!r}"
        ) from exc


def _es_ruta(texto: str) -> bool:
    if not texto or len(texto) >= 4096 or "\n" in texto:
        return False
    try:
        return Path(texto).is_file()
    except OSError:
        return False


# Cabeceras de la exportación CSV de Socrata (mismos datos que la fuente JSON).
_COLUMNAS_CSV_CATALUNA = {
    "Estació": "estaci",
    "Denominació": "denominaci",
    "Operador": "operador",
    "Adreça": "adre_a",
    "CP": "cp",
    "Municipi": "municipi",
    "Tel. Atenc. Public": "tel_atenc_public",
    "Latitud": "lat",
    "Longitud": "long",
    "Serveis Territorials": "serveis_territorials",
    "Localitzador a Google Maps": "localitzador_a_google_maps",
}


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
    except OSError as exc:
        raise EstacionInvalidaError(f"No se pudo leer el JSON de la fuente: {exc}") from exc
    if contenido.lstrip().startswith('"Estació"'):
        return [
            {
                _COLUMNAS_CSV_CATALUNA.get(clave, clave): valor
                for clave, valor in fila.items()
                if valor != ""  # celda vacía = campo ausente, igual que en la fuente JSON
            }
            for fila in csv.DictReader(io.StringIO(contenido))
        ]
    try:
        return json.loads(contenido)
    except json.JSONDecodeError as exc:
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
    coordenadas = _coordenadas(fila, idx)
    return {
        "id": f"es-ct-{centro.lower()}",
        "nombre": _texto(fila, "denominaci", idx),
        "operador": _texto(fila, "operador", idx),
        "direccion": _texto(fila, "adre_a", idx),
        "codigo_postal": codigo_postal,
        "municipio": _texto(fila, "municipi", idx),
        "provincia": _texto(fila, "serveis_territorials", idx),
        "comunidad_autonoma": COMUNIDAD_AUTONOMA_CATALUNA,
        "lat": coordenadas[0],
        "lon": coordenadas[1],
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
    capturado = _validar_capturado(capturado_en)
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


# ---------------------------------------------------------------------------
# Fuente AECA-ITV (parte 2): directorio nacional de estaciones
# ---------------------------------------------------------------------------

FUENTE_URL_AECA = "https://www.aeca-itv.com/la-itv/donde-pasar-la-itv/"
_URL_FICHA_AECA = "https://www.aeca-itv.com/map-location/"

# Etiquetas (``term_id``) del filtro de comunidades del índice de AECA y su
# código ISO 3166-2:ES, que forma el ``id`` de cada registro.
_COMUNIDADES_AECA = {
    "63": ("Galicia", "ga"),
    "52": ("Asturias", "as"),
    "55": ("Cantabria", "cb"),
    "12": ("País Vasco", "pv"),
    "61": ("Navarra", "nc"),
    "62": ("La Rioja", "ri"),
}

# Prefijos de código postal de estas comunidades: (provincia canónica,
# comunidad). AECA deja ``addressRegion`` vacío o lo publica erróneo en algunas
# fichas, así que el código postal manda cuando está en el ámbito.
_PROVINCIAS_POR_CP = {
    "01": ("Álava", "País Vasco"),
    "15": ("A Coruña", "Galicia"),
    "20": ("Guipúzcoa", "País Vasco"),
    "26": ("La Rioja", "La Rioja"),
    "27": ("Lugo", "Galicia"),
    "31": ("Navarra", "Navarra"),
    "32": ("Ourense", "Galicia"),
    "33": ("Asturias", "Asturias"),
    "36": ("Pontevedra", "Galicia"),
    "39": ("Cantabria", "Cantabria"),
    "48": ("Vizcaya", "País Vasco"),
}

# Valores de ``addressRegion`` publicados por AECA (en minúsculas) → provincia.
_PROVINCIAS_AECA = {
    "a coruña": "A Coruña",
    "la coruña": "A Coruña",
    "lugo": "Lugo",
    "ourense": "Ourense",
    "pontevedra": "Pontevedra",
    "asturias": "Asturias",
    "cantabria": "Cantabria",
    "álava": "Álava",
    "vitoria/gasteiz": "Álava",
    "guipúzcoa": "Guipúzcoa",
    "gipuzkoa": "Guipúzcoa",
    "vizcaya": "Vizcaya",
    "navarra": "Navarra",
    "la rioja": "La Rioja",
}

_RE_SLUG = re.compile(r"^[a-z0-9-]+$")
_RE_JSON_LD = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.DOTALL)
_ANCLA_MARCADORES = "new MapifyPro.Google(center,zoom,"


def _cargar_html(origen: str | Path) -> str:
    if isinstance(origen, Path):
        return origen.read_text(encoding="utf-8")
    if isinstance(origen, str):
        return Path(origen).read_text(encoding="utf-8") if _es_ruta(origen) else origen
    raise EstacionInvalidaError(
        f"Entrada no soportada: {type(origen).__name__}; se espera ruta o HTML"
    )


def _nodos_json(datos: Any):
    if isinstance(datos, dict):
        yield datos
        for valor in datos.values():
            yield from _nodos_json(valor)
    elif isinstance(datos, list):
        for valor in datos:
            yield from _nodos_json(valor)


def extraer_marcadores(indice: str | Path) -> list[dict[str, Any]]:
    """Extrae el arreglo de marcadores del índice de AECA (todas las estaciones).

    El índice es una página HTML con el arreglo en JavaScript de MapifyPro, con
    literales JS (``!0``) que no son JSON válido.
    """
    texto = _cargar_html(indice)
    inicio = texto.find(_ANCLA_MARCADORES)
    if inicio < 0:
        raise EstacionInvalidaError(
            "El índice de AECA no contiene el arreglo de marcadores de MapifyPro"
        )
    abre = texto.find("[", inicio)
    if abre < 0:
        raise EstacionInvalidaError("El índice de AECA no abre el arreglo de marcadores")
    salida: list[str] = []
    profundidad = 0
    en_cadena = False
    escape = False
    posicion = abre
    while posicion < len(texto):
        letra = texto[posicion]
        if en_cadena:
            salida.append(letra)
            if escape:
                escape = False
            elif letra == "\\":
                escape = True
            elif letra == '"':
                en_cadena = False
        elif letra == '"':
            en_cadena = True
            salida.append(letra)
        elif letra in "[{":
            profundidad += 1
            salida.append(letra)
        elif letra in "]}":
            profundidad -= 1
            salida.append(letra)
            if profundidad == 0:
                break
        elif texto[posicion : posicion + 2] in ("!0", "!1"):  # booleanos de JavaScript
            salida.append("true" if texto[posicion + 1] == "0" else "false")
            posicion += 1
        else:
            salida.append(letra)
        posicion += 1
    else:
        raise EstacionInvalidaError("El arreglo de marcadores de AECA no está cerrado")
    try:
        marcadores = json.loads("".join(salida))
    except json.JSONDecodeError as exc:
        raise EstacionInvalidaError(f"Marcadores de AECA ilegibles: {exc}") from exc
    if not isinstance(marcadores, list) or not marcadores:
        raise EstacionInvalidaError("El índice de AECA no publica ninguna estación")
    return marcadores


def extraer_fichas(fichas: str | Path) -> list[dict[str, Any]]:
    """Nodos ``LocalBusiness`` del JSON-LD de las páginas de estación de AECA."""
    texto = _cargar_html(fichas)
    nodos: list[dict[str, Any]] = []
    for bloque in _RE_JSON_LD.findall(texto):
        try:
            datos = json.loads(bloque)
        except json.JSONDecodeError as exc:
            raise EstacionInvalidaError(f"JSON-LD de AECA ilegible: {exc}") from exc
        for nodo in _nodos_json(datos):
            tipos = nodo.get("@type")
            tipos = [tipos] if isinstance(tipos, str) else tipos
            if isinstance(tipos, list) and "LocalBusiness" in tipos:
                nodos.append(nodo)
    if not nodos:
        raise EstacionInvalidaError(
            "Las fichas de AECA no contienen ningún nodo JSON-LD LocalBusiness"
        )
    return nodos


def _campo_texto(objeto: Any, campo: str, descripcion: str, contexto: str) -> str:
    valor = objeto.get(campo) if isinstance(objeto, dict) else None
    if not isinstance(valor, str) or not valor.strip():
        raise EstacionInvalidaError(
            f"{contexto}: campo obligatorio '{campo}' ({descripcion}) ausente, "
            f"vacío o no textual: {valor!r}"
        )
    return " ".join(valor.split())


def _coordenada_aeca(geo: Any, campo: str, limite: float, contexto: str) -> float:
    valor = geo.get(campo) if isinstance(geo, dict) else None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise EstacionInvalidaError(
            f"{contexto}: campo obligatorio 'geo.{campo}' ausente o no numérico: {valor!r}"
        )
    numero = round(float(valor), 6)
    if not -limite <= numero <= limite:
        raise EstacionInvalidaError(f"{contexto}: 'geo.{campo}' fuera de rango: {numero!r}")
    return numero


def _normalizar_aeca(
    nodo: dict[str, Any], slug: str, comunidad: str, cc: str, capturado: str
) -> dict[str, Any]:
    contexto = f"Estación {slug}"
    url = nodo.get("url")
    if not isinstance(url, str) or not url.startswith(_URL_FICHA_AECA):
        raise EstacionInvalidaError(f"{contexto}: url de ficha inesperada: {url!r}")
    if url.rstrip("/").split("/")[-1] != slug:
        raise EstacionInvalidaError(f"{contexto}: la ficha publica otra estación: {url}")
    direccion = nodo.get("address")
    if not isinstance(direccion, dict):
        raise EstacionInvalidaError(
            f"{contexto}: campo 'address' ausente o no objeto: {direccion!r}"
        )
    codigo_postal = _campo_texto(direccion, "postalCode", "código postal", contexto)
    if not _RE_CP.match(codigo_postal):
        raise EstacionInvalidaError(f"{contexto}: código postal inesperado: {codigo_postal!r}")
    provincia_cp = _PROVINCIAS_POR_CP.get(codigo_postal[:2])
    if provincia_cp is not None:
        provincia, comunidad_cp = provincia_cp
        if comunidad_cp != comunidad:
            raise EstacionInvalidaError(
                f"{contexto}: el código postal {codigo_postal} ({provincia}) "
                f"no pertenece a {comunidad}"
            )
    else:
        region = direccion.get("addressRegion")
        provincia = (
            _PROVINCIAS_AECA.get(region.strip().lower()) if isinstance(region, str) else None
        )
        if provincia is None:
            raise EstacionInvalidaError(
                f"{contexto}: provincia no resoluble (addressRegion={region!r}, "
                f"código postal {codigo_postal} fuera del ámbito)"
            )
    organizacion = nodo.get("parentOrganization")
    if not isinstance(organizacion, dict):
        raise EstacionInvalidaError(
            f"{contexto}: campo 'parentOrganization' ausente o no objeto: {organizacion!r}"
        )
    geo = nodo.get("geo")
    return {
        "id": f"es-{cc}-{slug}",
        "nombre": _campo_texto(nodo, "name", "nombre", contexto),
        "operador": _campo_texto(organizacion, "name", "operador", contexto),
        "direccion": _campo_texto(direccion, "streetAddress", "dirección", contexto),
        "codigo_postal": codigo_postal,
        "municipio": _campo_texto(direccion, "addressLocality", "municipio", contexto),
        "provincia": provincia,
        "comunidad_autonoma": comunidad,
        "lat": _coordenada_aeca(geo, "latitude", 90, contexto),
        "lon": _coordenada_aeca(geo, "longitude", 180, contexto),
        "telefono": _campo_texto(nodo, "telephone", "teléfono", contexto),
        "url_cita": None,
        "fuente_url": url,
        "capturado_en": capturado,
    }


def recolectar_estaciones_aeca(
    indice: str | Path, fichas: str | Path, *, capturado_en: str
) -> list[dict[str, Any]]:
    """Recolecta, valida, normaliza y ordena por ``id`` las estaciones AECA-ITV.

    ``indice`` es el HTML del directorio, donde AECA etiqueta cada estación con
    su comunidad, y ``fichas`` el HTML de las páginas de estación con su
    JSON-LD. Solo se publican las comunidades de ``_COMUNIDADES_AECA`` (el
    resto queda para la parte 3); una estación de esas comunidades sin ficha,
    con un código postal de otra comunidad o con campos ausentes aborta la
    recolección con ``EstacionInvalidaError``: no se publica a medias.
    """
    capturado = _validar_capturado(capturado_en)
    nodos: dict[str, dict[str, Any]] = {}
    for nodo in extraer_fichas(fichas):
        url = nodo.get("url")
        slug = url.rstrip("/").split("/")[-1] if isinstance(url, str) else None
        if not isinstance(slug, str) or not _RE_SLUG.match(slug):
            raise EstacionInvalidaError(f"Ficha de AECA con url sin estación: {url!r}")
        if slug in nodos:
            raise EstacionInvalidaError(f"Ficha duplicada en la fuente: {slug}")
        nodos[slug] = nodo

    estaciones: list[dict[str, Any]] = []
    for indice_fila, marca in enumerate(extraer_marcadores(indice)):
        if not isinstance(marca, dict):
            raise EstacionInvalidaError(
                f"Marcador índice {indice_fila}: se esperaba un objeto JSON"
            )
        etiquetas = marca.get("data_tags")
        claves = {str(clave) for clave in (etiquetas if isinstance(etiquetas, (dict, list)) else [])}
        alcance = [valor for clave, valor in _COMUNIDADES_AECA.items() if clave in claves]
        if not alcance:
            continue  # otra comunidad: fuera del alcance de esta parte
        if len(alcance) > 1:
            raise EstacionInvalidaError(
                f"Marcador índice {indice_fila}: etiquetas de varias comunidades: {alcance}"
            )
        comunidad, cc = alcance[0]
        slug = marca.get("post_name")
        if not isinstance(slug, str) or not _RE_SLUG.match(slug):
            raise EstacionInvalidaError(
                f"Marcador índice {indice_fila}: código de estación inesperado: {slug!r}"
            )
        nodo = nodos.get(slug)
        if nodo is None:
            raise EstacionInvalidaError(
                f"Estación {slug} ({comunidad}) sin ficha en la fuente: no se publica a medias"
            )
        estaciones.append(_normalizar_aeca(nodo, slug, comunidad, cc, capturado))

    if not estaciones:
        raise EstacionInvalidaError("La fuente no publica estaciones de las comunidades buscadas")
    vistos: set[str] = set()
    for estacion in estaciones:
        if estacion["id"] in vistos:
            raise EstacionInvalidaError(
                f"Registro {estacion['id']}: identificador duplicado en la fuente"
            )
        vistos.add(estacion["id"])
    return sorted(estaciones, key=lambda estacion: estacion["id"])


def serializar_dataset(estaciones: list[dict[str, Any]]) -> str:
    """Serializa el dataset con un registro por línea y sin sangrado."""
    lineas = [json.dumps(estacion, ensure_ascii=False, separators=(",", ":")) for estacion in estaciones]
    return "[\n" + ",\n".join(lineas) + "\n]\n"


FUENTE_URL_CASTILLA_Y_LEON = (
    "https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/"
    "centros-de-inspeccion-tecnica-de-vehiculos-en-castilla-y-leon/exports/csv"
)
_CAMPOS_CYL = ("nombre", "codigo_de_estacion", "empresa", "direccion", "localidad",
               "codigo_postal", "provincia", "telefonos")
_PROVINCIAS_CYL = dict(zip(
    ["ÁVILA", "BURGOS", "LEÓN", "PALENCIA", "SALAMANCA", "SEGOVIA", "SORIA", "VALLADOLID", "ZAMORA"],
    ["Ávila", "Burgos", "León", "Palencia", "Salamanca", "Segovia", "Soria", "Valladolid", "Zamora"]))
FUENTE_URL_CASTILLA_LA_MANCHA = (
    "https://datosabiertos.castillalamancha.es/conjunto-datos/"
    "estaciones-de-itv-autorizadas-en-el-territorio-de-castilla-la-mancha"
)
_CAMPOS_CLM = ("CODIGO", "SOCIEDAD", "DIRECCIÓN", "C.P.", "POBLACIÓN", "PROVINCIA", "TELEFONO")
_PROVINCIAS_CLM = dict(zip(
    ["02", "13", "16", "19", "45"],
    ("Albacete", "Ciudad Real", "Cuenca", "Guadalajara", "Toledo")))
FUENTE_URL_MADRID = "https://www.comunidad.madrid/industria/inspeccion-tecnica-vehiculos-itv"
FUENTE_URL_ARAGON = "https://www.aragon.es/itv/directorio-de-estaciones"
_RE_CANONICA_ARAGON = re.compile(r'<link[^>]*rel="canonical"[^>]*>', re.IGNORECASE)


def _leer_csv(origen, codificacion):
    if isinstance(origen, Path):
        return origen.read_bytes().decode(codificacion)
    if isinstance(origen, str):
        return Path(origen).read_bytes().decode(codificacion) if _es_ruta(origen) else origen
    raise EstacionInvalidaError("Entrada no soportada")


def _fila_csv(fila, campos, ctx):
    salida = {}
    for campo in campos:
        valor = fila.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            raise EstacionInvalidaError(f"{ctx}: falta '{campo}'")
        salida[campo] = " ".join(valor.split())
    return salida


def _nueva_estacion(i, nombre, operador, direccion, cp, municipio, provincia, comunidad,
                    telefono, fuente_url, capturado):
    if not all((i, nombre, municipio, provincia, comunidad, fuente_url, capturado)):
        raise EstacionInvalidaError("Falta un campo obligatorio")
    if cp is not None and not _RE_CP.match(cp):
        raise EstacionInvalidaError(f"CP inesperado: {cp!r}")
    return {"id": i, "nombre": nombre, "operador": operador, "direccion": direccion,
            "codigo_postal": cp, "municipio": municipio, "provincia": provincia,
            "comunidad_autonoma": comunidad, "lat": None, "lon": None, "telefono": telefono,
            "url_cita": None, "fuente_url": fuente_url, "capturado_en": capturado}


def _validar_y_ordenar(estaciones):
    if not estaciones:
        raise EstacionInvalidaError("Fuente vacía")
    ids = [e["id"] for e in estaciones]
    if len(set(ids)) != len(ids):
        raise EstacionInvalidaError("ID duplicado")
    return sorted(estaciones, key=lambda e: e["id"])


def _normalizar_direccion(direccion):
    sin_tildes = unicodedata.normalize("NFKD", direccion).encode("ascii", "ignore").decode("ascii")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sin_tildes.lower()).split())


def _claves_estacion(estacion):
    claves = [("dir", _normalizar_direccion(estacion["direccion"]),
               estacion["codigo_postal"])]
    if estacion.get("lat") is not None and estacion.get("lon") is not None:
        # ponytail: redondeo a 4 decimales (~11 m); ajustar si salen duplicados más lejanos.
        claves.append(("geo", round(estacion["lat"], 4), round(estacion["lon"], 4)))
    return claves


def deduplicar_estaciones(nuevas, existentes=()):
    """Descarta las estaciones nuevas que repiten dirección y CP o coordenadas.

    Compara contra ``existentes`` y entre las propias nuevas, conservando la
    primera por ``id``; las existentes se devuelven siempre intactas.
    """
    vistas = {clave for estacion in existentes for clave in _claves_estacion(estacion)}
    resultado = []
    for estacion in sorted(nuevas, key=lambda e: e["id"]):
        claves = _claves_estacion(estacion)
        if any(clave in vistas for clave in claves):
            continue
        vistas.update(claves)
        resultado.append(estacion)
    return resultado


def _titulo_es(texto):
    particulas = {"de", "del", "la", "las", "los", "el", "y"}
    return " ".join(p.lower() if i and p.lower() in particulas else p.capitalize()
                    for i, p in enumerate(" ".join(texto.split()).split()))


def _recolectar_csv(origen, capturado_en, codificacion, campos, convertir):
    capturado = _validar_capturado(capturado_en)
    lector = csv.DictReader(io.StringIO(_leer_csv(origen, codificacion)), delimiter=";")
    faltan = [c for c in campos if c not in (lector.fieldnames or [])]
    if faltan:
        raise EstacionInvalidaError(f"CSV sin columnas {faltan}")
    estaciones = []
    for idx, fila in enumerate(lector):
        if not any((v or "").strip() for v in fila.values() if isinstance(v, str)):
            continue
        estaciones.append(convertir(_fila_csv(fila, campos, f"Fila {idx}"), capturado))
    return _validar_y_ordenar(estaciones)


def recolectar_estaciones_castilla_leon(origen, *, capturado_en):
    def convertir(d, capturado):
        provincia = _PROVINCIAS_CYL.get(d["provincia"].upper())
        if provincia is None:
            raise EstacionInvalidaError(f"Provincia inesperada: {d['provincia']!r}")
        nombre = d["nombre"].removeprefix("ESTACIÓN INSPECCIÓN TÉCNICA DE VEHÍCULOS (ITV): ")
        return _nueva_estacion(
            f"es-cl-{d['codigo_de_estacion']}", nombre, d["empresa"], d["direccion"],
            d["codigo_postal"].zfill(5), d["localidad"], provincia, "Castilla y León",
            d["telefonos"], FUENTE_URL_CASTILLA_Y_LEON, capturado)
    return _recolectar_csv(origen, capturado_en, "utf-8-sig", _CAMPOS_CYL, convertir)


def recolectar_estaciones_castilla_la_mancha(origen, *, capturado_en):
    def convertir(d, capturado):
        cp, codigo = d["C.P."].zfill(5), d["CODIGO"]
        provincia = _PROVINCIAS_CLM.get(cp[:2])
        if provincia is None:
            raise EstacionInvalidaError(f"CP fuera de la comunidad: {cp!r}")
        poblacion = _titulo_es(d["POBLACIÓN"])
        return _nueva_estacion(
            f"es-cm-{codigo}", f"ITV {codigo}", d["SOCIEDAD"], d["DIRECCIÓN"],
            cp, poblacion, provincia, "Castilla-La Mancha", d["TELEFONO"],
            FUENTE_URL_CASTILLA_LA_MANCHA, capturado)
    return _recolectar_csv(origen, capturado_en, "latin-1", _CAMPOS_CLM, convertir)
def recolectar_estaciones_madrid(origen, *, capturado_en):
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    inicio = texto.find("A continuación, se incluye un listado")
    if inicio < 0:
        raise EstacionInvalidaError("Falta el listado de Madrid")
    resto = texto[inicio:]
    for corte in ('<div class="table-wrapper', "<table"):
        if corte in resto:
            resto = resto[: resto.index(corte)]
    resto = re.sub(r"</p>", "\n#FIN#\n", resto)
    resto = re.sub(r"<br\s*/?>", "\n", resto)
    resto = re.sub(r"<strong>(.*?)</strong>", r"\n#MUNI#\1\n", resto, flags=re.DOTALL)
    plano = html.unescape(re.sub(r"<[^>]+>", " ", resto))
    entradas, actual, municipio = [], [], None

    def cerrar():
        if actual and municipio:
            entradas.append((municipio, "\n".join(actual)))
        actual.clear()

    for linea in plano.splitlines():
        linea = " ".join(linea.split())
        if not linea:
            continue
        if linea.startswith("#MUNI#"):
            valor = linea[len("#MUNI#"):].strip()
            if any(c.isalpha() for c in valor):
                cerrar()
                municipio = valor
            elif actual:
                actual[-1] += valor
        elif linea == "#FIN#":
            cerrar()
        elif re.match(r"^\d{4}\s", linea):
            cerrar()
            actual.append(linea)
        elif actual:
            actual.append(linea)
    cerrar()

    estaciones = []
    for municipio, entrada in entradas:
        lineas = [x.strip() for x in entrada.splitlines() if x.strip()]
        primera = re.match(r"^(\d{4})\s+(.+)$", lineas[0]) if lineas else None
        if not primera or len(lineas) < 2:
            raise EstacionInvalidaError(f"Estación de Madrid inesperada: {entrada!r}")
        codigo, operador = primera.group(1), primera.group(2).strip()
        partes = re.split(r"\s+Tel[.:]?\s*", " ".join(lineas[1:]), maxsplit=1, flags=re.IGNORECASE)
        if len(partes) != 2:
            raise EstacionInvalidaError(f"Falta teléfono en {codigo}")
        limpio = _titulo_es(municipio)
        estaciones.append(_nueva_estacion(
            f"es-md-{codigo}", f"ITV {codigo}", operador,
            " ".join(partes[0].split()).strip(" .,"), None, limpio, "Madrid",
            "Comunidad de Madrid", " ".join(partes[1].split()).strip(" ."),
            FUENTE_URL_MADRID, capturado))
    return _validar_y_ordenar(estaciones)


def _texto_plano(fragmento):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def _extraer_aragon(bloque, ctx):
    def campo(patron, nombre):
        m = re.search(patron, bloque, re.DOTALL)
        if not m:
            raise EstacionInvalidaError(f"{ctx}: falta {nombre}")
        return m.group(1)

    nombre = _texto_plano(campo(r'<h1[^>]*id="header-title"[^>]*>(.*?)</h1>', "nombre"))
    telefono = _texto_plano(campo(r">Teléfono</p>\s*<p[^>]*>\s*<a[^>]*>(.*?)</a>", "teléfono"))
    ubicacion = _texto_plano(campo(r">Ubicación</p>\s*<p[^>]*>(.*?)</p>", "ubicación"))
    sufijo = re.search(r",\s*(\d{5})\s+([^,]+),\s*([^,]+)\s*$", ubicacion)
    if not sufijo:
        raise EstacionInvalidaError(f"{ctx}: ubicación inesperada")
    direccion = re.split(r"\s*,?\s*(?:Coordenadas GPS:|Coordenadsas:|GPS:)",
                         ubicacion[: sufijo.start()], maxsplit=1)[0].strip(" ,")
    indice = bloque.find("Estación número")
    ficha = _texto_plano(bloque[indice : indice + 600]) if indice >= 0 else ""
    numero = re.search(r"Estaci[oó]n n[uú]mero\s*:?\s*(\d+)", ficha)
    empresa = re.search(r"Empresa\s*:?\s*(.+?)(?:\s+N[uú]mero de acreditaci[oó]n|$)", ficha)
    if not numero or not empresa:
        raise EstacionInvalidaError(f"{ctx}: ficha incompleta")
    return nombre, telefono, direccion, sufijo, numero.group(1), empresa.group(1).strip()


def recolectar_estaciones_aragon(origen, *, capturado_en):
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    etiquetas = list(_RE_CANONICA_ARAGON.finditer(texto))
    if not etiquetas:
        raise EstacionInvalidaError("Aragón sin fichas canónicas")
    estaciones = []
    for i, etiqueta in enumerate(etiquetas):
        fin = etiquetas[i + 1].start() if i + 1 < len(etiquetas) else len(texto)
        href = re.search(r'href="([^"]+)"', etiqueta.group(0))
        if not href or not href.group(1).startswith("https://www.aragon.es/-/itv-"):
            raise EstacionInvalidaError("URL de Aragón inesperada")
        url = href.group(1)
        nombre, telefono, direccion, sufijo, codigo, operador = _extraer_aragon(
            texto[etiqueta.start() : fin], f"Ficha {url}")
        provincia, municipio = sufijo.group(3).strip(), sufijo.group(2).strip()
        if provincia not in {"Huesca", "Zaragoza", "Teruel"}:
            raise EstacionInvalidaError(f"Provincia inesperada: {provincia!r}")
        estaciones.append(_nueva_estacion(
            f"es-ar-{codigo}", nombre, operador, direccion, sufijo.group(1), municipio,
            provincia, "Aragón", telefono, url, capturado))
    return _validar_y_ordenar(estaciones)


# ---------------------------------------------------------------------------
# Fuentes oficiales de la parte 3: C. Valenciana y Extremadura
# ---------------------------------------------------------------------------

DIRECTORIO_DATOS = Path(__file__).resolve().parent

FUENTE_URL_VALENCIA = (
    "https://dadesobertes.gva.es/dataset/f5b0a27c-0ae5-41a4-93bb-d18ea34243ec/resource/"
    "d33abc4d-daa6-4977-a4c8-499e626d27b3/download/estaciones-itv.json"
)
FUENTE_URL_EXTREMADURA = "https://www.juntaex.es/documents/77055/5801338/Estaciones_ITV.xlsx"

_PROVINCIAS_VALENCIA = {"ALICANTE": "Alicante", "CASTELLÓN": "Castellón", "VALENCIA": "Valencia"}
_CAMPOS_VALENCIA = ("tipo_estacion", "provincia", "municipio", "cp", "direccion", "num_estacion",
                    "email")
_XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_CABECERA_EXTREMADURA = ("NOMBRE", "GESTIÓN", "Nº ESTACIÓN", "CORREO ELECTRÓNICO", "TELÉFONO",
                         "DIRECCIÓN")
_PROVINCIAS_EXTREMADURA = {"06": "Badajoz", "10": "Cáceres"}
_RE_CP_MUNICIPIO = re.compile(r"^(\d{5})\s+(.+)$")


def recolectar_estaciones_valencia(origen, *, capturado_en):
    """Estaciones de la Comunitat Valenciana (dadesobertes.gva.es, CC BY).

    La ficha no publica teléfono ni coordenadas y el operador es el dominio de
    ``email``; el código postal ``0`` de las estaciones móviles y agrícolas es ``null``.
    """
    capturado = _validar_capturado(capturado_en)
    filas = _cargar_filas(origen)
    if isinstance(filas, dict) and isinstance(filas.get("data"), list):
        filas = filas["data"]  # la ficha JSON de GVA envuelve la lista en "data"
    if not isinstance(filas, list):
        raise EstacionInvalidaError(f"Fuente de Valencia inesperada: {type(filas).__name__}")
    estaciones = []
    for idx, fila in enumerate(filas):
        datos = {c: _campo_texto(fila, c, c, f"Fila {idx}") for c in _CAMPOS_VALENCIA}
        provincia = _PROVINCIAS_VALENCIA.get(datos["provincia"].upper())
        if provincia is None:
            raise EstacionInvalidaError(f"Fila {idx}: provincia inesperada: {datos['provincia']!r}")
        estaciones.append(_nueva_estacion(
            f"es-vc-{datos['num_estacion']}", f"ITV {datos['num_estacion']}",
            datos["email"].rsplit("@", 1)[-1].split(".")[0], datos["direccion"],
            None if datos["cp"] == "0" else datos["cp"].zfill(5),
            _titulo_es(datos["municipio"]), provincia, "Comunitat Valenciana", None,
            FUENTE_URL_VALENCIA, capturado))
    return _validar_y_ordenar(estaciones)


def _filas_xlsx(origen):
    """Filas de la primera hoja de un XLSX como listas de textos (stdlib)."""
    datos = Path(origen).read_bytes() if isinstance(origen, (str, Path)) else origen
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as libro:
            compartidas = []
            if "xl/sharedStrings.xml" in libro.namelist():
                raiz = ET.fromstring(libro.read("xl/sharedStrings.xml"))
                compartidas = ["".join(t.text or "" for t in si.iter(_XLSX + "t")) for si in raiz]
            hoja = ET.fromstring(libro.read("xl/worksheets/sheet1.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        raise EstacionInvalidaError(f"XLSX ilegible: {exc}") from exc
    filas = []
    for fila in hoja.iter(_XLSX + "row"):
        valores = [""] * 6
        for celda in fila.iter(_XLSX + "c"):
            columna = 0
            for letra in "".join(c for c in celda.get("r", "A") if c.isalpha()):
                columna = columna * 26 + (ord(letra) - ord("A") + 1)
            valor = celda.find(_XLSX + "v")
            if celda.get("t") == "inlineStr":
                texto = "".join(t.text or "" for t in celda.iter(_XLSX + "t"))
            elif valor is None or valor.text is None:
                texto = ""
            else:
                texto = compartidas[int(valor.text)] if celda.get("t") == "s" else valor.text
            if 1 <= columna <= 6:
                valores[columna - 1] = texto
        filas.append(valores)
    if not filas or tuple(filas[0]) != _CABECERA_EXTREMADURA:
        raise EstacionInvalidaError(
            f"XLSX sin la cabecera {list(_CABECERA_EXTREMADURA)}: {filas[:1]!r}")
    return filas[1:]


def _partir_direccion(lineas):
    """Separa las líneas de dirección del par «CP municipio» que las cierra."""
    for posicion, linea in enumerate(lineas):
        coincide = _RE_CP_MUNICIPIO.match(linea)
        if coincide:
            resto = [otra for indice, otra in enumerate(lineas) if indice != posicion]
            return resto, coincide.group(1), coincide.group(2)
    return lineas, None, None


def recolectar_estaciones_extremadura(origen, *, capturado_en):
    """Estaciones de Extremadura desde el XLSX oficial de la Junta.

    Cada estación ocupa varias filas: la primera trae nombre, gestión, número,
    teléfono y la primera línea de dirección, y las siguientes (sin nombre) añaden
    teléfonos y dirección hasta la línea «CP municipio». Las «estaciones móviles
    adscritas» no se publican (no tienen dirección ni teléfono propios), pero su
    fila sirve de respaldo cuando falta el CP en las filas propias.
    """
    capturado = _validar_capturado(capturado_en)
    bloques = []
    for fila in _filas_xlsx(origen):
        celdas = [" ".join((valor or "").split()) for valor in fila]
        if celdas[0].startswith("Estación de ITV de"):
            bloques.append([celdas])
        elif bloques:
            bloques[-1].append(celdas)

    estaciones = []
    for bloque in bloques:
        nombre, gestion, numero, _correo, telefono, direccion = bloque[0]
        if not numero:
            raise EstacionInvalidaError(f"Estación de Extremadura sin número: {nombre!r}")
        continuacion = [fila for fila in bloque[1:] if not fila[0]]
        lineas = [linea for linea in [direccion] + [f[5] for f in continuacion] if linea]
        resto, cp, municipio = _partir_direccion(lineas)
        if cp is None:
            for fila in bloque[1:]:
                _, cp, municipio = _partir_direccion([fila[5]] if fila[5] else [])
                if cp is not None:
                    break
        provincia = _PROVINCIAS_EXTREMADURA.get((cp or "")[:2])
        if provincia is None or municipio is None:
            raise EstacionInvalidaError(f"Estación {numero} sin código postal de Extremadura")
        telefonos = [t for t in [telefono] + [f[4] for f in continuacion] if t]
        estaciones.append(_nueva_estacion(
            f"es-ex-{numero}", nombre, gestion or None, ", ".join(resto), cp,
            _titulo_es(municipio), provincia, "Extremadura", " / ".join(telefonos) or None,
            FUENTE_URL_EXTREMADURA, capturado))
    return _validar_y_ordenar(estaciones)


# ---------------------------------------------------------------------------
# Fuentes oficiales de la parte 2: Galicia y La Rioja
# ---------------------------------------------------------------------------

FUENTE_URL_GALICIA = (
    "https://abertos.xunta.gal/catalogo/territorio-vivienda-transporte/-/dataset/0304/"
    "estacions-inspeccion-tecnica-vehiculos"
)
FUENTE_URL_LA_RIOJA = "https://datos.gob.es/es/catalogo/a17002943-estaciones-itv-autorizadas"
_CAMPOS_GALICIA = ("NOME DA ESTACIÓN", "ENDEREZO", "CONCELLO", "CÓDIGO POSTAL", "PROVINCIA",
                   "SOLICITUDE DE CITA PREVIA", "COORDENADAS GMAPS")
_PROVINCIAS_GALICIA = ("A Coruña", "Lugo", "Ourense", "Pontevedra")
_RE_PREFIJO_ESTACION = re.compile(r"^Estaci[oó]n ITV (?:de|do|da|del)\s+", re.IGNORECASE)
_RE_GRADOS_MINUTOS = re.compile(r"(-?\d+)°\s*([\d.]+)['′]?")


def _grados_minutos(grados, minutos):
    valor = abs(int(grados)) + float(minutos) / 60
    return round(-valor if grados.startswith("-") else valor, 6)


def _coordenadas_galicia(texto, contexto):
    """Coordenadas del CSV gallego: grados con minutos decimales o decimales."""
    grados = _RE_GRADOS_MINUTOS.findall(texto)
    if len(grados) == 2:
        return _grados_minutos(*grados[0]), _grados_minutos(*grados[1])
    partes = texto.split(",")
    if len(partes) == 2:
        try:
            return round(float(partes[0]), 6), round(float(partes[1]), 6)
        except ValueError as exc:
            raise EstacionInvalidaError(f"{contexto}: coordenadas inesperadas: {texto!r}") from exc
    raise EstacionInvalidaError(f"{contexto}: coordenadas inesperadas: {texto!r}")


def _slug_galicia(nombre):
    texto = _RE_PREFIJO_ESTACION.sub("", nombre)
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")
    if not slug:
        raise EstacionInvalidaError(f"Estación de Galicia sin código resoluble: {nombre!r}")
    return slug


def recolectar_estaciones_galicia(origen, *, capturado_en):
    """Estaciones de Galicia desde el CSV de abertos.xunta.gal (CC BY-SA 4.0).

    La fuente no publica operador ni código de centro (el ``id`` sale del nombre),
    falta el teléfono en algunas estaciones y la cita previa es la URL de cada fila.
    El CSV viene en latin-1 y usa punto y coma como separador.
    """
    capturado = _validar_capturado(capturado_en)
    lector = csv.DictReader(io.StringIO(_leer_csv(origen, "latin-1")), delimiter=";")
    faltan = [c for c in _CAMPOS_GALICIA if c not in (lector.fieldnames or [])]
    if faltan:
        raise EstacionInvalidaError(f"CSV de Galicia sin columnas {faltan}")
    estaciones = []
    for idx, fila in enumerate(lector):
        if not any((v or "").strip() for v in fila.values() if isinstance(v, str)):
            continue
        datos = _fila_csv(fila, _CAMPOS_GALICIA, f"Fila {idx}")
        provincia = datos["PROVINCIA"]
        if provincia not in _PROVINCIAS_GALICIA:
            raise EstacionInvalidaError(f"Fila {idx}: provincia inesperada: {provincia!r}")
        lat, lon = _coordenadas_galicia(datos["COORDENADAS GMAPS"], f"Fila {idx}")
        nombre = datos["NOME DA ESTACIÓN"]
        telefono = " ".join((fila.get("TELÉFONO") or "").split()) or None
        estacion = _nueva_estacion(
            f"es-ga-itv-{_slug_galicia(nombre)}", nombre, None, datos["ENDEREZO"],
            datos["CÓDIGO POSTAL"], datos["CONCELLO"], provincia, "Galicia", telefono,
            FUENTE_URL_GALICIA, capturado)
        estacion["lat"], estacion["lon"] = lat, lon
        estacion["url_cita"] = datos["SOLICITUDE DE CITA PREVIA"]
        estaciones.append(estacion)
    return _validar_y_ordenar(estaciones)


def recolectar_estaciones_rioja(origen, *, capturado_en):
    """Estaciones de La Rioja desde el GeoJSON del WFS oficial (CC BY 4.0).

    La fuente publica código de estación, operador, dirección, municipio y punto
    geográfico; no publica teléfono ni código postal.
    """
    capturado = _validar_capturado(capturado_en)
    try:
        datos = json.loads(_cargar_html(origen))
    except json.JSONDecodeError as exc:
        raise EstacionInvalidaError(f"GeoJSON de La Rioja ilegible: {exc}") from exc
    elementos = datos.get("features") if isinstance(datos, dict) else None
    if not isinstance(elementos, list) or not elementos:
        raise EstacionInvalidaError("El GeoJSON de La Rioja no trae estaciones")
    estaciones = []
    for idx, elemento in enumerate(elementos):
        propiedades = elemento.get("properties") if isinstance(elemento, dict) else None
        geometria = elemento.get("geometry") if isinstance(elemento, dict) else None
        if not isinstance(propiedades, dict) or not isinstance(geometria, dict):
            raise EstacionInvalidaError(f"Elemento {idx} de La Rioja sin propiedades o geometría")
        coordenadas = geometria.get("coordinates")
        if (geometria.get("type") != "Point" or not isinstance(coordenadas, list)
                or len(coordenadas) < 2):
            raise EstacionInvalidaError(f"Elemento {idx} de La Rioja sin punto geográfico")
        codigo = propiedades.get("Estacion")
        if isinstance(codigo, bool) or not isinstance(codigo, int):
            raise EstacionInvalidaError(f"Elemento {idx} de La Rioja sin código de estación")
        contexto = f"Estación {codigo} de La Rioja"
        estacion = _nueva_estacion(
            f"es-ri-{codigo}", f"ITV {codigo}",
            _campo_texto(propiedades, "Nombre", "operador", contexto),
            _campo_texto(propiedades, "Direccion", "dirección", contexto), None,
            _campo_texto(propiedades, "Municipio", "municipio", contexto), "La Rioja",
            "La Rioja", None, FUENTE_URL_LA_RIOJA, capturado)
        estacion["lat"] = round(float(coordenadas[1]), 6)
        estacion["lon"] = round(float(coordenadas[0]), 6)
        estaciones.append(estacion)
    return _validar_y_ordenar(estaciones)


FUENTE_URL_ANDALUCIA = "https://www.veiasa.es/itv/estaciones-itv/estaciones-fijas"
FUENTE_URL_CANARIAS = (
    "https://www.gobiernodecanarias.org/industria/temas/itv/Estaciones_ITV/itv_canarias.json"
)
FUENTE_URL_BALEARES = "https://www.conselldemallorca.es/itv"
FUENTE_URL_MURCIA = "https://mui.carm.es/web/mui/listado-de-estaciones-itv-autorizadas"
FUENTE_URL_CEUTA = "https://www.itevelesa.com/es/nuestras-estaciones/itv-ceuta"
FUENTE_URL_MELILLA = "https://melilla.ivesur.es/?page_id=247"


def _provincia_de_cp(cp, comunidad, contexto):
    esperado = PROVINCIAS_POR_CP.get((cp or "")[:2])
    if esperado is None or esperado[1] != comunidad:
        raise EstacionInvalidaError(f"{contexto}: CP fuera de {comunidad}: {cp!r}")
    return esperado[0]


def _slug_comunidad(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")
    if not slug:
        raise EstacionInvalidaError(f"Estación sin código resoluble: {texto!r}")
    return slug


def _telefono_opcional(texto):
    valor = " ".join((texto or "").split())
    return valor or None


def _fijar_coordenadas(estacion, lat, lon, contexto):
    try:
        latitud, longitud = round(float(lat), 6), round(float(lon), 6)
    except (TypeError, ValueError) as exc:
        raise EstacionInvalidaError(
            f"{contexto}: coordenadas no decimales: {lat!r}, {lon!r}"
        ) from exc
    if not -90 <= latitud <= 90 or not -180 <= longitud <= 180:
        raise EstacionInvalidaError(
            f"{contexto}: coordenadas fuera de rango: {latitud!r}, {longitud!r}"
        )
    estacion["lat"], estacion["lon"] = latitud, longitud


def recolectar_estaciones_andalucia(origen, *, capturado_en):
    """Estaciones fijas de Andalucía desde el HTML oficial de Veiasa.

    Fuente inventariada en ``docs/autopilot/fuentes.md`` (``FUENTE_URL_ANDALUCIA``).
    La página publica cada estación en una ficha HTML y sus coordenadas en un
    GeoJSON incrustado; el municipio se toma del nombre de la estación, que es
    el único dato de localidad que ofrece la fuente.
    """
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    coordenadas = {}
    for coincide in re.finditer(
        r'"geometry":\{"coordinates":\[(-?[\d.]+),(-?[\d.]+)\],"type":"Point"\},'
        r'"type":"Feature","properties":\{.*?"id":"(\d+)"',
        texto,
        re.DOTALL,
    ):
        coordenadas[coincide.group(3)] = (coincide.group(2), coincide.group(1))
    inicios = list(re.finditer(
        r'<div class="infomap-itv-element hidden accordion" id="itv(\d+)">', texto
    ))
    if not inicios:
        raise EstacionInvalidaError("La página de Veiasa no contiene estaciones")
    estaciones = []
    for posicion, inicio in enumerate(inicios):
        fin = inicios[posicion + 1].start() if posicion + 1 < len(inicios) else len(texto)
        bloque = texto[inicio.start():fin]
        codigo = inicio.group(1)
        contexto = f"Estación {codigo} de Andalucía"
        nombre_m = re.search(r'card-header[^>]*>.*?<button[^>]*>(.*?)</button>', bloque, re.DOTALL)
        direccion_m = re.search(r"<strong>Dirección</strong>:\s*(.*?)<br", bloque, re.DOTALL)
        cp_m = re.search(r"<strong>Código postal</strong>:\s*(\d{5})", bloque)
        telefono_m = re.search(r"<strong>Teléfono</strong>:\s*(.*?)<br", bloque, re.DOTALL)
        if not nombre_m or not direccion_m or not cp_m:
            raise EstacionInvalidaError(f"{contexto}: ficha HTML incompleta")
        nombre = _texto_plano(nombre_m.group(1))
        direccion = _texto_plano(direccion_m.group(1)).strip(" .")
        cp = cp_m.group(1)
        provincia = _provincia_de_cp(cp, "Andalucía", contexto)
        municipio = re.sub(r"^(?:Estaci[oó]n\s+ITV|ITV)\s+", "", nombre, flags=re.IGNORECASE)
        estacion = _nueva_estacion(
            f"es-an-{codigo}", nombre, "Veiasa", direccion, cp,
            _titulo_es(municipio), provincia, "Andalucía",
            _telefono_opcional(telefono_m.group(1) if telefono_m else ""),
            FUENTE_URL_ANDALUCIA, capturado)
        if codigo in coordenadas:
            _fijar_coordenadas(estacion, *coordenadas[codigo], contexto)
        estaciones.append(estacion)
    return _validar_y_ordenar(estaciones)


def recolectar_estaciones_canarias(origen, *, capturado_en):
    """Estaciones de Canarias desde el JSON oficial de la Dirección General de
    Industria del Gobierno de Canarias.

    Fuente inventariada en ``docs/autopilot/fuentes.md`` (``FUENTE_URL_CANARIAS``).
    Cada registro trae código, isla, municipio, provincia, dirección, CP,
    teléfono, operador y web de cita; la fuente no publica coordenadas.
    """
    capturado = _validar_capturado(capturado_en)
    try:
        datos = json.loads(_cargar_html(origen))
    except json.JSONDecodeError as exc:
        raise EstacionInvalidaError(f"JSON de Canarias ilegible: {exc}") from exc
    filas = datos.get("EstacionesFuncionamiento") if isinstance(datos, dict) else None
    if not isinstance(filas, list) or not filas:
        raise EstacionInvalidaError("El JSON de Canarias no trae estaciones")
    estaciones = []
    for idx, fila in enumerate(filas):
        if not isinstance(fila, dict):
            raise EstacionInvalidaError(f"Estación {idx} de Canarias no es un objeto JSON")
        contexto = f"Estación {fila.get('CodigoITV') or idx} de Canarias"
        codigo = _campo_texto(fila, "CodigoITV", "código", contexto)
        cp = _campo_texto(fila, "CodigoPostal", "código postal", contexto)
        provincia = _provincia_de_cp(cp, "Canarias", contexto)
        provincia_fuente = _campo_texto(fila, "Provincia", "provincia", contexto)
        if provincia_fuente != provincia:
            raise EstacionInvalidaError(
                f"{contexto}: provincia {provincia_fuente!r} no coincide con CP {cp!r}"
            )
        estacion = _nueva_estacion(
            f"es-cn-{codigo}", _campo_texto(fila, "Nombre", "nombre", contexto),
            _telefono_opcional(fila.get("Operador") if isinstance(fila.get("Operador"), str)
                               else None),
            _campo_texto(fila, "Direccion", "dirección", contexto), cp,
            _campo_texto(fila, "Municipio", "municipio", contexto), provincia, "Canarias",
            _telefono_opcional(fila.get("Telefono") if isinstance(fila.get("Telefono"), str)
                               else None),
            FUENTE_URL_CANARIAS, capturado)
        web_cita = fila.get("WebCita")
        if isinstance(web_cita, str) and web_cita.startswith("http"):
            estacion["url_cita"] = web_cita
        estaciones.append(estacion)
    return _validar_y_ordenar(estaciones)


def recolectar_estaciones_baleares(origen, *, capturado_en):
    """Estaciones de Mallorca (Illes Balears) desde la ficha HTML oficial del
    Consell de Mallorca.

    Fuente inventariada en ``docs/autopilot/fuentes.md`` (``FUENTE_URL_BALEARES``).
    La ficha publica nombre, dirección con CP y municipio, teléfono y
    coordenadas en atributos ``data-latitude``/``data-longitude``.
    """
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    nombre_m = re.search(r'<h1 class="heading">(.*?)</h1>', texto, re.DOTALL)
    direccion_m = re.search(r'<p itemprop="address">(.*?)</p>', texto, re.DOTALL)
    if not nombre_m or not direccion_m:
        raise EstacionInvalidaError("La ficha de Baleares no contiene nombre y dirección")
    nombre = _texto_plano(nombre_m.group(1))
    direccion_completa = _texto_plano(direccion_m.group(1))
    sufijo = re.search(r",\s*(\d{5})\s+([^,]+?)(?:\.(?:\s|$)|$)", direccion_completa)
    if not sufijo:
        raise EstacionInvalidaError(f"Dirección de Baleares inesperada: {direccion_completa!r}")
    cp, municipio = sufijo.group(1), sufijo.group(2).strip()
    direccion = direccion_completa[:sufijo.start()].strip(" ,")
    provincia = _provincia_de_cp(cp, "Illes Balears", nombre)
    canonica = re.search(r'<link[^>]*rel="canonical"[^>]*>', texto, re.IGNORECASE)
    if canonica is None:
        canonica = re.search(r'<link[^>]*href="[^"]+"[^>]*rel="canonical"[^>]*>', texto, re.IGNORECASE)
    slug = None
    if canonica is not None:
        href = re.search(r'href="([^"]+)"', canonica.group(0))
        if href:
            slug = href.group(1).rstrip("/").split("/")[-1]
    if not slug or not _RE_SLUG.match(slug):
        slug = _slug_comunidad(nombre)
    telefono_m = re.search(r'<span itemprop="telephone">(.*?)(?:<|$)', texto, re.DOTALL)
    estacion = _nueva_estacion(
        f"es-ib-{slug}", nombre, "Consell de Mallorca", direccion, cp,
        _titulo_es(municipio), provincia, "Illes Balears",
        _telefono_opcional(telefono_m.group(1) if telefono_m else ""),
        FUENTE_URL_BALEARES, capturado)
    lat = re.search(r'data-latitude="(-?[\d.]+)"', texto)
    lon = re.search(r'data-longitude="(-?[\d.]+)"', texto)
    if lat and lon:
        _fijar_coordenadas(estacion, lat.group(1), lon.group(1), nombre)
    return _validar_y_ordenar([estacion])


_MURCIA_CABECERAS = {
    "codigo": "codigo", "cod": "codigo", "numero": "codigo",
    "codigo estacion": "codigo", "n estacion": "codigo",
    "estacion": "nombre", "nombre": "nombre", "denominacion": "nombre",
    "nombre estacion": "nombre",
    "direccion": "direccion", "domicilio": "direccion",
    "codigo postal": "codigo_postal", "cp": "codigo_postal",
    "municipio": "municipio", "localidad": "municipio",
    "telefono": "telefono",
}


def _normalizar_cabecera(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sin_tildes.lower()).split())


def recolectar_estaciones_murcia(origen, *, capturado_en):
    """Estaciones de la Región de Murcia desde la tabla HTML oficial del listado
    de estaciones ITV autorizadas de la CARM (MUI).

    Fuente inventariada en ``docs/autopilot/fuentes.md`` (``FUENTE_URL_MURCIA``).
    """
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    filas = None
    for tabla in re.findall(r"<table[^>]*>(.*?)</table>", texto, re.DOTALL | re.IGNORECASE):
        candidatas = re.findall(r"<tr[^>]*>(.*?)</tr>", tabla, re.DOTALL | re.IGNORECASE)
        if not candidatas:
            continue
        cabecera = [
            _MURCIA_CABECERAS.get(_normalizar_cabecera(_texto_plano(celda)))
            for celda in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", candidatas[0], re.DOTALL | re.IGNORECASE)
        ]
        if "codigo" in cabecera and "nombre" in cabecera and "direccion" in cabecera:
            filas = (cabecera, candidatas[1:])
            break
    if filas is None:
        raise EstacionInvalidaError("El HTML de Murcia no contiene la tabla de estaciones")
    cabecera, cuerpo = filas
    estaciones = []
    for idx, fila in enumerate(cuerpo):
        celdas = [
            _texto_plano(celda)
            for celda in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", fila, re.DOTALL | re.IGNORECASE)
        ]
        if not any(celdas):
            continue
        datos = {
            campo: celdas[pos] if pos < len(celdas) else ""
            for pos, campo in enumerate(cabecera) if campo is not None
        }
        contexto = f"Fila {idx} de Murcia"
        for campo in ("codigo", "nombre", "direccion", "codigo_postal", "municipio"):
            if not datos.get(campo):
                raise EstacionInvalidaError(f"{contexto}: falta '{campo}'")
        cp = datos["codigo_postal"].zfill(5)
        provincia = _provincia_de_cp(cp, "Región de Murcia", contexto)
        estacion = _nueva_estacion(
            f"es-mc-{datos['codigo']}", datos["nombre"], None, datos["direccion"], cp,
            datos["municipio"], provincia, "Región de Murcia",
            _telefono_opcional(datos.get("telefono")), FUENTE_URL_MURCIA, capturado)
        estaciones.append(estacion)
    return _validar_y_ordenar(estaciones)


def recolectar_estaciones_ceuta(origen, *, capturado_en):
    """Estaciones de Ceuta desde las páginas HTML del operador Itevelesa.

    Fuente inventariada en ``docs/autopilot/fuentes.md`` (``FUENTE_URL_CEUTA``).
    Cada página publica un bloque JSON-LD ``LocalBusiness`` con nombre,
    dirección, CP y teléfono; las coordenadas salen del mapa incrustado.
    """
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    nodos = []
    for bloque in _RE_JSON_LD.findall(texto):
        try:
            datos = json.loads(bloque)
        except json.JSONDecodeError as exc:
            raise EstacionInvalidaError(f"JSON-LD de Ceuta ilegible: {exc}") from exc
        for nodo in _nodos_json(datos):
            tipos = nodo.get("@type")
            tipos = [tipos] if isinstance(tipos, str) else tipos
            if isinstance(tipos, list) and "LocalBusiness" in tipos:
                nodos.append(nodo)
    if not nodos:
        raise EstacionInvalidaError("La página de Ceuta no contiene ningún LocalBusiness")
    mapa = re.search(r"!2d(-?[\d.]+)!3d(-?[\d.]+)", texto)
    estaciones = []
    for nodo in nodos:
        direccion = nodo.get("address")
        if not isinstance(direccion, dict):
            raise EstacionInvalidaError("Estación de Ceuta sin dirección JSON-LD")
        contexto = f"Estación {nodo.get('name') or '?'} de Ceuta"
        cp = _campo_texto(direccion, "postalCode", "código postal", contexto)
        provincia = _provincia_de_cp(cp, "Ceuta", contexto)
        url = nodo.get("url")
        slug = url.rstrip("/").split("/")[-1] if isinstance(url, str) else ""
        if not slug or not _RE_SLUG.match(slug):
            slug = _slug_comunidad(_campo_texto(nodo, "name", "nombre", contexto))
        telefono = nodo.get("telephone")
        if not isinstance(telefono, str) or not telefono.strip():
            telefono = direccion.get("telephone")
        estacion = _nueva_estacion(
            f"es-ce-{slug}", _campo_texto(nodo, "name", "nombre", contexto), "Itevelesa",
            _campo_texto(direccion, "streetAddress", "dirección", contexto), cp,
            _campo_texto(direccion, "addressLocality", "municipio", contexto),
            provincia, "Ceuta",
            _telefono_opcional(telefono if isinstance(telefono, str) else None),
            FUENTE_URL_CEUTA, capturado)
        if mapa:
            _fijar_coordenadas(estacion, mapa.group(2), mapa.group(1), contexto)
        estaciones.append(estacion)
    return _validar_y_ordenar(estaciones)


def recolectar_estaciones_melilla(origen, *, capturado_en):
    """Estaciones de Melilla desde la página HTML oficial de Ivesur.

    Fuente inventariada en ``docs/autopilot/fuentes.md`` (``FUENTE_URL_MELILLA``).
    La página lista las dos estaciones con su número y dirección; el CP, el
    municipio y el teléfono son los del pie de página oficial de Melilla.
    """
    capturado = _validar_capturado(capturado_en)
    texto = _cargar_html(origen)
    entradas = re.findall(
        r"<h2[^>]*>\s*(ESTACI[ÓO]N DE ITV[^<]*)</h2>\s*<p[^>]*>(.*?)</p>",
        texto,
        re.DOTALL | re.IGNORECASE,
    )
    if not entradas:
        raise EstacionInvalidaError("La página de Melilla no lista ninguna estación")
    cp_m = re.search(r"(\d{5})\s*-\s*Melilla", texto)
    if not cp_m:
        raise EstacionInvalidaError("La página de Melilla no publica el código postal")
    cp = cp_m.group(1)
    provincia = _provincia_de_cp(cp, "Melilla", "Melilla")
    telefono_m = re.search(r"\+34\s*(\d[\d\s]{7,}\d)", texto)
    telefono = _telefono_opcional(telefono_m.group(1) if telefono_m else "")
    estaciones = []
    for titulo, direccion_html in entradas:
        nombre = _texto_plano(titulo)
        numero = re.search(r"(\d+)\s*$", nombre)
        if not numero:
            raise EstacionInvalidaError(f"Estación de Melilla sin número: {nombre!r}")
        direccion = _texto_plano(direccion_html)
        estaciones.append(_nueva_estacion(
            f"es-ml-{numero.group(1)}", nombre, "Ivesur", direccion, cp, "Melilla",
            provincia, "Melilla", telefono, FUENTE_URL_MELILLA, capturado))
    return _validar_y_ordenar(estaciones)


# ---------------------------------------------------------------------------
# Cobertura, manifiesto de fuentes y dataset publicado
# ---------------------------------------------------------------------------

CAMPOS_ESTACION = (
    "id", "nombre", "operador", "direccion", "codigo_postal", "municipio", "provincia",
    "comunidad_autonoma", "lat", "lon", "telefono", "url_cita", "fuente_url", "capturado_en",
)
CAMPOS_ESTACION_OBLIGATORIOS = (
    "id", "nombre", "municipio", "provincia", "comunidad_autonoma", "fuente_url", "capturado_en",
)
# Procedencia de las coordenadas rellenadas al geocodificar (esquema 2.1).
CAMPOS_ESTACION_OPCIONALES = ("geocodificado_fuente", "geocodificado_url")
_SIN_LISTADO = "Sin listado oficial de estaciones ITV reutilizable en el portal de datos abiertos"
_SIN_LISTADO_LOCAL = "Sin listado oficial de estaciones ITV reutilizable localizado"
_SIN_LISTADO_AUTONOMICO = (
    "Sin listado oficial reutilizable: la página autonómica de ITV no declara "
    "condiciones de reutilización"
)
# id: (comunidad, licencia o None, motivo si no hay listado oficial reutilizable)
COMUNIDADES = {
    "es-an": ("Andalucía",
              ("Página oficial de Veiasa (Junta de Andalucía); "
               "sin condiciones de reutilización declaradas"), _SIN_LISTADO),
    "es-ar": ("Aragón", "CC BY 4.0", None),
    "es-as": ("Asturias", None, _SIN_LISTADO_AUTONOMICO),
    "es-cb": ("Cantabria", None,
              "Portal oficial con licencia CC BY 3.0 ES, pero sin listado de estaciones publicado"),
    "es-ce": ("Ceuta",
              ("Operador oficial (Itevelesa); "
               "sin condiciones de reutilización declaradas"), _SIN_LISTADO_LOCAL),
    "es-cl": ("Castilla y León", "CC BY 4.0", None),
    "es-cm": ("Castilla-La Mancha", "CC BY-SA 3.0 ES", None),
    "es-cn": ("Canarias",
              ("Portal oficial del Gobierno de Canarias; "
               "sin condiciones de reutilización declaradas"),
              ("El portal de datos abiertos solo publica estadísticas "
               "de inspecciones, no de estaciones")),
    "es-ct": ("Cataluña", "Condiciones de uso de los datos abiertos de la Generalitat", None),
    "es-ex": ("Extremadura", ("Documento oficial de la Junta de Extremadura; "
                              "sin licencia explícita de reutilización"), None),
    "es-ga": ("Galicia", "CC BY-SA 4.0", None),
    "es-nc": ("Navarra", None, _SIN_LISTADO_AUTONOMICO),
    "es-pv": ("País Vasco", None, _SIN_LISTADO_AUTONOMICO),
    "es-ri": ("La Rioja", "CC BY 4.0", None),
    "es-ib": ("Illes Balears",
              ("Página oficial del Consell de Mallorca; "
               "sin condiciones de reutilización declaradas"),
              ("Sin listado oficial reutilizable localizado "
               "(el portal de datos abiertos no responde)")),
    "es-mc": ("Región de Murcia",
              ("Página oficial de la CARM (MUI); "
               "sin condiciones de reutilización declaradas"), _SIN_LISTADO),
    "es-md": ("Comunidad de Madrid", "Aviso legal de la Comunidad de Madrid", None),
    "es-ml": ("Melilla",
              ("Operador oficial (Ivesur); "
               "sin condiciones de reutilización declaradas"), _SIN_LISTADO_LOCAL),
    "es-vc": ("Comunitat Valenciana", "CC BY", None),
}
# Fuentes que el manifiesto debe declarar y que el recolector llama siempre.
FUENTES_MANIFIESTO = ("cataluna", "castilla_leon", "castilla_la_mancha", "madrid", "aragon",
                      "valencia", "extremadura", "galicia", "rioja",
                      "andalucia", "canarias", "baleares",
                      "murcia", "ceuta", "melilla")
# Fuentes cuyos registros se deduplican contra el resto del dataset.
FUENTES_DEDUPLICADAS = ("andalucia", "canarias", "baleares", "murcia", "ceuta", "melilla")


def construir_cobertura(estaciones):
    """Cobertura por comunidad: incluidas con su recuento y ausentes con su motivo."""
    cubiertas = Counter(estacion["comunidad_autonoma"] for estacion in estaciones)
    conocidas = {datos[0] for datos in COMUNIDADES.values()}
    desconocidas = sorted(set(cubiertas) - conocidas)
    if desconocidas:
        raise EstacionInvalidaError(f"Comunidades desconocidas en el dataset: {desconocidas}")
    cobertura = []
    for cid, (comunidad, licencia, motivo) in COMUNIDADES.items():
        incluidas = cubiertas.get(comunidad, 0)
        if not incluidas and not motivo:
            raise EstacionInvalidaError(f"Comunidad {comunidad} sin registros y sin motivo")
        cobertura.append({
            "id": cid, "comunidad": comunidad, "incluida": bool(incluidas),
            "registros": incluidas, "licencia": licencia if incluidas else None,
            "motivo": None if incluidas else motivo,
        })
    return sorted(cobertura, key=lambda entrada: entrada["id"])


def validar_dataset(estaciones, cobertura):
    """Valida el dataset publicado y su cobertura; aborta con ``EstacionInvalidaError``."""
    if not isinstance(estaciones, list) or not estaciones:
        raise EstacionInvalidaError("El dataset debe ser una lista JSON no vacía de estaciones")
    ids = []
    for idx, estacion in enumerate(estaciones):
        campos = tuple(estacion) if isinstance(estacion, dict) else ()
        extras = campos[len(CAMPOS_ESTACION):]
        esperados = CAMPOS_ESTACION + tuple(c for c in CAMPOS_ESTACION_OPCIONALES if c in extras)
        if campos != esperados:
            raise EstacionInvalidaError(
                f"Registro índice {idx}: se esperaban los campos {list(CAMPOS_ESTACION)}"
            )
        faltan = [c for c in CAMPOS_ESTACION_OBLIGATORIOS if estacion[c] in (None, "")]
        if faltan:
            raise EstacionInvalidaError(f"Registro {estacion['id']}: faltan campos {faltan}")
        ids.append(estacion["id"])
    if len(set(ids)) != len(ids):
        raise EstacionInvalidaError("Identificador duplicado en el dataset")
    if ids != sorted(ids):
        raise EstacionInvalidaError("El dataset no está ordenado por id")
    # Esquema congelado: la instantánea v0.1.0 manda sobre la declaración viva.
    from itv_es.data.esquema import validar_registros  # import local: evita el ciclo

    congelado = validar_registros(estaciones, "estaciones")
    if congelado:
        raise EstacionInvalidaError("Esquema congelado: " + "; ".join(congelado))
    if not isinstance(cobertura, list) or not cobertura:
        raise EstacionInvalidaError("La cobertura debe ser una lista JSON no vacía")
    ids_cobertura = [entrada.get("id") for entrada in cobertura]
    if ids_cobertura != sorted(set(ids_cobertura)) or set(ids_cobertura) != set(COMUNIDADES):
        raise EstacionInvalidaError("La cobertura debe cubrir todas las comunidades por id único")
    cubiertas = Counter(estacion["comunidad_autonoma"] for estacion in estaciones)
    incluidas_cobertura = set()
    for entrada in cobertura:
        comunidad = COMUNIDADES[entrada["id"]][0]
        if entrada.get("comunidad") != comunidad:
            raise EstacionInvalidaError(f"Cobertura {entrada['id']}: comunidad inesperada")
        if entrada.get("incluida"):
            incluidas_cobertura.add(comunidad)
            if entrada.get("registros") != cubiertas.get(comunidad, 0):
                raise EstacionInvalidaError(f"Cobertura {entrada['id']}: recuento no coincide")
        elif cubiertas.get(comunidad) or not entrada.get("motivo"):
            raise EstacionInvalidaError(
                f"Cobertura {entrada['id']}: ausencia sin motivo o con registros"
            )
    if set(cubiertas) != incluidas_cobertura:
        raise EstacionInvalidaError("Hay comunidades del dataset marcadas como no incluidas")


def recolectar_desde_manifiesto(origen):
    """Recolecta todas las fuentes declaradas en un manifiesto JSON y las une por ``id``."""
    ruta = Path(origen)
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EstacionInvalidaError(f"No se pudo leer el manifiesto {ruta}: {exc}") from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("fuentes"), dict):
        raise EstacionInvalidaError("El manifiesto debe declarar 'capturado_en' y 'fuentes'")
    capturado = _validar_capturado(datos.get("capturado_en"))
    fuentes = datos["fuentes"]
    faltan = [nombre for nombre in FUENTES_MANIFIESTO if nombre not in fuentes]
    if faltan:
        raise EstacionInvalidaError(f"Faltan fuentes en el manifiesto: {faltan}")

    def camino(nombre, posicion=None):
        valor = fuentes[nombre]
        if posicion is not None:
            if not isinstance(valor, list) or len(valor) <= posicion:
                raise EstacionInvalidaError(f"La fuente {nombre!r} debe declarar una lista")
            valor = valor[posicion]
        if not isinstance(valor, str) or not valor:
            raise EstacionInvalidaError(f"Fuente {nombre!r} sin ruta de fichero")
        return Path(valor) if Path(valor).is_absolute() else ruta.parent / valor

    estaciones = []
    for nombre, recolectar in (
        ("cataluna", recolectar_estaciones),
        ("castilla_leon", recolectar_estaciones_castilla_leon),
        ("castilla_la_mancha", recolectar_estaciones_castilla_la_mancha),
        ("madrid", recolectar_estaciones_madrid),
        ("aragon", recolectar_estaciones_aragon),
        ("valencia", recolectar_estaciones_valencia),
        ("extremadura", recolectar_estaciones_extremadura),
        ("galicia", recolectar_estaciones_galicia),
        ("rioja", recolectar_estaciones_rioja),
        ("andalucia", recolectar_estaciones_andalucia),
        ("canarias", recolectar_estaciones_canarias),
        ("baleares", recolectar_estaciones_baleares),
        ("murcia", recolectar_estaciones_murcia),
        ("ceuta", recolectar_estaciones_ceuta),
        ("melilla", recolectar_estaciones_melilla),
    ):
        nuevas = recolectar(camino(nombre), capturado_en=capturado)
        if nombre in FUENTES_DEDUPLICADAS:
            nuevas = deduplicar_estaciones(nuevas, existentes=estaciones)
        estaciones += nuevas
    ids = [estacion["id"] for estacion in estaciones]
    if len(set(ids)) != len(ids):
        raise EstacionInvalidaError("Identificador duplicado entre fuentes")
    return sorted(estaciones, key=lambda estacion: estacion["id"])


def escribir_dataset(directorio, estaciones, cobertura):
    """Escribe ``estaciones.json`` y ``cobertura.json`` con un registro por línea."""
    destino = Path(directorio)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "estaciones.json").write_text(serializar_dataset(estaciones), encoding="utf-8")
    (destino / "cobertura.json").write_text(serializar_dataset(cobertura), encoding="utf-8")


def informe_cobertura_provincias(estaciones, cobertura=None):
    """Cruza las estaciones con las 52 provincias más Ceuta y Melilla.

    Devuelve el recuento por provincia, las provincias cubiertas, los huecos
    (territorios sin ninguna estación), los huecos que contradicen la cobertura
    declarada (comunidad marcada como incluida) y las anomalías de asignación
    de provincia, detectadas por código postal o por comunidad.
    """
    recuento = dict.fromkeys(sorted(COMUNIDAD_DE_PROVINCIA), 0)
    anomalias = []
    for estacion in estaciones:
        provincia = estacion["provincia"]
        comunidad = estacion["comunidad_autonoma"]
        codigo_postal = estacion.get("codigo_postal") or ""
        if provincia not in recuento:
            anomalias.append({
                "id": estacion["id"], "provincia": provincia,
                "comunidad_autonoma": comunidad, "codigo_postal": codigo_postal,
                "motivo": f"provincia desconocida: {provincia!r}",
            })
            continue
        recuento[provincia] += 1
        esperado = PROVINCIAS_POR_CP.get(codigo_postal[:2])
        if COMUNIDAD_DE_PROVINCIA[provincia] != comunidad:
            motivo = (f"la comunidad {comunidad!r} no coincide con "
                      f"la provincia {provincia!r}")
        elif esperado is None and codigo_postal:
            motivo = f"el código postal {codigo_postal!r} no es de ninguna provincia"
        elif esperado is not None and esperado[0] != provincia:
            motivo = (f"el código postal {codigo_postal!r} es de {esperado[0]}, "
                      f"no de {provincia!r}")
        else:
            continue
        anomalias.append({
            "id": estacion["id"], "provincia": provincia,
            "comunidad_autonoma": comunidad, "codigo_postal": codigo_postal,
            "motivo": motivo,
        })
    incluidas = {e["comunidad"] for e in cobertura or [] if e.get("incluida")}
    huecos = sorted(p for p, total in recuento.items() if not total)
    return {
        "estaciones_por_provincia": recuento,
        "provincias_cubiertas": sorted(p for p, total in recuento.items() if total),
        "huecos": huecos,
        "huecos_en_comunidades_incluidas": [
            p for p in huecos if COMUNIDAD_DE_PROVINCIA[p] in incluidas
        ],
        "anomalias": anomalias,
    }


def validar_ficheros(directorio):
    """Valida ``estaciones.json`` y ``cobertura.json`` publicados en ``directorio``."""
    ruta = Path(directorio)
    try:
        estaciones = json.loads((ruta / "estaciones.json").read_text(encoding="utf-8"))
        cobertura = json.loads((ruta / "cobertura.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EstacionInvalidaError(f"No se pudo leer el dataset de {ruta}: {exc}") from exc
    validar_dataset(estaciones, cobertura)
    informe = informe_cobertura_provincias(estaciones, cobertura)
    huecos = informe["huecos_en_comunidades_incluidas"]
    if huecos:
        raise EstacionInvalidaError(
            "Provincias sin estaciones en comunidades incluidas: " + ", ".join(huecos)
        )
    return {
        "ok": True,
        "registros": len(estaciones),
        "comunidades_incluidas": sorted(e["comunidad"] for e in cobertura if e["incluida"]),
        "comunidades_ausentes": sorted(e["comunidad"] for e in cobertura if not e["incluida"]),
        "informe_cobertura": informe,
    }
