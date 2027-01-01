"""Comparador de ahorro entre la comunidad actual y sus provincias limítrofes.

``comparar`` resuelve una provincia o un código postal, busca la tarifa de su
comunidad en el dataset de ``itv_es.data.tarifas`` y la compara con las tarifas
de las provincias que limitan con la consultada: devuelve el precio local, las
provincias vecinas más baratas, las más caras por separado, el ahorro estimado
en euros, una estación de la provincia vecina más barata (con
``itv_es.core.busqueda``) y la procedencia de cada dato.

Reglas del dueño que aplica este módulo:

- No se calcula ahorro contra una comunidad de precio libre (Madrid, Murcia) ni
  contra una tarifa con ``verificado: false``: la respuesta lo explica con
  palabras en ``explicacion`` en vez de silenciarlo o devolver ``null`` a secas.
- Una comunidad sin estaciones en el dataset se describe como «sin listado
  oficial», nunca como «no hay estaciones».
"""

from __future__ import annotations

import difflib
import unicodedata
from functools import lru_cache
from typing import Any

from itv_es.core.busqueda import buscar, buscar_cercanas
from itv_es.data.tarifas import TIPOS_VEHICULO, cargar_tarifas

TEXTO_SIN_LISTADO = "sin listado oficial"
PALABRA_PRECIO_LIBRE = "precio libre"
PALABRA_SIN_VERIFICAR = "tarifa sin verificar (verificado: false)"

# Prefijo de código postal (dos dígitos) → (provincia canónica, comunidad).
PROVINCIAS_POR_CP = {
    "01": ("Álava", "País Vasco"),
    "02": ("Albacete", "Castilla-La Mancha"),
    "03": ("Alicante", "Comunitat Valenciana"),
    "04": ("Almería", "Andalucía"),
    "05": ("Ávila", "Castilla y León"),
    "06": ("Badajoz", "Extremadura"),
    "07": ("Illes Balears", "Illes Balears"),
    "08": ("Barcelona", "Cataluña"),
    "09": ("Burgos", "Castilla y León"),
    "10": ("Cáceres", "Extremadura"),
    "11": ("Cádiz", "Andalucía"),
    "12": ("Castellón", "Comunitat Valenciana"),
    "13": ("Ciudad Real", "Castilla-La Mancha"),
    "14": ("Córdoba", "Andalucía"),
    "15": ("A Coruña", "Galicia"),
    "16": ("Cuenca", "Castilla-La Mancha"),
    "17": ("Girona", "Cataluña"),
    "18": ("Granada", "Andalucía"),
    "19": ("Guadalajara", "Castilla-La Mancha"),
    "20": ("Guipúzcoa", "País Vasco"),
    "21": ("Huelva", "Andalucía"),
    "22": ("Huesca", "Aragón"),
    "23": ("Jaén", "Andalucía"),
    "24": ("León", "Castilla y León"),
    "25": ("Lleida", "Cataluña"),
    "26": ("La Rioja", "La Rioja"),
    "27": ("Lugo", "Galicia"),
    "28": ("Madrid", "Comunidad de Madrid"),
    "29": ("Málaga", "Andalucía"),
    "30": ("Murcia", "Región de Murcia"),
    "31": ("Navarra", "Navarra"),
    "32": ("Ourense", "Galicia"),
    "33": ("Asturias", "Asturias"),
    "34": ("Palencia", "Castilla y León"),
    "35": ("Las Palmas", "Canarias"),
    "36": ("Pontevedra", "Galicia"),
    "37": ("Salamanca", "Castilla y León"),
    "38": ("Santa Cruz de Tenerife", "Canarias"),
    "39": ("Cantabria", "Cantabria"),
    "40": ("Segovia", "Castilla y León"),
    "41": ("Sevilla", "Andalucía"),
    "42": ("Soria", "Castilla y León"),
    "43": ("Tarragona", "Cataluña"),
    "44": ("Teruel", "Aragón"),
    "45": ("Toledo", "Castilla-La Mancha"),
    "46": ("Valencia", "Comunitat Valenciana"),
    "47": ("Valladolid", "Castilla y León"),
    "48": ("Vizcaya", "País Vasco"),
    "49": ("Zamora", "Castilla y León"),
    "50": ("Zaragoza", "Aragón"),
    "51": ("Ceuta", "Ceuta"),
    "52": ("Melilla", "Melilla"),
}

