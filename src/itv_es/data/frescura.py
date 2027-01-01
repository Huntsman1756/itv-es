"""Informe de frescura de datos por fuente (``capturado_en`` y ``fuente_url``).

Agrupa los registros del dataset de tarifas por ``fuente_url`` y muestra, para
cada fuente, cuántos registros tiene, la fecha de captura más antigua y la más
reciente, y si la captura más reciente supera el umbral configurable de
antigüedad. Todo registro sin ``fuente_url`` o sin ``capturado_en`` invalida el
informe por la regla de trazabilidad obligatoria.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from itv_es.data.tarifas import RUTA_TARIFAS

UMBRAL_DIAS_POR_DEFECTO = 180


class FrescuraInvalidaError(ValueError):
    """El dataset no cumple la trazabilidad necesaria para el informe."""


def _registros(datos: Any) -> list[Any]:
    if isinstance(datos, dict) and "tarifas" in datos:
        return datos["tarifas"]
    if isinstance(datos, list):
        return datos
    raise FrescuraInvalidaError("El dataset debe ser una lista o un objeto con 'tarifas'")


def _validar_trazabilidad(registros: list[Any]) -> None:
    errores: list[str] = []
    for idx, registro in enumerate(registros):
        etiqueta = f"registros[{idx}]"
        if not isinstance(registro, dict):
            errores.append(f"{etiqueta}: se esperaba un objeto JSON")
            continue
        fuente = registro.get("fuente_url")
        if not isinstance(fuente, str) or not fuente.strip():
            errores.append(f"{etiqueta}: falta 'fuente_url'")
        capturado = registro.get("capturado_en")
        if not isinstance(capturado, str) or not capturado.strip():
            errores.append(f"{etiqueta}: falta 'capturado_en'")
            continue
        try:
            date.fromisoformat(capturado)
        except ValueError:
            errores.append(f"{etiqueta}: 'capturado_en' no es fecha ISO: {capturado!r}")
    if errores:
        raise FrescuraInvalidaError("; ".join(errores))


def informe_frescura(
    datos: Any,
    *,
    hoy: date | None = None,
    umbral_dias: int = UMBRAL_DIAS_POR_DEFECTO,
) -> dict[str, Any]:
    """Construye el informe de frescura por ``fuente_url``.

    Una fuente está desactualizada cuando los días transcurridos entre su
    captura más reciente y ``hoy`` superan ``umbral_dias``.
    """
    if not isinstance(umbral_dias, int) or isinstance(umbral_dias, bool) or umbral_dias < 0:
        raise ValueError("umbral_dias debe ser un entero >= 0")
    registros = _registros(datos)
    _validar_trazabilidad(registros)
    referencia = hoy or date.today()

    por_fuente: dict[str, list[date]] = {}
    for registro in registros:
        capturado = date.fromisoformat(registro["capturado_en"])
        por_fuente.setdefault(registro["fuente_url"], []).append(capturado)

    fuentes = []
    for fuente_url in sorted(por_fuente):
        fechas = por_fuente[fuente_url]
        antiguo = min(fechas)
        reciente = max(fechas)
        antiguedad = (referencia - reciente).days
        fuentes.append(
            {
                "fuente_url": fuente_url,
                "registros": len(fechas),
                "capturado_en_antiguo": antiguo.isoformat(),
                "capturado_en_reciente": reciente.isoformat(),
                "antiguedad_dias": antiguedad,
                "desactualizada": antiguedad > umbral_dias,
            }
        )
    return {
        "hoy": referencia.isoformat(),
        "umbral_dias": umbral_dias,
        "fuentes": fuentes,
        "desactualizadas": [f["fuente_url"] for f in fuentes if f["desactualizada"]],
    }


def cargar_frescura(
    origen: str | Path | None = None,
    *,
    hoy: date | None = None,
    umbral_dias: int = UMBRAL_DIAS_POR_DEFECTO,
) -> dict[str, Any]:
    """Lee un ``tarifas.json`` y devuelve su informe de frescura validado."""
    ruta = Path(origen) if origen is not None else RUTA_TARIFAS
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FrescuraInvalidaError(f"No se pudo leer el JSON de tarifas {ruta}: {exc}") from exc
    return informe_frescura(datos, hoy=hoy, umbral_dias=umbral_dias)
