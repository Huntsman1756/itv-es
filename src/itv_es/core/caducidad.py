"""Cálculo puro (sin I/O) de la fecha de próxima ITV según el RD 920/2017.

Frecuencias del artículo 6.1 del RD 920/2017 consolidado
(https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841):

- Ciclomotor de dos ruedas (L1e): hasta 3 años exento; después cada 2 años.
- Motocicleta y resto de la categoría L: hasta 4 años exento; después cada 2 años.
- Turismo particular (M1): hasta 4 años exento; de 4 a 10, cada 2 años; más de 10, cada año.
- Vehículo ligero de carga / furgoneta (N1 hasta 3,5 t): hasta 2 años exenta;
  de 2 a 6, cada 2 años; de 6 a 10, cada año; más de 10, cada 6 meses.
- Caravana (O2 caravanas remolcadas): hasta 6 años exenta; después cada 2 años.
- Remolque y semirremolque (O2 no caravana, O3 y O4): hasta 10 años, cada año;
  más de 10, cada 6 meses (sin exención inicial).
- Vehículo agrícola (T: resto de tractores de ruedas agrícolas o forestales,
  máquinas automotrices, remolques especiales y tractocarros): hasta 8 años
  exento; de 8 a 16, cada 2 años; más de 16, cada año.
- Vehículo de alquiler (M1): el RD 920/2017 no fija un régimen especial de
  alquiler, así que se aplica la tabla del turismo (4, 2 y 1 año).

Cada tramo lleva en ``referencia`` la referencia normativa concreta.

``tramo`` es el tramo normativo aplicado (``exento_hasta_4``, ``bienal_4_10``,
``anual_mas_10``, ``semestral_mas_10``...), ``estado`` es ``exento``,
``proxima_cita`` o ``caducada`` (solo con ``fecha_ultima_itv`` y la ITV ya
vencida), y ``fecha_proxima`` es la fecha de la próxima cita (o, si ``exento``,
la fecha de la primera ITV obligatoria).

La edad se mide en meses cumplidos el día del aniversario: la misma fecha del
aniversario ya cuenta como cumplidos esos años (matrícula 2020-03-15 → el
2024-03-15 tiene 4 años exactos, tramo bienal en turismo).
"""

from __future__ import annotations

import calendar
import unicodedata
from dataclasses import dataclass
from datetime import date

ESTADO_EXENTO = "exento"
ESTADO_PROXIMA_CITA = "proxima_cita"
ESTADO_CADUCADA = "caducada"


class TipoVehiculoDesconocidoError(ValueError):
    """El tipo de vehículo no tiene tramos de frecuencia definidos."""


@dataclass(frozen=True)
class Tramo:
    nombre: str
    edad_inicio_meses: int
    intervalo_meses: int | None  # None = exento de ITV
    referencia: str


@dataclass(frozen=True)
class ResultadoItv:
    fecha_proxima: date
    estado: str
    tramo: str
    tipo_vehiculo: str
    meses_cumplidos: int
    referencia_normativa: str


_RD_920 = "RD 920/2017, art. 6.1 (BOE-A-2017-12841)"
REF_L1E = f"{_RD_920}, categoría L, L1e (ciclomotores)"
REF_RESTO_L = f"{_RD_920}, categoría L, resto de L"
REF_M1 = f"{_RD_920}, categoría M1"
REF_N1 = f"{_RD_920}, categoría N1"
REF_CARAVANA = f"{_RD_920}, O2 caravanas remolcadas"
REF_REMOLQUE = f"{_RD_920}, O2 (excepto caravanas), O3 y O4"
REF_AGRICOLA = (
    f"{_RD_920}, T: resto de tractores de ruedas agrícolas o forestales, "
    "máquinas automotrices, remolques especiales y tractocarros"
)
REF_ALQUILER = f"{_RD_920}, categoría M1 (sin régimen especial de alquiler)"

# Tramos en orden creciente de edad; el último se repite sin fin.
TRAMOS: dict[str, tuple[Tramo, ...]] = {
    "ciclomotor": (
        Tramo("exento_hasta_3", 0, None, REF_L1E),
        Tramo("bienal_mas_3", 36, 24, REF_L1E),
    ),
    "motocicleta": (
        Tramo("exento_hasta_4", 0, None, REF_RESTO_L),
        Tramo("bienal_mas_4", 48, 24, REF_RESTO_L),
    ),
    "turismo": (
        Tramo("exento_hasta_4", 0, None, REF_M1),
        Tramo("bienal_4_10", 48, 24, REF_M1),
        Tramo("anual_mas_10", 120, 12, REF_M1),
    ),
    "furgoneta": (
        Tramo("exento_hasta_2", 0, None, REF_N1),
        Tramo("bienal_2_6", 24, 24, REF_N1),
        Tramo("anual_6_10", 72, 12, REF_N1),
        Tramo("semestral_mas_10", 120, 6, REF_N1),
    ),
    "caravana": (
        Tramo("exento_hasta_6", 0, None, REF_CARAVANA),
        Tramo("bienal_mas_6", 72, 24, REF_CARAVANA),
    ),
    "remolque": (
        Tramo("anual_hasta_10", 0, 12, REF_REMOLQUE),
        Tramo("semestral_mas_10", 120, 6, REF_REMOLQUE),
    ),
    "agricola": (
        Tramo("exento_hasta_8", 0, None, REF_AGRICOLA),
        Tramo("bienal_8_16", 96, 24, REF_AGRICOLA),
        Tramo("anual_mas_16", 192, 12, REF_AGRICOLA),
    ),
    "alquiler": (
        Tramo("exento_hasta_4", 0, None, REF_ALQUILER),
        Tramo("bienal_4_10", 48, 24, REF_ALQUILER),
        Tramo("anual_mas_10", 120, 12, REF_ALQUILER),
    ),
}