# Provincias que limitan con cada una (se simetriza al construir el índice).
_VECINAS = {
    "A Coruña": ("Lugo", "Pontevedra"),
    "Álava": ("Guipúzcoa", "Vizcaya", "Navarra", "La Rioja", "Burgos"),
    "Albacete": ("Alicante", "Valencia", "Cuenca", "Ciudad Real", "Jaén", "Granada", "Murcia"),
    "Alicante": ("Valencia", "Albacete", "Murcia"),
    "Almería": ("Murcia", "Granada"),
    "Asturias": ("Lugo", "León", "Cantabria"),
    "Ávila": ("Valladolid", "Segovia", "Madrid", "Toledo", "Cáceres", "Salamanca"),
    "Badajoz": ("Cáceres", "Toledo", "Ciudad Real", "Córdoba", "Sevilla", "Huelva"),
    "Barcelona": ("Girona", "Lleida", "Tarragona"),
    "Burgos": ("Álava", "Vizcaya", "Cantabria", "Palencia", "Valladolid", "Segovia", "Soria",
               "La Rioja"),
    "Cáceres": ("Ávila", "Toledo", "Badajoz", "Salamanca"),
    "Cádiz": ("Huelva", "Sevilla", "Málaga"),
    "Cantabria": ("Asturias", "León", "Burgos", "Vizcaya"),
    "Castellón": ("Tarragona", "Teruel", "Valencia"),
    "Ceuta": (),
    "Ciudad Real": ("Toledo", "Cuenca", "Albacete", "Jaén", "Córdoba", "Badajoz"),
    "Córdoba": ("Badajoz", "Ciudad Real", "Jaén", "Granada", "Málaga", "Sevilla"),
    "Cuenca": ("Guadalajara", "Madrid", "Toledo", "Ciudad Real", "Albacete", "Valencia",
               "Teruel"),
    "Girona": ("Barcelona", "Lleida"),
    "Granada": ("Jaén", "Albacete", "Murcia", "Almería", "Málaga", "Córdoba"),
    "Guadalajara": ("Madrid", "Segovia", "Soria", "Zaragoza", "Teruel", "Cuenca"),
    "Guipúzcoa": ("Vizcaya", "Álava", "Navarra"),
    "Huelva": ("Badajoz", "Sevilla", "Cádiz"),
    "Huesca": ("Navarra", "Zaragoza", "Lleida"),
    "Jaén": ("Ciudad Real", "Albacete", "Granada", "Córdoba"),
    "La Rioja": ("Álava", "Navarra", "Zaragoza", "Soria", "Burgos"),
    "Las Palmas": (),
    "León": ("Asturias", "Cantabria", "Palencia", "Valladolid", "Zamora", "Ourense", "Lugo"),
    "Lleida": ("Huesca", "Zaragoza", "Tarragona", "Barcelona", "Girona"),
    "Lugo": ("Asturias", "León", "Ourense", "Pontevedra", "A Coruña"),
    "Madrid": ("Ávila", "Segovia", "Guadalajara", "Cuenca", "Toledo"),
    "Málaga": ("Cádiz", "Sevilla", "Córdoba", "Granada"),
    "Melilla": (),
    "Murcia": ("Alicante", "Albacete", "Granada", "Almería"),
    "Navarra": ("Guipúzcoa", "Álava", "La Rioja", "Zaragoza", "Huesca"),
    "Ourense": ("León", "Zamora", "Lugo", "Pontevedra"),
    "Palencia": ("León", "Cantabria", "Burgos", "Valladolid", "Zamora"),
    "Pontevedra": ("A Coruña", "Lugo", "Ourense"),
    "Salamanca": ("Zamora", "Valladolid", "Ávila", "Cáceres"),
    "Santa Cruz de Tenerife": (),
    "Segovia": ("Ávila", "Valladolid", "Burgos", "Soria", "Guadalajara", "Madrid"),
    "Sevilla": ("Huelva", "Badajoz", "Córdoba", "Málaga", "Cádiz"),
    "Soria": ("Burgos", "Segovia", "Guadalajara", "Zaragoza", "La Rioja"),
    "Tarragona": ("Barcelona", "Lleida", "Zaragoza", "Teruel", "Castellón"),
    "Teruel": ("Guadalajara", "Cuenca", "Valencia", "Castellón", "Tarragona", "Zaragoza"),
    "Toledo": ("Madrid", "Ávila", "Cáceres", "Badajoz", "Ciudad Real", "Cuenca"),
    "Valencia": ("Castellón", "Teruel", "Cuenca", "Albacete", "Alicante"),
    "Valladolid": ("León", "Burgos", "Segovia", "Ávila", "Salamanca", "Zamora", "Palencia"),
    "Vizcaya": ("Cantabria", "Burgos", "Álava", "Guipúzcoa"),
    "Zamora": ("Ourense", "León", "Valladolid", "Salamanca", "Palencia"),
    "Zaragoza": ("Navarra", "Huesca", "Lleida", "Tarragona", "Teruel", "Guadalajara", "Soria",
                 "La Rioja"),
}

