"""Visor web local de itv-es (servidor HTTP con la librería estándar)."""

from itv_es.web.server import ServidorWeb, build_handler

__all__ = ["ServidorWeb", "build_handler"]
