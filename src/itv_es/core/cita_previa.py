"""Verificación de enlaces de cita previa (``url_cita``) de las estaciones.

Comprueba cada ``url_cita`` de forma respetuosa: espacia las peticiones al mismo
dominio, lee ``robots.txt`` antes de pedir la página y guarda el resultado en una
caché local en disco para no repetir comprobaciones dentro de la ventana de
caché. El resultado es tipado (``ok``, ``sin_cita`` o ``error``) y deja trazable
la decisión de poner ``url_cita: null``: si la fuente responde 404/410 o
redirige a portada sin cita previa, el estado es ``sin_cita``; una caída de red
nunca lanza excepción, se devuelve ``error``.
"""

from __future__ import annotations

import http.client
import json
import time
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ESTADOS = ("ok", "sin_cita", "error")
ESPERA_POR_DEFECTO = 1.0
CACHE_DIAS_POR_DEFECTO = 7
TIMEOUT_POR_DEFECTO = 10.0
USER_AGENT = "itv-es/0.1 (+https://github.com/Huntsman1756/itv-es)"
RUTAS_PORTADA = ("", "/", "/index.html", "/index.htm")
ERRORES_RED = (OSError, http.client.HTTPException, ValueError)


@dataclass(frozen=True)
class ResultadoCitaPrevia:
    """Resultado de comprobar el ``url_cita`` de una estación."""

    id: str | None
    url: str | None
    estado: str
    motivo: str = ""
    url_final: str | None = None


def _descargar_http(url: str, user_agent: str = USER_AGENT) -> tuple[int, str, str]:
    """Descarga una URL y devuelve ``(status, url_final, cuerpo)``.

    Los códigos de error HTTP se devuelven como resultado; los errores de red
    (``URLError``, timeout, TLS...) se propagan para que el verificador los
    convierta en estado ``error``.
    """
    peticion = Request(url, headers={"User-Agent": user_agent})
    try:
        with urlopen(peticion, timeout=TIMEOUT_POR_DEFECTO) as respuesta:
            return (
                respuesta.status,
                respuesta.geturl(),
                respuesta.read().decode("utf-8", "replace"),
            )
    except HTTPError as error:
        try:
            cuerpo = error.read().decode("utf-8", "replace") if error.fp else ""
        finally:
            error.close()
        return error.code, error.geturl() or url, cuerpo


def _es_portada(url: str) -> bool:
    ruta = urlparse(url).path
    return ruta in RUTAS_PORTADA