# Nombres alternativos oficiales de provincia (normalizados) → provincia canónica.
_ALIAS_PROVINCIAS = {
    "a coruna": "A Coruña",
    "la coruna": "A Coruña",
    "alava": "Álava",
    "araba": "Álava",
    "gipuzkoa": "Guipúzcoa",
    "bizkaia": "Vizcaya",
    "baleares": "Illes Balears",
    "orense": "Ourense",
    "comunidad foral de navarra": "Navarra",
    "principado de asturias": "Asturias",
}


class ProvinciaDesconocidaError(ValueError):
    """La provincia o el código postal no corresponden a ninguna provincia."""


class TipoVehiculoNoSoportadoError(ValueError):
    """El tipo de vehículo no existe en el dataset de tarifas."""


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(letra)
    )
    return " ".join(sin_tildes.lower().split())


COMUNIDAD_DE_PROVINCIA = {
    provincia: comunidad for provincia, comunidad in PROVINCIAS_POR_CP.values()
}


def _construir_adyacentes() -> dict[str, tuple[str, ...]]:
    adyacentes: dict[str, set[str]] = {p: set() for p in COMUNIDAD_DE_PROVINCIA}
    for provincia, vecinas in _VECINAS.items():
        for vecina in vecinas:
            adyacentes[provincia].add(vecina)
            adyacentes[vecina].add(provincia)
    return {provincia: tuple(sorted(vecinas)) for provincia, vecinas in adyacentes.items()}


_ADYACENTES = _construir_adyacentes()

_PROVINCIA_POR_NOMBRE = {
    **{_normalizar(provincia): provincia for provincia in COMUNIDAD_DE_PROVINCIA},
    **_ALIAS_PROVINCIAS,
}


@lru_cache(maxsize=1)
def _tarifas_por_comunidad() -> dict[str, dict[str, Any]]:
    return {_normalizar(entrada["nombre"]): entrada for entrada in cargar_tarifas()["tarifas"]}


@lru_cache(maxsize=1)
def _provincias_de_comunidad() -> dict[str, tuple[str, ...]]:
    provincias: dict[str, list[str]] = {}
    for provincia, comunidad in COMUNIDAD_DE_PROVINCIA.items():
        provincias.setdefault(comunidad, []).append(provincia)
    return {comunidad: tuple(sorted(lista)) for comunidad, lista in provincias.items()}


