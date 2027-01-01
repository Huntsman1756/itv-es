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