class VerificadorCitaPrevia:
    """Comprueba ``url_cita`` con espaciado, ``robots.txt`` y caché en disco."""

    def __init__(
        self,
        *,
        cache_path: str | Path | None = None,
        espera: float = ESPERA_POR_DEFECTO,
        cache_dias: float = CACHE_DIAS_POR_DEFECTO,
        descargar: Callable[[str], tuple[int, str, str]] | None = None,
        dormir: Callable[[float], None] = time.sleep,
        ahora: Callable[[], float] = time.time,
    ) -> None:
        self.cache_path = Path(cache_path) if cache_path is not None else None
        self.espera = espera
        self.cache_dias = cache_dias
        self._descargar = descargar or _descargar_http
        self._dormir = dormir
        self._ahora = ahora
        self._ultimo_por_dominio: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._cache: dict[str, dict[str, Any]] = self._cargar_cache()

    # -- caché ---------------------------------------------------------------

    def _cargar_cache(self) -> dict[str, dict[str, Any]]:
        if self.cache_path is None or not self.cache_path.exists():
            return {}
        try:
            datos = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return datos if isinstance(datos, dict) else {}

    def _guardar_cache(self) -> None:
        if self.cache_path is None:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self._cache, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def _entrada_vigente(self, url: str) -> dict[str, Any] | None:
        entrada = self._cache.get(url)
        if not isinstance(entrada, dict):
            return None
        comprobado = entrada.get("comprobado_en")
        if not isinstance(comprobado, (int, float)):
            return None
        if self._ahora() - comprobado > self.cache_dias * 86400:
            return None
        return entrada

    def _guardar_resultado(self, resultado: ResultadoCitaPrevia) -> ResultadoCitaPrevia:
        if resultado.url is not None:
            self._cache[resultado.url] = {
                "comprobado_en": self._ahora(),
                "estado": resultado.estado,
                "motivo": resultado.motivo,
                "url_final": resultado.url_final,
            }
        return resultado

    # -- espaciado -----------------------------------------------------------

    def _pedir(self, url: str) -> tuple[int, str, str]:
        dominio = urlparse(url).netloc
        ultimo = self._ultimo_por_dominio.get(dominio)
        if ultimo is not None:
            restante = self.espera - (self._ahora() - ultimo)
            if restante > 0:
                self._dormir(restante)
        self._ultimo_por_dominio[dominio] = self._ahora()
        return self._descargar(url)

    # -- robots.txt ----------------------------------------------------------

    def _robots_de(
        self, dominio: str, esquema: str
    ) -> tuple[urllib.robotparser.RobotFileParser | None, str]:
        """Devuelve ``(robotparser, motivo_error)``; ``None`` con motivo si falló la red."""
        if dominio in self._robots:
            return self._robots[dominio], ""
        robots_url = f"{esquema}://{dominio}/robots.txt"
        try:
            status, _final, cuerpo = self._pedir(robots_url)
        except ERRORES_RED as error:  # red caída: nunca lanzar
            return None, f"robots.txt inaccesible: {error}"
        parser = urllib.robotparser.RobotFileParser(robots_url)
        if status in (401, 403):
            parser.disallow_all = True
        elif status >= 400:
            parser.allow_all = True
        else:
            parser.parse(cuerpo.splitlines())
        self._robots[dominio] = parser
        return parser, ""

    # -- comprobación --------------------------------------------------------

    def verificar(self, id_estacion: str | None, url: str | None) -> ResultadoCitaPrevia:
        """Comprueba un ``url_cita``; nunca lanza por red caída."""
        if not url:
            return ResultadoCitaPrevia(
                id_estacion, None, "sin_cita", "la fuente no publica url_cita"
            )
        cacheada = self._entrada_vigente(url)
        if cacheada is not None:
            return ResultadoCitaPrevia(
                id_estacion,
                url,
                cacheada.get("estado", "error"),
                cacheada.get("motivo", ""),
                cacheada.get("url_final"),
            )
        return self._guardar_resultado(self._comprobar(id_estacion, url))

    def _comprobar(self, id_estacion: str | None, url: str) -> ResultadoCitaPrevia:
        parseada = urlparse(url)
        if parseada.scheme not in ("http", "https") or not parseada.netloc:
            return ResultadoCitaPrevia(id_estacion, url, "error", "url no http(s)")
        robots, error_robots = self._robots_de(parseada.netloc, parseada.scheme)
        if robots is None:
            return ResultadoCitaPrevia(id_estacion, url, "error", error_robots)
        if not robots.can_fetch(USER_AGENT, url):
            return ResultadoCitaPrevia(id_estacion, url, "error", "robots.txt prohíbe la ruta")
        try:
            status, url_final, _cuerpo = self._pedir(url)
        except ERRORES_RED as error:  # red caída: nunca lanzar
            return ResultadoCitaPrevia(id_estacion, url, "error", f"red no disponible: {error}")
        if status in (404, 410):
            return ResultadoCitaPrevia(id_estacion, url, "sin_cita", f"HTTP {status}", url_final)
        if status >= 400:
            return ResultadoCitaPrevia(id_estacion, url, "error", f"HTTP {status}", url_final)
        if _es_portada(url_final) and not _es_portada(url):
            return ResultadoCitaPrevia(
                id_estacion,
                url,
                "sin_cita",
                "la fuente redirige a portada sin cita previa",
                url_final,
            )
        return ResultadoCitaPrevia(
            id_estacion, url, "ok", "enlace de cita previa operativo", url_final
        )

    def verificar_estaciones(self, estaciones: list[dict[str, Any]]) -> list[ResultadoCitaPrevia]:
        """Verifica el ``url_cita`` de cada estación y persiste la caché."""
        resultados = [self.verificar(e.get("id"), e.get("url_cita")) for e in estaciones]
        self._guardar_cache()
        return resultados


def verificar_estaciones(
    estaciones: list[dict[str, Any]], **opciones: Any
) -> list[ResultadoCitaPrevia]:
    """Atajo: verifica las estaciones con un :class:`VerificadorCitaPrevia`."""
    return VerificadorCitaPrevia(**opciones).verificar_estaciones(estaciones)