def _resolver_consulta(provincia_o_cp: str) -> tuple[str, str | None]:
    if not isinstance(provincia_o_cp, str) or not provincia_o_cp.strip():
        raise ProvinciaDesconocidaError("indicá una provincia o un código postal")
    texto = provincia_o_cp.strip()
    if texto.isdigit():
        if len(texto) < 2:
            raise ProvinciaDesconocidaError(
                f"código postal incompleto: {texto!r}; "
                "hacen falta al menos 2 dígitos de provincia"
            )
        prefijo = texto[:2]
        if prefijo not in PROVINCIAS_POR_CP:
            raise ProvinciaDesconocidaError(
                f"código postal de provincia desconocida: {texto!r} (prefijo {prefijo})"
            )
        return PROVINCIAS_POR_CP[prefijo][0], (texto if len(texto) == 5 else None)
    provincia = _PROVINCIA_POR_NOMBRE.get(_normalizar(texto))
    if provincia is None:
        parecidas = difflib.get_close_matches(
            _normalizar(texto), sorted(_PROVINCIA_POR_NOMBRE), n=3, cutoff=0.6
        )
        pista = (
            f"; quizá quisiste decir: {', '.join(_PROVINCIA_POR_NOMBRE[p] for p in parecidas)}"
            if parecidas
            else ""
        )
        raise ProvinciaDesconocidaError(f"provincia desconocida: {texto!r}{pista}")
    return provincia, None


def _validar_tipo(tipo_vehiculo: str) -> str:
    if not isinstance(tipo_vehiculo, str) or tipo_vehiculo.strip().lower() not in TIPOS_VEHICULO:
        raise TipoVehiculoNoSoportadoError(
            f"tipo de vehículo no soportado: {tipo_vehiculo!r}; "
            f"usa uno de {', '.join(TIPOS_VEHICULO)}"
        )
    return tipo_vehiculo.strip().lower()


def _estaciones_de_provincia(provincia: str) -> list[dict[str, Any]]:
    return [estacion for estacion in buscar(provincia) if estacion["provincia"] == provincia]


def _punto_referencia(
    provincia: str, codigo_postal: str | None
) -> tuple[float, float] | None:
    estaciones = _estaciones_de_provincia(provincia)
    if codigo_postal:
        estaciones = [e for e in estaciones if e["codigo_postal"] == codigo_postal]
    puntos = [e for e in estaciones if e["lat"] is not None and e["lon"] is not None]
    if not puntos:
        return None
    return (
        sum(e["lat"] for e in puntos) / len(puntos),
        sum(e["lon"] for e in puntos) / len(puntos),
    )


def _estacion_mas_cercana(
    provincia: str, punto: tuple[float, float] | None
) -> dict[str, Any] | None:
    estaciones = _estaciones_de_provincia(provincia)
    if not estaciones:
        return None
    if punto is not None:
        ids = {estacion["id"] for estacion in estaciones}
        for estacion in buscar_cercanas(punto[0], punto[1], limite=10_000):
            if estacion["id"] in ids:
                return dict(estacion)
    # ponytail: sin coordenadas no hay Haversine; se devuelve la primera estación
    # del listado por id. El dataset solo publica coordenadas en algunas CCAA.
    primera = min(estaciones, key=lambda estacion: estacion["id"])
    return {**primera, "distancia_km": None}


def _campos_estacion(estacion: dict[str, Any] | None) -> dict[str, Any]:
    """Separa la estación con distancia real de la que solo es de la provincia."""
    if estacion is not None and estacion.get("distancia_km") is not None:
        return {"estacion_cercana": estacion, "estacion_provincia": None}
    return {"estacion_cercana": None, "estacion_provincia": estacion}


def _procedencia(tarifa: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": tarifa["id"],
        "nombre": tarifa["nombre"],
        "regimen": tarifa["regimen"],
        "iva_incluido": tarifa.get("iva_incluido"),
        "verificado": tarifa.get("verificado"),
        "fuente_url": tarifa["fuente_url"],
        "vigente_desde": tarifa["vigente_desde"],
        "capturado_en": tarifa["capturado_en"],
    }


