"""Cálculo puro (sin I/O) del plazo de segunda inspección por comunidad.

Marco estatal: Real Decreto 920/2017, de 23 de octubre, por el que se regula la
inspección técnica de vehículos (https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841).
Tras una inspección desfavorable el vehículo debe someterse a una segunda
inspección dentro del plazo que fija la comunidad autónoma; si no lo hace,
vuelve a pasar una inspección ordinaria completa. El plazo genérico del RD
920/2017 es de dos meses (60 días).

``resultado`` admite tres valores:

- ``grave``: defectos graves (subsanables). El vehículo puede circular hasta la
  estación para la segunda inspección.
- ``muy_grave``: defectos muy graves (subsanables). El RD 920/2017 prohíbe la
  circulación del vehículo, que debe trasladarse por otros medios; el plazo para
  la segunda inspección es el de la comunidad (el RD no lo acorta).
- ``no_subsanable``: el vehículo no puede volver a inspección de segunda: no hay
  fecha límite y deberá pasar una inspección ordinaria.

Los plazos por comunidad salen de ``segunda_inspeccion.plazo_dias`` del dataset
empaquetado (``itv_es/data/tarifas.json``).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

RESULTADO_GRAVE = "grave"
RESULTADO_MUY_GRAVE = "muy_grave"
RESULTADO_NO_SUBSANABLE = "no_subsanable"

RESULTADOS = (RESULTADO_GRAVE, RESULTADO_MUY_GRAVE, RESULTADO_NO_SUBSANABLE)

# Plazo genérico del RD 920/2017: dos meses para la segunda inspección.
PLAZO_GENERICO_DIAS = 60

ORIGEN_COMUNIDAD = "comunidad"
ORIGEN_RD920_2017 = "rd920_2017"


class ResultadoDesconocidoError(ValueError):
    """El resultado de la inspección no es grave, muy grave ni no subsanable."""


@dataclass(frozen=True)
class ReglaComunidad:
    comunidad: str
    plazo_grave_dias: int
    # El RD 920/2017 no acorta el plazo para los defectos muy graves: la
    # comunidad puede fijar uno menor y, si no lo hace, coincide con el grave.
    plazo_muy_grave_dias: int


@dataclass(frozen=True)
class ResultadoSegundaInspeccion:
    comunidad: str | None
    resultado: str
    fecha_limite: date | None
    plazo_dias: int | None
    origen: str
    prohibida_circulacion: bool


# Una entrada por comunidad con regla propia; el plazo es el de
# ``segunda_inspeccion.plazo_dias`` de tarifas.json (BOE + boletín autonómico
# citado en ``fuente_url`` de cada tarifa).
REGLAS: dict[str, ReglaComunidad] = {
    # Andalucía: 60 días (BOJA Nº 246, 20/12/2016).
    "andalucia": ReglaComunidad("andalucia", 60, 60),
    # Aragón: plazo genérico de dos meses del RD 920/2017 (60 días).
    "aragon": ReglaComunidad("aragon", 60, 60),
    # Asturias: 21 días naturales desde la primera inspección.
    "asturias": ReglaComunidad("asturias", 21, 21),
    # Canarias: 60 días para la segunda inspección.
    "canarias": ReglaComunidad("canarias", 60, 60),
    # Cantabria: 15 días.
    "cantabria": ReglaComunidad("cantabria", 15, 15),
    # Castilla-La Mancha: 60 días (DOCM Nº 251, 30/12/2024).
    "castilla-la-mancha": ReglaComunidad("castilla-la-mancha", 60, 60),
    # Castilla y León: 30 días.
    "castilla-y-leon": ReglaComunidad("castilla-y-leon", 30, 30),
    # Cataluña: 15 días.
    "cataluna": ReglaComunidad("cataluna", 15, 15),
    # Ceuta: 60 días.
    "ceuta": ReglaComunidad("ceuta", 60, 60),
    # Comunitat Valenciana: 60 días.
    "comunitat-valenciana": ReglaComunidad("comunitat-valenciana", 60, 60),
    # Extremadura: 60 días.
    "extremadura": ReglaComunidad("extremadura", 60, 60),
    # Galicia: 60 días.
    "galicia": ReglaComunidad("galicia", 60, 60),
    # Illes Balears: 7 días, el plazo más corto del Estado.
    "illes-balears": ReglaComunidad("illes-balears", 7, 7),
    # La Rioja: 30 días.
    "la-rioja": ReglaComunidad("la-rioja", 30, 30),
    # Comunidad de Madrid: 15 días (tarifa reducida).
    "madrid": ReglaComunidad("madrid", 15, 15),
    # Melilla: 60 días.
    "melilla": ReglaComunidad("melilla", 60, 60),
    # Región de Murcia: 15 días (tarifa reducida).
    "murcia": ReglaComunidad("murcia", 15, 15),
    # Navarra: 60 días.
    "navarra": ReglaComunidad("navarra", 60, 60),
    # País Vasco: 30 días.
    "pais-vasco": ReglaComunidad("pais-vasco", 30, 30),
}


# Nombres oficiales que no coinciden con el id del dataset.
ALIAS_COMUNIDADES = {
    "comunidad de madrid": "madrid",
    "region de murcia": "murcia",
}


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _buscar_regla(comunidad: str) -> ReglaComunidad | None:
    if not isinstance(comunidad, str) or not comunidad.strip():
        return None
    buscado = _normalizar(comunidad)
    slug = ALIAS_COMUNIDADES.get(buscado, buscado.replace(" ", "-"))
    return REGLAS.get(slug) or REGLAS.get(buscado)


def segunda_inspeccion(
    comunidad: str,
    resultado: str,
    fecha_primera_inspeccion: date,
) -> ResultadoSegundaInspeccion:
    """Calcula la fecha límite de la segunda inspección.

    ``comunidad`` acepta el id o el nombre de la comunidad (con o sin tildes);
    si no tiene regla propia se aplica el plazo genérico de 60 días del
    RD 920/2017. Con ``no_subsanable`` no hay fecha límite (``None``).
    """
    if resultado not in RESULTADOS:
        raise ResultadoDesconocidoError(
            f"resultado de inspección desconocido: {resultado!r}; "
            f"usa uno de {', '.join(RESULTADOS)}"
        )

    regla = _buscar_regla(comunidad)
    if resultado == RESULTADO_NO_SUBSANABLE:
        return ResultadoSegundaInspeccion(
            comunidad=regla.comunidad if regla else None,
            resultado=resultado,
            fecha_limite=None,
            plazo_dias=None,
            origen=ORIGEN_COMUNIDAD if regla else ORIGEN_RD920_2017,
            prohibida_circulacion=True,
        )

    if regla is None:
        plazo = PLAZO_GENERICO_DIAS
        origen = ORIGEN_RD920_2017
        clave = None
    else:
        plazo = (
            regla.plazo_muy_grave_dias
            if resultado == RESULTADO_MUY_GRAVE
            else regla.plazo_grave_dias
        )
        origen = ORIGEN_COMUNIDAD
        clave = regla.comunidad

    return ResultadoSegundaInspeccion(
        comunidad=clave,
        resultado=resultado,
        fecha_limite=fecha_primera_inspeccion + timedelta(days=plazo),
        plazo_dias=plazo,
        origen=origen,
        prohibida_circulacion=resultado == RESULTADO_MUY_GRAVE,
    )