ALIAS_TIPOS = {
    "moto": "motocicleta",
    "coche": "turismo",
    "turismo_gasolina": "turismo",
    "turismo_diesel": "turismo",
    "turismo_electrico": "turismo",
}


def _normalizar_tipo(tipo_vehiculo: str) -> str:
    if not isinstance(tipo_vehiculo, str):
        raise TipoVehiculoDesconocidoError(
            f"tipo de vehículo desconocido: {tipo_vehiculo!r}; "
            f"usa uno de {', '.join(sorted(TRAMOS))}"
        )
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", tipo_vehiculo.lower().strip())
        if unicodedata.category(c) != "Mn"
    )
    clave = ALIAS_TIPOS.get(sin_tildes, sin_tildes)
    if clave not in TRAMOS:
        raise TipoVehiculoDesconocidoError(
            f"tipo de vehículo desconocido: {tipo_vehiculo!r}; "
            f"usa uno de {', '.join(sorted(TRAMOS))}"
        )
    return clave


def _sumar_meses(fecha: date, meses: int) -> date:
    total = fecha.month - 1 + meses
    anio = fecha.year + total // 12
    mes = total % 12 + 1
    dia = min(fecha.day, calendar.monthrange(anio, mes)[1])
    return date(anio, mes, dia)


def _meses_cumplidos(desde: date, hasta: date) -> int:
    meses = (hasta.year - desde.year) * 12 + hasta.month - desde.month
    if hasta.day < desde.day:
        meses -= 1
    return meses


def _tramo_para(clave: str, meses: int) -> Tramo:
    aplicable = TRAMOS[clave][0]
    for tramo in TRAMOS[clave]:
        if meses >= tramo.edad_inicio_meses:
            aplicable = tramo
    return aplicable


def _fecha_proxima_por_calendario(clave: str, matriculacion: date, referencia: date) -> date:
    tramos = TRAMOS[clave]
    edad = next(t.edad_inicio_meses for t in tramos if t.intervalo_meses is not None)
    if edad == 0:
        # Sin tramo de exención (p. ej. remolque: ITV anual desde el primer año):
        # la primera inspección vence al cumplir el primer intervalo.
        edad = _tramo_para(clave, 0).intervalo_meses or 0
    while True:
        fecha = _sumar_meses(matriculacion, edad)
        if fecha >= referencia:
            return fecha
        intervalo = _tramo_para(clave, edad).intervalo_meses
        assert intervalo is not None  # la edad inicial ya es de un tramo con intervalo
        edad += intervalo


def proxima_itv(
    fecha_primera_matriculacion: date,
    tipo_vehiculo: str,
    fecha_referencia: date | None = None,
    *,
    fecha_ultima_itv: date | None = None,
) -> ResultadoItv:
    """Calcula la próxima ITV y el tramo normativo aplicado.

    ``fecha_referencia`` por defecto es hoy. Si se pasa ``fecha_ultima_itv``, la
    validez se cuenta desde esa inspección: cuando la referencia ya la supera el
    estado es ``caducada`` y ``fecha_proxima`` es la fecha en que venció.
    """
    clave = _normalizar_tipo(tipo_vehiculo)
    referencia = fecha_referencia if fecha_referencia is not None else date.today()
    if referencia < fecha_primera_matriculacion:
        raise ValueError("la fecha de referencia es anterior a la primera matriculación")

    meses = _meses_cumplidos(fecha_primera_matriculacion, referencia)
    tramo = _tramo_para(clave, meses)

    if tramo.intervalo_meses is None:
        primera_itv = next(
            t.edad_inicio_meses for t in TRAMOS[clave] if t.intervalo_meses is not None
        )
        return ResultadoItv(
            fecha_proxima=_sumar_meses(fecha_primera_matriculacion, primera_itv),
            estado=ESTADO_EXENTO,
            tramo=tramo.nombre,
            tipo_vehiculo=clave,
            meses_cumplidos=meses,
            referencia_normativa=tramo.referencia,
        )

    if fecha_ultima_itv is not None:
        if fecha_ultima_itv > referencia or fecha_ultima_itv < fecha_primera_matriculacion:
            raise ValueError("la última ITV debe estar entre la matriculación y la referencia")
        tramo_ultima = _tramo_para(
            clave, _meses_cumplidos(fecha_primera_matriculacion, fecha_ultima_itv)
        )
        intervalo = tramo_ultima.intervalo_meses or tramo.intervalo_meses
        vencimiento = _sumar_meses(fecha_ultima_itv, intervalo)
        estado = ESTADO_CADUCADA if referencia > vencimiento else ESTADO_PROXIMA_CITA
        return ResultadoItv(
            fecha_proxima=vencimiento,
            estado=estado,
            tramo=tramo_ultima.nombre,
            tipo_vehiculo=clave,
            meses_cumplidos=meses,
            referencia_normativa=tramo_ultima.referencia,
        )

    return ResultadoItv(
        fecha_proxima=_fecha_proxima_por_calendario(clave, fecha_primera_matriculacion, referencia),
        estado=ESTADO_PROXIMA_CITA,
        tramo=tramo.nombre,
        tipo_vehiculo=clave,
        meses_cumplidos=meses,
        referencia_normativa=tramo.referencia,
    )