def comparar(
    provincia_o_cp: str,
    tipo_vehiculo: str,
    *,
    precio_local: float | None = None,
) -> dict[str, Any]:
    """Compara el precio de la ITV local con las provincias limítrofes más baratas.

    ``precio_local`` permite fijar el precio de partida cuando la comunidad tiene
    precio libre (Madrid, Murcia) o se quiere comparar una tarifa concreta; sin
    él se usa la tarifa regulada de la comunidad publicada en el dataset.

    Devuelve ``precio_local``, ``vecinas`` (solo las más baratas, ordenadas de
    más barata a más cara), ``vecinas_mas_caras`` (aparte las de precio
    superior), cada una con ``precio``, ``ahorro``, ``estacion_cercana`` o
    ``estacion_provincia`` y ``procedencia``; ``vecina_mas_barata``,
    ``ahorro_estimado``, ``iva_incluido``, ``estacion_cercana`` o
    ``estacion_provincia``, ``procedencia`` y ``explicacion``.
    """
    provincia, codigo_postal = _resolver_consulta(provincia_o_cp)
    tipo = _validar_tipo(tipo_vehiculo)
    if precio_local is not None:
        if (
            not isinstance(precio_local, (int, float))
            or isinstance(precio_local, bool)
            or precio_local < 0
        ):
            raise ValueError(f"precio_local debe ser un número >= 0: {precio_local!r}")
        precio_local = round(float(precio_local), 2)

    comunidad = COMUNIDAD_DE_PROVINCIA[provincia]
    tarifas = _tarifas_por_comunidad()
    tarifa_local = tarifas[_normalizar(comunidad)]
    explicacion: list[str] = []

    libre = tarifa_local["regimen"] == "liberalizada"
    sin_verificar = tarifa_local.get("verificado") is False
    iva_local = bool(tarifa_local.get("iva_incluido"))

    if precio_local is not None:
        precio_final: float | None = precio_local
    elif libre:
        precio_final = None
    else:
        precio_final = tarifa_local["precios"][tipo]

    if libre:
        if precio_final is None:
            permite_ahorro = False
            explicacion.append(
                f"{comunidad} tiene {PALABRA_PRECIO_LIBRE}: cada estación fija su tarifa, "
                "así que no se calcula ahorro sin un precio local fijo."
            )
        else:
            permite_ahorro = True
            explicacion.append(
                f"Se parte del precio local fijo aportado ({precio_final} €) porque "
                f"{comunidad} tiene {PALABRA_PRECIO_LIBRE}."
            )
    elif sin_verificar:
        permite_ahorro = False
        explicacion.append(
            f"{comunidad} tiene {PALABRA_SIN_VERIFICAR}: no se calcula ahorro."
        )
    else:
        permite_ahorro = True
        explicacion.append(
            f"Precio local de {comunidad} ({tipo}) según tarifa regulada vigente."
        )

    hay_listado = any(
        _estaciones_de_provincia(p) for p in _provincias_de_comunidad()[comunidad]
    )
    if libre and sin_verificar:
        explicacion.append("Su horquilla orientativa está sin verificar (verificado: false).")
    if not hay_listado:
        explicacion.append(
            f"{comunidad} está {TEXTO_SIN_LISTADO} de estaciones ITV en el dataset: "
            "no se puede señalar una estación de la provincia vecina."
        )
    explicacion.append(
        "Los precios "
        + ("incluyen IVA/IGIC (iva_incluido=true)" if iva_local
           else "no incluyen IVA/IGIC (iva_incluido=false)")
        + " y no incluyen el coste del desplazamiento."
    )

    punto = _punto_referencia(provincia, codigo_postal)
    comparables: list[dict[str, Any]] = []
    excluidas: list[tuple[str, str, str]] = []
    for vecina in _ADYACENTES[provincia]:
        comunidad_vecina = COMUNIDAD_DE_PROVINCIA[vecina]
        if comunidad_vecina == comunidad:
            continue  # misma tarifa autonómica: no puede ser más barata
        tarifa_vecina = tarifas.get(_normalizar(comunidad_vecina))
        if tarifa_vecina is None:
            excluidas.append((vecina, comunidad_vecina, "sin tarifa publicada"))
            continue
        if tarifa_vecina["regimen"] == "liberalizada":
            excluidas.append((vecina, comunidad_vecina, PALABRA_PRECIO_LIBRE))
            continue
        if tarifa_vecina.get("verificado") is False:
            excluidas.append((vecina, comunidad_vecina, PALABRA_SIN_VERIFICAR))
            continue
        if bool(tarifa_vecina.get("iva_incluido")) != iva_local:
            excluidas.append((
                vecina,
                comunidad_vecina,
                "precio con IVA distinto: no se compara un precio con IVA con otro sin IVA",
            ))
            continue
        precio_vecina = tarifa_vecina["precios"][tipo]
        if precio_vecina is None:
            excluidas.append((vecina, comunidad_vecina, f"sin precio para {tipo}"))
            continue
        estacion = None if not hay_listado else _estacion_mas_cercana(vecina, punto)
        comparables.append(
            {
                "provincia": vecina,
                "comunidad": comunidad_vecina,
                "precio": precio_vecina,
                "ahorro": (
                    round(precio_final - precio_vecina, 2)
                    if permite_ahorro and precio_final is not None
                    else None
                ),
                **_campos_estacion(estacion),
                "procedencia": _procedencia(tarifa_vecina),
            }
        )

    comparables.sort(
        key=lambda v: (
            v["precio"],
            v["estacion_cercana"]["distancia_km"]
            if v["estacion_cercana"] and v["estacion_cercana"]["distancia_km"] is not None
            else float("inf"),
            v["provincia"],
        )
    )

    for vecina, comunidad_vecina, motivo in excluidas:
        explicacion.append(
            f"No se compara con {vecina} ({comunidad_vecina}): {motivo}."
        )

    if precio_final is None:
        vecinas = comparables
        vecinas_mas_caras = []
    else:
        vecinas = [v for v in comparables if v["precio"] < precio_final]
        vecinas_mas_caras = [v for v in comparables if v["precio"] > precio_final]

    if vecinas_mas_caras:
        explicacion.append(
            "Las provincias limítrofes más caras se listan aparte en "
            "vecinas_mas_caras."
        )

    vecina_mas_barata = vecinas[0] if vecinas else None
    if vecina_mas_barata is None:
        if comparables:
            explicacion.append(
                f"Ninguna provincia limítrofe es más barata: {provincia} ya es la "
                "más barata de la zona."
            )
        else:
            explicacion.append(
                "Sin provincias limítrofes de otra comunidad con tarifa comparable."
            )
    elif hay_listado and vecina_mas_barata["estacion_provincia"] is not None:
        sin_coords = provincia if punto is None else vecina_mas_barata["provincia"]
        explicacion.append(
            f"El dataset no publica coordenadas de {sin_coords}: la estación indicada "
            f"es una estación de {vecina_mas_barata['provincia']} (la primera de su "
            "listado), no se afirma que sea la más cercana."
        )

    ahorro: float | None = None
    if permite_ahorro and precio_final is not None:
        if vecina_mas_barata is not None:
            ahorro = round(max(0.0, precio_final - vecina_mas_barata["precio"]), 2)
            if ahorro > 0:
                explicacion.append(
                    f"La provincia limítrofe más barata es {vecina_mas_barata['provincia']} "
                    f"({vecina_mas_barata['comunidad']}) a {vecina_mas_barata['precio']} €: "
                    f"ahorro estimado de {ahorro} €."
                )
            else:
                explicacion.append(
                    f"Ninguna provincia limítrofe es más barata: {comunidad} está a "
                    f"{precio_final} € frente a los {vecina_mas_barata['precio']} € de "
                    f"{vecina_mas_barata['provincia']}; ahorro estimado 0 €."
                )
        elif comparables:
            ahorro = 0.0
        else:
            explicacion.append("No hay provincias limítrofes con tarifa comparable.")

    return {
        "consulta": provincia_o_cp,
        "provincia": provincia,
        "codigo_postal": codigo_postal,
        "comunidad": comunidad,
        "tipo_vehiculo": tipo,
        "precio_local": precio_final,
        "iva_incluido": iva_local,
        "ahorro_estimado": ahorro,
        "vecinas": vecinas,
        "vecinas_mas_caras": vecinas_mas_caras,
        "vecina_mas_barata": vecina_mas_barata,
        "estacion_cercana": (
            vecina_mas_barata["estacion_cercana"] if vecina_mas_barata else None
        ),
        "estacion_provincia": (
            vecina_mas_barata["estacion_provincia"] if vecina_mas_barata else None
        ),
        "procedencia": {
            "local": _procedencia(tarifa_local),
            "vecina_mas_barata": (
                vecina_mas_barata["procedencia"] if vecina_mas_barata else None
            ),
        },
        "explicacion": " ".join(explicacion),
    }
