"""Servidor HTTP local del visor web de itv-es.

Solo usa la librería estándar (``http.server``) y reutiliza el core del
paquete: ``core.caducidad``, ``core.busqueda``, ``core.comparador`` y
``core.estado``. No abre puerto al importar: ``build_handler()`` devuelve el
manejador listo para pruebas y ``ServidorWeb`` lo arranca en host/puerto dados.
"""

from __future__ import annotations

import json
import unicodedata
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from itv_es import __version__
from itv_es.core.busqueda import buscar, buscar_comunidad, fuente_comun, sugerencias
from itv_es.core.caducidad import proxima_itv
from itv_es.core.comparador import comparar
from itv_es.core.estado import comunidad_no_incluida, resumen
from itv_es.data.estaciones import DIRECTORIO_DATOS, informe_cobertura_provincias
from itv_es.data.frescura import UMBRAL_DIAS_POR_DEFECTO, cargar_frescura
from itv_es.web.page import PAGINA_HTML, pagina_con_cita, pagina_estaciones

FUENTE_URL_CADUCIDAD = "https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841"


class ParametroInvalidoError(ValueError):
    """Falta un parámetro obligatorio o su valor no es válido."""


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return " ".join(sin_tildes.lower().split())


def _param(query: dict[str, list[str]], nombre: str) -> str | None:
    valores = query.get(nombre)
    if not valores:
        return None
    valor = valores[0].strip()
    return valor or None


def _cuando(query: dict[str, list[str]]) -> dict[str, Any]:
    matricula = _param(query, "matricula")
    fecha = _param(query, "fecha_matriculacion")
    if not matricula:
        raise ParametroInvalidoError("falta el parámetro obligatorio 'matricula'")
    if not fecha:
        raise ParametroInvalidoError("falta el parámetro obligatorio 'fecha_matriculacion'")
    tipo = _param(query, "tipo_vehiculo") or "turismo"
    ultima = _param(query, "fecha_ultima_itv")
    try:
        resultado = proxima_itv(
            date.fromisoformat(fecha),
            tipo,
            fecha_ultima_itv=date.fromisoformat(ultima) if ultima else None,
        )
    except ValueError as exc:
        raise ParametroInvalidoError(str(exc)) from exc
    return {
        "matricula": matricula,
        "tipo_vehiculo": resultado.tipo_vehiculo,
        "fecha_matriculacion": fecha,
        "fecha_ultima_itv": ultima,
        "fecha_proxima": resultado.fecha_proxima.isoformat(),
        "estado": resultado.estado,
        "tramo": resultado.tramo,
        "meses_cumplidos": resultado.meses_cumplidos,
        "referencia_normativa": resultado.referencia_normativa,
        "fuente_url": FUENTE_URL_CADUCIDAD,
    }


def _estaciones(query: dict[str, list[str]]) -> dict[str, Any]:
    provincia = _param(query, "provincia")
    q = _param(query, "q")
    if not provincia and not q:
        raise ParametroInvalidoError("indicá 'provincia' o 'q'")
    consulta = q or provincia
    assert consulta is not None
    estaciones = buscar(consulta)
    if provincia:
        filtro = _normalizar(provincia)
        estaciones = [e for e in estaciones if filtro in _normalizar(e["provincia"])]
    resultado = [{**e, "enlace_cita": e.get("url_cita") or None} for e in estaciones]
    no_incluida = comunidad_no_incluida(consulta) if not resultado else None
    return {
        "consulta": consulta,
        "total": len(resultado),
        "estaciones": resultado,
        "sugerencias": [] if (resultado or no_incluida) else sugerencias(consulta),
        "fuente_url": fuente_comun(resultado),
        "no_incluida": no_incluida,
    }


def _comparar(query: dict[str, list[str]]) -> dict[str, Any]:
    provincia = _param(query, "provincia")
    if not provincia:
        raise ParametroInvalidoError("falta el parámetro obligatorio 'provincia'")
    tipo = _param(query, "tipo_vehiculo") or "turismo_gasolina"
    try:
        resultado = comparar(provincia, tipo)
    except ValueError as exc:
        raise ParametroInvalidoError(str(exc)) from exc
    return {
        **resultado,
        "fuente_url": resultado["procedencia"]["local"]["fuente_url"],
    }


def _estado() -> dict[str, Any]:
    return {"ok": True, "estado": "ok", "version": __version__, "datos": resumen()}


def _cargar_estaciones() -> list[dict[str, Any]]:
    return json.loads((DIRECTORIO_DATOS / "estaciones.json").read_text(encoding="utf-8"))


def _informe_cobertura(query: dict[str, list[str]]) -> dict[str, Any]:
    """Informe de cobertura por provincia a partir de los JSON publicados."""
    datos = DIRECTORIO_DATOS
    estaciones = json.loads((datos / "estaciones.json").read_text(encoding="utf-8"))
    cobertura = json.loads((datos / "cobertura.json").read_text(encoding="utf-8"))
    return informe_cobertura_provincias(estaciones, cobertura)


def _informe_frescura(query: dict[str, list[str]]) -> dict[str, Any]:
    """Informe de frescura por fuente a partir del tarifas.json publicado."""
    umbral = _param(query, "umbral_dias")
    try:
        umbral_dias = int(umbral) if umbral is not None else UMBRAL_DIAS_POR_DEFECTO
    except ValueError as exc:
        raise ParametroInvalidoError("'umbral_dias' debe ser un entero >= 0") from exc
    if umbral_dias < 0:
        raise ParametroInvalidoError("'umbral_dias' debe ser un entero >= 0")
    return cargar_frescura(umbral_dias=umbral_dias)


RUTAS = {
    "/api/cuando": _cuando,
    "/api/estaciones": _estaciones,
    "/api/comparar": _comparar,
    "/api/informe-cobertura": _informe_cobertura,
    "/api/informe-frescura": _informe_frescura,
}


def build_handler():
    """Devuelve la clase manejadora HTTP sin abrir ningún puerto."""

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _enviar(self, codigo: int, cuerpo: bytes, tipo: str) -> None:
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _json(self, codigo: int, datos: Any) -> None:
            cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
            self._enviar(codigo, cuerpo, "application/json; charset=utf-8")

        def do_GET(self) -> None:
            partes = urlsplit(self.path)
            ruta = partes.path
            if ruta == "/":
                self._enviar(200, PAGINA_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            if ruta == "/estaciones":
                ccaa = (parse_qs(partes.query).get("ccaa") or [None])[0]
                estaciones = buscar_comunidad(ccaa) if ccaa else _cargar_estaciones()
                html = pagina_estaciones(estaciones)
                self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8")
                return
            if ruta == "/estaciones/con-cita":
                html = pagina_con_cita(_cargar_estaciones())
                self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8")
                return
            if ruta == "/api/estado":
                self._json(200, _estado())
                return
            funcion = RUTAS.get(ruta)
            if funcion is None:
                self._json(404, {"error": f"ruta desconocida: {ruta}"})
                return
            query = parse_qs(partes.query, keep_blank_values=True)
            try:
                self._json(200, funcion(query))
            except ParametroInvalidoError as exc:
                self._json(400, {"error": str(exc)})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})

    return Manejador


class ServidorWeb(ThreadingHTTPServer):
    """Servidor HTTP enhebrado en host y puerto configurables."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, host: str = "127.0.0.1", puerto: int = 8080, handler=None) -> None:
        super().__init__((host, puerto), handler or build_handler())
