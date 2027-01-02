"""Carga y validación del dataset de tarifas ITV por jurisdicción.

Cubre las 17 jurisdicciones de régimen ``"regulada"`` inventariadas en
``docs/autopilot/fuentes.md`` (las 15 CCAA sin Madrid ni Murcia, más Ceuta y
Melilla). Los importes están contrastados con el cuadro de tarifas de ITV por
comunidades de AECA-ITV (09.04.2025) y con el boletín o portal oficial citado
en ``fuente_url``/``referencia`` de cada entrada.

Los precios son importes sin IVA/IGIC (``iva_incluido: false``) y sin la tasa
fija de la DGT (``tasa_dgt: 4.18``, 2025), que se cobra aparte. No se dejan
precios ``null``: cuando la norma no distingue un tipo se usa la tarifa del
grupo equivalente y se indica en ``nota``. Illes Balears usa Mallorca. En
Madrid y Murcia el precio es libre y se representa con ``PRECIO_LIBRE``.

``segunda_inspeccion.plazo_dias`` es el plazo de gratuidad de la 2ª inspección
(y la ventana de 60 días cuando solo hay tarifa reducida) y ``coste`` solo
admite valores reales del conjunto permitido.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

RUTA_TARIFAS = Path(__file__).with_name("tarifas.json")

REGIMENES = frozenset({"regulada", "liberalizada"})

TIPOS_VEHICULO = (
    "turismo_gasolina",
    "turismo_diesel",
    "turismo_electrico",
    "moto",
    "ciclomotor",
    "furgoneta",
)

COSTES_SEGUNDA_INSPECCION = frozenset(
    {"gratuita", "tarifa_reducida", "tarifa_completa"}
)

# Texto que sustituye a las horquillas en jurisdicciones con precio libre.
PRECIO_LIBRE = "precio libre: consulta la estación"

# Esquema declarado del dataset: claves reales del contenedor, de cada entrada,
# de ``precios`` y de ``segunda_inspeccion``. Cualquier fixture de test debe usar
# exactamente estas claves: ni ausentes las obligatorias ni inventadas.
CAMPOS_CONTENEDOR_OBLIGATORIOS = ("tarifas",)
CAMPOS_CONTENEDOR = (
    "version",
    "generado_en",
    "fuente_contraste_url",
    "notas",
    *CAMPOS_CONTENEDOR_OBLIGATORIOS,
)
CAMPOS_ENTRADA_OBLIGATORIOS = (
    "id",
    "regimen",
    "precios",
    "iva_incluido",
    "tasa_dgt",
    "segunda_inspeccion",
    "fuente_url",
    "vigente_desde",
    "capturado_en",
)
CAMPOS_ENTRADA = (
    *CAMPOS_ENTRADA_OBLIGATORIOS,
    "nombre",
    "vigente_desde_precision",
    "referencia",
    "verificado",
    "nota",
    "horquilla_orientativa",
    "aviso_estacion",
)
CAMPOS_PRECIOS = TIPOS_VEHICULO
# En régimen liberalizado cada tipo de vehículo es una horquilla orientativa.
CAMPOS_PRECIO_HORQUILLA = ("precio_min", "precio_max")
CAMPOS_SEGUNDA_INSPECCION = ("plazo_dias", "coste")

# Jurisdicciones de régimen regulado (parte 1 del dataset: sin Madrid ni Murcia).
JURISDICCIONES_REGULADAS = (
    "andalucia",
    "aragon",
    "asturias",
    "canarias",
    "cantabria",
    "castilla-la-mancha",
    "castilla-y-leon",
    "cataluna",
    "ceuta",
    "comunitat-valenciana",
    "extremadura",
    "galicia",
    "illes-balears",
    "la-rioja",
    "melilla",
    "navarra",
    "pais-vasco",
)

# Jurisdicciones de régimen liberalizado (parte 2 del dataset).
JURISDICCIONES_LIBERALIZADAS = (
    "madrid",
    "murcia",
)


class TarifaInvalidaError(ValueError):
    """El dataset de tarifas no cumple el esquema esperado."""


def _es_numero(valor: Any) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _es_portada(url: str) -> bool:
    partes = urlparse(url)
    ruta = partes.path.strip("/")
    return ruta == "" or ruta.lower() in {"index.html", "index.htm"}


def _validar_fecha(valor: Any, campo: str, etiqueta: str) -> list[str]:
    if not isinstance(valor, str):
        return [f"{etiqueta}: '{campo}' debe ser una fecha ISO (YYYY-MM-DD), no {valor!r}"]
    try:
        date.fromisoformat(valor)
    except ValueError:
        return [f"{etiqueta}: '{campo}' no es una fecha ISO (YYYY-MM-DD): {valor!r}"]
    return []


def _validar_precios(precios: Any, regimen: Any, etiqueta: str) -> list[str]:
    if not isinstance(precios, dict):
        return [f"{etiqueta}: 'precios' debe ser un objeto JSON con los tipos de vehículo"]
    errores: list[str] = []
    for tipo in TIPOS_VEHICULO:
        if tipo not in precios:
            errores.append(f"{etiqueta}: falta el precio '{tipo}'")
            continue
        valor = precios[tipo]
        if regimen == "liberalizada":
            if valor == PRECIO_LIBRE:
                continue
            if not isinstance(valor, dict):
                errores.append(
                    f"{etiqueta}: precio '{tipo}' en régimen liberalizada debe ser "
                    f"{PRECIO_LIBRE!r} o una horquilla con precio_min y precio_max, "
                    f"no un precio único: {valor!r}"
                )
                continue
            if set(valor) != set(CAMPOS_PRECIO_HORQUILLA):
                errores.append(
                    f"{etiqueta}: precio '{tipo}' debe tener exactamente "
                    f"{sorted(CAMPOS_PRECIO_HORQUILLA)}: {sorted(valor)}"
                )
                continue
            minimo, maximo = valor["precio_min"], valor["precio_max"]
            if (
                not _es_numero(minimo)
                or minimo < 0
                or not _es_numero(maximo)
                or maximo < 0
            ):
                errores.append(
                    f"{etiqueta}: precio '{tipo}' debe tener precio_min y precio_max "
                    f"numéricos >= 0: {valor!r}"
                )
            elif minimo > maximo:
                errores.append(
                    f"{etiqueta}: precio '{tipo}' tiene precio_min ({minimo}) mayor "
                    f"que precio_max ({maximo})"
                )
            continue
        if isinstance(valor, dict):
            errores.append(
                f"{etiqueta}: precio '{tipo}' en régimen regulada debe ser un precio "
                f"único, no una horquilla: {valor!r}"
            )
            continue
        if valor is None:
            continue
        if not _es_numero(valor) or valor < 0:
            errores.append(
                f"{etiqueta}: precio '{tipo}' debe ser número >= 0 o null: {valor!r}"
            )
    return errores


def _validar_segunda_inspeccion(valor: Any, etiqueta: str) -> list[str]:
    if not isinstance(valor, dict):
        return [f"{etiqueta}: 'segunda_inspeccion' debe ser un objeto JSON"]
    errores: list[str] = []
    plazo = valor.get("plazo_dias")
    if not isinstance(plazo, int) or isinstance(plazo, bool) or plazo <= 0:
        errores.append(
            f"{etiqueta}: 'segunda_inspeccion.plazo_dias' debe ser entero positivo: {plazo!r}"
        )
    coste = valor.get("coste")
    if coste not in COSTES_SEGUNDA_INSPECCION:
        errores.append(
            f"{etiqueta}: 'segunda_inspeccion.coste' debe estar en "
            f"{sorted(COSTES_SEGUNDA_INSPECCION)}: {coste!r}"
        )
    return errores


def _validar_entrada(entrada: Any, idx: int) -> list[str]:
    if not isinstance(entrada, dict):
        return [f"tarifas[{idx}]: se esperaba un objeto JSON, no {type(entrada).__name__}"]
    etiqueta = f"tarifas[{idx}] ({entrada.get('id')})"
    errores: list[str] = []
    if not isinstance(entrada.get("id"), str) or not entrada["id"].strip():
        errores.append(f"{etiqueta}: falta el identificador 'id'")
    regimen = entrada.get("regimen")
    if regimen not in REGIMENES:
        errores.append(
            f"{etiqueta}: 'regimen' debe estar en {sorted(REGIMENES)}: "
            f"{entrada.get('regimen')!r}"
        )
    errores.extend(_validar_precios(entrada.get("precios"), regimen, etiqueta))
    if regimen == "liberalizada":
        if entrada.get("horquilla_orientativa") not in (None, False, True):
            errores.append(
                f"{etiqueta}: 'horquilla_orientativa' debe ser booleano: "
                f"{entrada.get('horquilla_orientativa')!r}"
            )
        aviso = entrada.get("aviso_estacion")
        if not isinstance(aviso, str) or not aviso.strip():
            errores.append(
                f"{etiqueta}: en régimen liberalizada 'aviso_estacion' debe ser "
                "un texto no vacío"
            )
    else:
        if entrada.get("horquilla_orientativa") not in (None, False):
            errores.append(
                f"{etiqueta}: en régimen regulada no se admite 'horquilla_orientativa'"
            )
        if entrada.get("aviso_estacion") is not None:
            errores.append(
                f"{etiqueta}: en régimen regulada no se admite 'aviso_estacion'"
            )

    iva = entrada.get("iva_incluido", "falta")
    if not isinstance(iva, bool):
        errores.append(f"{etiqueta}: 'iva_incluido' debe ser booleano: {iva!r}")
    tasa = entrada.get("tasa_dgt", "falta")
    if tasa != "incluida" and (not _es_numero(tasa) or tasa < 0):
        errores.append(
            f"{etiqueta}: 'tasa_dgt' debe ser número >= 0 o \"incluida\": {tasa!r}"
        )

    errores.extend(_validar_segunda_inspeccion(entrada.get("segunda_inspeccion"), etiqueta))

    fuente = entrada.get("fuente_url")
    partes = urlparse(fuente) if isinstance(fuente, str) else None
    if partes is None or partes.scheme != "https" or not partes.netloc:
        errores.append(f"{etiqueta}: 'fuente_url' debe ser una URL https: {fuente!r}")

    errores.extend(_validar_fecha(entrada.get("vigente_desde"), "vigente_desde", etiqueta))
    errores.extend(_validar_fecha(entrada.get("capturado_en"), "capturado_en", etiqueta))

    verificado = entrada.get("verificado")
    if verificado is not None and not isinstance(verificado, bool):
        errores.append(f"{etiqueta}: 'verificado' debe ser booleano: {verificado!r}")
    nota = entrada.get("nota")
    if nota is not None and (not isinstance(nota, str) or not nota.strip()):
        errores.append(f"{etiqueta}: 'nota' debe ser un texto no vacío: {nota!r}")
    if verificado is True and isinstance(fuente, str) and _es_portada(fuente):
        errores.append(
            f"{etiqueta}: 'verificado' es true pero 'fuente_url' es solo dominio o "
            f"portada, no la norma concreta: {fuente!r}"
        )
    if verificado is False and (not isinstance(nota, str) or not nota.strip()):
        errores.append(
            f"{etiqueta}: 'verificado' es false y falta una 'nota' que explique el motivo"
        )
    return errores


def validar_tarifas(datos: Any) -> list[str]:
    """Devuelve la lista de errores descriptivos del dataset; vacía si es válido.

    Nunca lanza excepción por datos malformados: cada problema se describe con
    la entrada y el campo afectados.
    """
    if not isinstance(datos, dict):
        return [f"El contenedor debe ser un objeto JSON, no {type(datos).__name__}"]
    entradas = datos.get("tarifas")
    if not isinstance(entradas, list) or not entradas:
        return ["El contenedor debe incluir 'tarifas' como lista JSON no vacía"]
    errores: list[str] = []
    vistos: set[str] = set()
    for idx, entrada in enumerate(entradas):
        errores.extend(_validar_entrada(entrada, idx))
        if isinstance(entrada, dict) and isinstance(entrada.get("id"), str):
            if entrada["id"] in vistos:
                errores.append(f"tarifas[{idx}]: identificador duplicado {entrada['id']!r}")
            vistos.add(entrada["id"])
    # Esquema congelado: la instantánea v0.1.0 manda sobre la declaración viva.
    from itv_es.data.esquema import validar_registros  # import local: evita el ciclo

    errores.extend(validar_registros(entradas, "tarifas"))
    return errores


def cargar_tarifas(origen: str | Path | None = None) -> dict[str, Any]:
    """Carga el JSON de tarifas y lo valida; lanza ``TarifaInvalidaError`` si falla."""
    ruta = Path(origen) if origen is not None else RUTA_TARIFAS
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TarifaInvalidaError(f"No se pudo leer el JSON de tarifas {ruta}: {exc}") from exc
    errores = validar_tarifas(datos)
    if errores:
        raise TarifaInvalidaError("Tarifas inválidas: " + "; ".join(errores))
    return datos
