"""Servidor MCP de solo lectura con los datos oficiales de la ITV en España.

Reutiliza la lógica del dominio: ``core.caducidad`` (próxima ITV),
``core.segunda_inspeccion`` (plazo de segunda inspección por comunidad),
``core.busqueda`` (estaciones por texto y proximidad), ``core.comparador``
(ahorro frente a provincias limítrofes), ``core.estado`` (fechas, cobertura y
fuentes) y ``data.tarifas`` (tarifas por comunidad). Arranca en ``stdio`` por
defecto: ``python -m itv_es.mcp_server``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from typing import Any

from mcp.server.mcpserver import MCPServer

from itv_es import __version__
from itv_es.cli import _buscar_tarifa, _normalizar
from itv_es.core.busqueda import (
    buscar,
    buscar_cercanas,
    buscar_comunidad,
    fuente_comun,
    sugerencias,
)
from itv_es.core.caducidad import proxima_itv
from itv_es.core.comparador import comparar
from itv_es.core.estado import RUTA_COBERTURA, comunidad_no_incluida, resumen
from itv_es.core.segunda_inspeccion import segunda_inspeccion
from itv_es.data.tarifas import cargar_tarifas

FUENTE_URL_CADUCIDAD = "https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841"
FUENTE_URL_DATOS = "https://datos.gob.es/es/catalogo/conjuntos-datos"


def _entrada_tarifa(comunidad: str) -> dict[str, Any]:
    tarifas = cargar_tarifas()["tarifas"]
    entrada = _buscar_tarifa(tarifas, comunidad)
    if entrada is None:
        disponibles = ", ".join(t["id"] for t in tarifas)
        raise ValueError(f"Comunidad desconocida: {comunidad!r}. Disponibles: {disponibles}")
    return entrada


def _aviso(entrada: dict[str, Any]) -> str | None:
    """Aviso explícito de las comunidades con tarifas liberalizadas."""
    if entrada.get("regimen") == "liberalizada":
        return entrada.get("aviso_estacion") or (
            f"{entrada['nombre']} tiene precio libre: consulta la estación."
        )
    return None


def itv_cuando_toca(
    tipo_vehiculo: str,
    fecha_matriculacion: str,
    fecha_ultima_itv: str | None = None,
) -> dict[str, Any]:
    """Calcula cuándo toca la próxima ITV de un vehículo según el RD 920/2017.

    Args:
        tipo_vehiculo: turismo, motocicleta (o moto), ciclomotor, furgoneta,
            caravana, remolque, agricola o alquiler.
        fecha_matriculacion: primera matriculación en formato AAAA-MM-DD.
        fecha_ultima_itv: fecha de la última ITV en formato AAAA-MM-DD, si la hay.
    """
    resultado = proxima_itv(
        date.fromisoformat(fecha_matriculacion),
        tipo_vehiculo,
        fecha_ultima_itv=(
            date.fromisoformat(fecha_ultima_itv) if fecha_ultima_itv else None
        ),
    )
    return {
        "tipo_vehiculo": resultado.tipo_vehiculo,
        "fecha_matriculacion": fecha_matriculacion,
        "fecha_ultima_itv": fecha_ultima_itv,
        "fecha_proxima": resultado.fecha_proxima.isoformat(),
        "estado": resultado.estado,
        "tramo": resultado.tramo,
        "meses_cumplidos": resultado.meses_cumplidos,
        "referencia_normativa": resultado.referencia_normativa,
        "fuente_url": FUENTE_URL_CADUCIDAD,
    }


def itv_segunda_inspeccion(
    comunidad: str,
    resultado: str,
    fecha_primera_inspeccion: str,
) -> dict[str, Any]:
    """Calcula el plazo y la fecha límite de la segunda inspección por comunidad.

    Args:
        comunidad: comunidad autónoma del vehículo (id o nombre, p. ej. «Cataluña»).
        resultado: resultado de la inspección: grave, muy_grave o no_subsanable.
        fecha_primera_inspeccion: fecha de la inspección en formato AAAA-MM-DD.
    """
    calculo = segunda_inspeccion(
        comunidad, resultado, date.fromisoformat(fecha_primera_inspeccion)
    )
    return {
        "comunidad": calculo.comunidad,
        "resultado": calculo.resultado,
        "plazo_dias": calculo.plazo_dias,
        "fecha_primera_inspeccion": fecha_primera_inspeccion,
        "fecha_limite": (
            calculo.fecha_limite.isoformat() if calculo.fecha_limite is not None else None
        ),
        "origen": calculo.origen,
        "prohibida_circulacion": calculo.prohibida_circulacion,
        "fuente_url": FUENTE_URL_CADUCIDAD,
    }


def itv_estaciones_cerca(
    codigo_postal: str | None = None,
    municipio: str | None = None,
    provincia: str | None = None,
    comunidad: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    limite: int = 10,
) -> dict[str, Any]:
    """Busca estaciones ITV por código postal, municipio, provincia, comunidad o coordenadas.

    Args:
        codigo_postal: código postal español (5 dígitos).
        municipio: nombre del municipio (sin distinguir tildes ni mayúsculas).
        provincia: nombre de la provincia.
        comunidad: nombre de la comunidad autónoma; si no está incluida en el
            dataset, la respuesta lo indica en ``no_incluida`` con su motivo.
        lat: latitud en grados decimales para buscar por proximidad.
        lon: longitud en grados decimales para buscar por proximidad.
        limite: número máximo de estaciones devueltas.
    """
    no_incluida = comunidad_no_incluida(comunidad)
    if lat is not None and lon is not None:
        estaciones = buscar_cercanas(lat, lon, limite)
        consulta = f"{lat},{lon}"
    else:
        texto = codigo_postal or municipio or provincia or comunidad
        if not texto:
            raise ValueError(
                "indicá codigo_postal, municipio, provincia, comunidad o lat y lon"
            )
        consulta = texto
        estaciones = buscar_comunidad(comunidad) if comunidad else buscar(texto)
        if codigo_postal:
            estaciones = [e for e in estaciones if e["codigo_postal"] == codigo_postal]
        if provincia:
            estaciones = [
                e for e in estaciones if _normalizar(provincia) in _normalizar(e["provincia"])
            ]
        if municipio:
            estaciones = [
                e for e in estaciones if _normalizar(municipio) in _normalizar(e["municipio"])
            ]
        estaciones = estaciones[: max(limite, 0)]
        no_incluida = no_incluida or comunidad_no_incluida(consulta)
    return {
        "consulta": consulta,
        "total": len(estaciones),
        "estaciones": estaciones,
        "sugerencias": [] if (estaciones or no_incluida) else sugerencias(consulta),
        "fuente_url": fuente_comun(estaciones),
        "no_incluida": no_incluida,
    }


def itv_comparar_precios(
    tipo_vehiculo: str,
    provincia: str | None = None,
    codigo_postal: str | None = None,
    incluir_vecinas: bool = True,
) -> dict[str, Any]:
    """Compara la tarifa de la ITV local con las provincias limítrofes más baratas.

    Args:
        tipo_vehiculo: turismo_gasolina, turismo_diesel, turismo_electrico, moto,
            ciclomotor o furgoneta.
        provincia: provincia o comunidad consultada.
        codigo_postal: código postal alternativo a la provincia.
        incluir_vecinas: si es false, devuelve solo la tarifa local sin comparar.
    """
    consulta = codigo_postal or provincia
    if not consulta:
        raise ValueError("indicá provincia o codigo_postal")
    resultado = comparar(consulta, tipo_vehiculo)
    entrada = _entrada_tarifa(resultado["comunidad"])
    if not incluir_vecinas:
        resultado["vecinas"] = []
        resultado["vecinas_mas_caras"] = []
        resultado["vecina_mas_barata"] = None
        resultado["estacion_cercana"] = None
        resultado["estacion_provincia"] = None
        resultado["ahorro_estimado"] = None
        resultado["explicacion"] = (
            f"{resultado['explicacion']} No se incluyen provincias limítrofes "
            "(incluir_vecinas=false)."
        )
    aviso = _aviso(entrada)
    return {
        **resultado,
        "incluir_vecinas": incluir_vecinas,
        "aviso": aviso,
        "fuente_url": resultado["procedencia"]["local"]["fuente_url"],
    }


def itv_reglas_comunidad(comunidad: str) -> dict[str, Any]:
    """Devuelve régimen, tarifas completas, tasa DGT y segunda inspección de una comunidad.

    Args:
        comunidad: nombre o identificador de la comunidad autónoma (p. ej.
            «Madrid», «Comunitat Valenciana», «cataluna»).
    """
    entrada = _entrada_tarifa(comunidad)
    return {
        **entrada,
        "aviso": _aviso(entrada),
    }


def itv_estado_datos() -> dict[str, Any]:
    """Devuelve fechas de actualización, cobertura y fuentes oficiales del dataset."""
    cobertura = json.loads(RUTA_COBERTURA.read_text(encoding="utf-8"))
    return {
        **resumen(),
        "cobertura": cobertura,
        "fuente_url": FUENTE_URL_DATOS,
    }


server = MCPServer(
    name="itv-es",
    instructions=(
        "Servidor MCP de solo lectura con datos oficiales de la ITV en España: "
        "próxima inspección, segunda inspección, estaciones, comparación de precios, "
        "reglas por comunidad y estado del dataset."
    ),
    version=__version__,
)
for _herramienta in (
    itv_cuando_toca,
    itv_segunda_inspeccion,
    itv_estaciones_cerca,
    itv_comparar_precios,
    itv_reglas_comunidad,
    itv_estado_datos,
):
    server.tool()(_herramienta)


def _puerto(valor: str) -> int:
    try:
        puerto = int(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(f"puerto inválido: {valor!r}") from None
    if not 1 <= puerto <= 65535:
        raise argparse.ArgumentTypeError("el puerto debe estar entre 1 y 65535")
    return puerto


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="itv-mcp",
        description="Servidor MCP de solo lectura con datos oficiales de la ITV en España.",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="Transporte MCP: stdio (por defecto) o streamable-http.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Interfaz de escucha en streamable-http (por defecto 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=_puerto,
        default=8765,
        help="Puerto de escucha en streamable-http (por defecto 8765).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Arranca el servidor MCP en transporte stdio (por defecto) o streamable-http."""
    args = build_parser().parse_args(argv)
    if args.transport == "stdio":
        server.run(transport="stdio")
    else:
        server.run(transport="streamable-http", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
