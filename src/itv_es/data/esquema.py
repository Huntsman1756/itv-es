"""Esquema congelado (v0.1.0) de ``estaciones.json`` y ``tarifas.json``.

Los campos congelados no se pueden eliminar ni renombrar dentro de la misma
versión mayor. Los campos nuevos solo se admiten como opcionales con valor por
defecto ``null``.
"""

from __future__ import annotations

from typing import Any

from itv_es.data.estaciones import CAMPOS_ESTACION, CAMPOS_ESTACION_OPCIONALES
from itv_es.data.tarifas import CAMPOS_ENTRADA, CAMPOS_ENTRADA_OBLIGATORIOS

SCHEMA_VERSION = "0.1.0"

# Instantánea congelada: cualquier cambio incompatible con estas listas falla.
CAMPOS_ESTACION_CONGELADOS = (
    "id", "nombre", "operador", "direccion", "codigo_postal", "municipio", "provincia",
    "comunidad_autonoma", "lat", "lon", "telefono", "url_cita", "fuente_url", "capturado_en",
)
CAMPOS_ESTACION_OPCIONALES_CONGELADOS = ("geocodificado_fuente", "geocodificado_url")
CAMPOS_TARIFA_CONGELADOS = (
    "id", "regimen", "precios", "iva_incluido", "tasa_dgt", "segunda_inspeccion",
    "fuente_url", "vigente_desde", "capturado_en",
)
CAMPOS_TARIFA_OPCIONALES_CONGELADOS = (
    "nombre", "vigente_desde_precision", "referencia", "verificado", "nota",
    "horquilla_orientativa", "aviso_estacion",
)

ESQUEMA_CONGELADO: dict[str, dict[str, tuple[str, ...]]] = {
    "estaciones": {
        "obligatorios": CAMPOS_ESTACION_CONGELADOS,
        "opcionales": CAMPOS_ESTACION_OPCIONALES_CONGELADOS,
    },
    "tarifas": {
        "obligatorios": CAMPOS_TARIFA_CONGELADOS,
        "opcionales": CAMPOS_TARIFA_OPCIONALES_CONGELADOS,
    },
}

# Campos que además de estar presentes no pueden venir vacíos.
CAMPOS_NO_VACIOS = ("fuente_url", "capturado_en")


def esquema_actual() -> dict[str, dict[str, tuple[str, ...]]]:
    """Esquema declarado hoy por los módulos de datos."""
    return {
        "estaciones": {
            "obligatorios": tuple(CAMPOS_ESTACION),
            "opcionales": tuple(CAMPOS_ESTACION_OPCIONALES),
        },
        "tarifas": {
            "obligatorios": tuple(CAMPOS_ENTRADA_OBLIGATORIOS),
            "opcionales": tuple(
                campo for campo in CAMPOS_ENTRADA if campo not in CAMPOS_ENTRADA_OBLIGATORIOS
            ),
        },
    }


def validar_registros(registros: Any, tipo: str = "estaciones") -> list[str]:
    """Valida una lista de registros contra el esquema congelado; devuelve los errores."""
    if tipo not in ESQUEMA_CONGELADO:
        return [f"tipo de registro desconocido: {tipo!r}"]
    if not isinstance(registros, list):
        return [f"{tipo}: debe ser una lista de registros"]
    congelado = ESQUEMA_CONGELADO[tipo]
    obligatorios = congelado["obligatorios"]
    conocidos = set(obligatorios) | set(congelado["opcionales"])
    errores: list[str] = []
    for indice, registro in enumerate(registros):
        etiqueta = f"{tipo}[{indice}]"
        if not isinstance(registro, dict):
            errores.append(f"{etiqueta}: debe ser un objeto JSON")
            continue
        faltan = [campo for campo in obligatorios if campo not in registro]
        if faltan:
            errores.append(f"{etiqueta}: faltan campos obligatorios {faltan}")
        vacios = [
            campo
            for campo in CAMPOS_NO_VACIOS
            if campo in obligatorios and registro.get(campo) in (None, "")
        ]
        if vacios:
            errores.append(f"{etiqueta}: campos obligatorios vacíos {vacios}")
        desconocidos = sorted(set(registro) - conocidos)
        if desconocidos:
            errores.append(
                f"{etiqueta}: campos no previstos en el esquema {SCHEMA_VERSION}: {desconocidos}"
            )
    return errores


def verificar_compatibilidad(
    actual: dict[str, dict[str, tuple[str, ...]]] | None = None,
    congelado: dict[str, dict[str, tuple[str, ...]]] = ESQUEMA_CONGELADO,
) -> list[str]:
    """Compara el esquema vigente contra el congelado y devuelve los cambios incompatibles."""
    vigente = esquema_actual() if actual is None else actual
    errores: list[str] = []
    for tipo, esperado in congelado.items():
        declarado = vigente.get(tipo, {})
        obligatorios_ahora = tuple(declarado.get("obligatorios", ()))
        opcionales_ahora = tuple(declarado.get("opcionales", ()))
        presentes = set(obligatorios_ahora) | set(opcionales_ahora)
        eliminados = [
            campo
            for campo in (*esperado["obligatorios"], *esperado["opcionales"])
            if campo not in presentes
        ]
        if eliminados:
            errores.append(
                f"{tipo}: campos congelados eliminados o renombrados {eliminados}"
            )
        nuevos_obligatorios = [
            campo for campo in obligatorios_ahora if campo not in esperado["obligatorios"]
        ]
        if nuevos_obligatorios:
            errores.append(
                f"{tipo}: campos nuevos deben ser opcionales con valor por defecto null "
                f"{nuevos_obligatorios}"
            )
    return errores
