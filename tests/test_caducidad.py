from datetime import date

import pytest

from itv_es.core.caducidad import (
    ESTADO_CADUCADA,
    ESTADO_EXENTO,
    ESTADO_PROXIMA_CITA,
    TRAMOS,
    TipoVehiculoDesconocidoError,
    proxima_itv,
)

# Frecuencias copiadas literalmente del art. 6.1 del RD 920/2017
# (https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841):
# - Ciclomotor de dos ruedas (L1e): hasta 3 años exento; después cada 2 años.
# - Motocicleta y resto de L: hasta 4 años exento; después cada 2 años.
# - Turismo (M1): hasta 4 años exento; de 4 a 10, cada 2 años; más de 10, cada año.
# - Furgoneta (N1, hasta 3,5 t): hasta 2 años exenta; de 2 a 6, cada 2 años;
#   de 6 a 10, cada año; más de 10, cada 6 meses.

MATRICULA = date(2000, 6, 15)


def _anios(anios: int, meses: int = 0, dias: int = 0) -> date:
    total = MATRICULA.month - 1 + anios * 12 + meses
    return date(MATRICULA.year + total // 12, total % 12 + 1, MATRICULA.day + dias)


# --- Exención (primer tramo de cada tipo) --------------------------------


@pytest.mark.parametrize(
    ("tipo", "tramo", "anios_exento", "primera_itv"),
    [
        ("ciclomotor", "exento_hasta_3", 3, date(2003, 6, 15)),
        ("motocicleta", "exento_hasta_4", 4, date(2004, 6, 15)),
        ("turismo", "exento_hasta_4", 4, date(2004, 6, 15)),
        ("furgoneta", "exento_hasta_2", 2, date(2002, 6, 15)),
    ],
)
def test_exento_y_primera_itv(tipo, tramo, anios_exento, primera_itv):
    resultado = proxima_itv(MATRICULA, tipo, _anios(anios_exento - 1))
    assert resultado.estado == ESTADO_EXENTO
    assert resultado.tramo == tramo
    assert resultado.fecha_proxima == primera_itv


def test_primer_dia_de_exencion_cumplida_ya_tiene_cita():
    # Furgoneta: hasta 2 años exenta; el día del segundo aniversario ya toca ITV.
    resultado = proxima_itv(MATRICULA, "furgoneta", date(2002, 6, 15))
    assert resultado.estado == ESTADO_PROXIMA_CITA
    assert resultado.tramo == "bienal_2_6"
    assert resultado.fecha_proxima == date(2002, 6, 15)


# --- Turismo (M1): hasta 4 años exento; de 4 a 10, cada 2 años; más de 10, cada año


def test_turismo_exactamente_4_anios_pasa_a_bienal():
    resultado = proxima_itv(MATRICULA, "turismo", date(2004, 6, 15))
    assert resultado.tramo == "bienal_4_10"
    assert resultado.estado == ESTADO_PROXIMA_CITA
    assert resultado.fecha_proxima == date(2004, 6, 15)  # 4 años = primera ITV
    assert resultado.meses_cumplidos == 48


def test_turismo_un_dia_antes_de_los_4_anios_sigue_exento():
    resultado = proxima_itv(MATRICULA, "turismo", date(2004, 6, 14))
    assert resultado.estado == ESTADO_EXENTO
    assert resultado.fecha_proxima == date(2004, 6, 15)


def test_turismo_en_tramo_bienal_salta_de_dos_en_dos_anios():
    # Edad 5 años: la próxima cita es el aniversario 6 (cada 2 años).
    resultado = proxima_itv(MATRICULA, "turismo", date(2005, 6, 15))
    assert resultado.tramo == "bienal_4_10"
    assert resultado.fecha_proxima == date(2006, 6, 15)


def test_turismo_exactamente_10_anios_pasa_a_anual():
    resultado = proxima_itv(MATRICULA, "turismo", date(2010, 6, 15))
    assert resultado.tramo == "anual_mas_10"
    assert resultado.estado == ESTADO_PROXIMA_CITA
    assert resultado.fecha_proxima == date(2010, 6, 15)  # cita de los 10 años


def test_turismo_mas_de_10_anios_es_anual():
    resultado = proxima_itv(MATRICULA, "turismo", date(2010, 6, 16))
    assert resultado.tramo == "anual_mas_10"
    assert resultado.fecha_proxima == date(2011, 6, 15)
    resultado = proxima_itv(MATRICULA, "turismo", date(2024, 6, 15))
    assert resultado.tramo == "anual_mas_10"
    assert resultado.fecha_proxima == date(2024, 6, 15)
    assert proxima_itv(MATRICULA, "turismo", date(2024, 6, 16)).fecha_proxima == date(
        2025, 6, 15
    )


# --- Motocicleta y resto de L: hasta 4 años exento; después cada 2 años


def test_motocicleta_mas_de_4_anios_es_bienal():
    resultado = proxima_itv(MATRICULA, "motocicleta", date(2005, 6, 15))
    assert resultado.tramo == "bienal_mas_4"
    assert resultado.fecha_proxima == date(2006, 6, 15)
    # Sigue siendo bienal pasados muchos años (no hay tramo anual).
    resultado = proxima_itv(MATRICULA, "motocicleta", date(2024, 6, 16))
    assert resultado.tramo == "bienal_mas_4"
    assert resultado.fecha_proxima == date(2026, 6, 15)


def test_motocicleta_alias_moto():
    assert proxima_itv(MATRICULA, "moto", date(2005, 6, 15)).tipo_vehiculo == "motocicleta"


# --- Ciclomotor (L1e): hasta 3 años exento; después cada 2 años


def test_ciclomotor_a_los_3_anios_pasa_a_bienal():
    resultado = proxima_itv(MATRICULA, "ciclomotor", date(2003, 6, 15))
    assert resultado.tramo == "bienal_mas_3"
    assert resultado.estado == ESTADO_PROXIMA_CITA
    assert resultado.fecha_proxima == date(2003, 6, 15)  # primera ITV a los 3 años
    assert proxima_itv(MATRICULA, "ciclomotor", date(2004, 6, 15)).fecha_proxima == date(
        2005, 6, 15
    )


# --- Furgoneta (N1 hasta 3,5 t): 2, 6 y 10 años


def test_furgoneta_tramo_2_a_6_bienal():
    resultado = proxima_itv(MATRICULA, "furgoneta", date(2003, 6, 15))
    assert resultado.tramo == "bienal_2_6"
    assert resultado.fecha_proxima == date(2004, 6, 15)


def test_furgoneta_exactamente_6_anios_pasa_a_anual():
    resultado = proxima_itv(MATRICULA, "furgoneta", date(2006, 6, 15))
    assert resultado.tramo == "anual_6_10"
    assert resultado.fecha_proxima == date(2006, 6, 15)  # cita de los 6 años
    assert proxima_itv(MATRICULA, "furgoneta", date(2007, 6, 15)).fecha_proxima == date(
        2007, 6, 15
    )
    assert proxima_itv(MATRICULA, "furgoneta", date(2007, 6, 16)).fecha_proxima == date(
        2008, 6, 15
    )


def test_furgoneta_exactamente_10_anios_pasa_a_semestral():
    resultado = proxima_itv(MATRICULA, "furgoneta", date(2010, 6, 15))
    assert resultado.tramo == "semestral_mas_10"
    assert resultado.fecha_proxima == date(2010, 6, 15)  # cita de los 10 años
    assert proxima_itv(MATRICULA, "furgoneta", date(2010, 6, 16)).fecha_proxima == date(
        2010, 12, 15
    )
    assert proxima_itv(MATRICULA, "furgoneta", date(2011, 6, 15)).tramo == "semestral_mas_10"


# --- Fechas límite exactas y fin de mes -----------------------------------


def test_aniversario_exacto_cuenta_los_anios_cumplidos():
    resultado = proxima_itv(date(2020, 3, 15), "turismo", date(2024, 3, 15))
    assert resultado.meses_cumplidos == 48
    assert resultado.tramo == "bienal_4_10"
    assert proxima_itv(date(2020, 3, 15), "turismo", date(2024, 3, 14)).tramo == "exento_hasta_4"


def test_matricula_a_fin_de_mes_no_se_desborda():
    # Matrícula el 31 de enero: el semestral cae el 31 de julio, no el 31 de agosto.
    resultado = proxima_itv(date(2000, 1, 31), "furgoneta", date(2010, 8, 1))
    assert resultado.tramo == "semestral_mas_10"
    assert resultado.fecha_proxima == date(2011, 1, 31)
    assert proxima_itv(date(2000, 1, 31), "furgoneta", date(2010, 7, 31)).fecha_proxima == date(
        2010, 7, 31
    )


def test_matricula_29_de_febrero_en_anio_no_bisiesto():
    resultado = proxima_itv(date(2016, 2, 29), "turismo", date(2020, 2, 28))
    assert resultado.tramo == "exento_hasta_4"
    assert resultado.fecha_proxima == date(2020, 2, 29)
    assert proxima_itv(date(2016, 2, 29), "turismo", date(2020, 2, 29)).tramo == "bienal_4_10"


# --- Estado caducada ------------------------------------------------------


def test_caducada_cuando_la_ultima_itv_ya_vencio():
    # Última ITV a los 6 años, bienal -> vence a los 8; referencia a los 9.
    resultado = proxima_itv(
        MATRICULA, "turismo", date(2009, 6, 15), fecha_ultima_itv=date(2006, 6, 15)
    )
    assert resultado.estado == ESTADO_CADUCADA
    assert resultado.fecha_proxima == date(2008, 6, 15)
    assert resultado.tramo == "bienal_4_10"


def test_proxima_cita_con_ultima_itv_vigente():
    resultado = proxima_itv(
        MATRICULA, "turismo", date(2007, 6, 15), fecha_ultima_itv=date(2006, 6, 15)
    )
    assert resultado.estado == ESTADO_PROXIMA_CITA
    assert resultado.fecha_proxima == date(2008, 6, 15)


# --- Entradas inválidas ---------------------------------------------------


@pytest.mark.parametrize("tipo", ["camion", "autobus", "tractor", "", "turismoo"])
def test_tipo_de_vehiculo_desconocido(tipo):
    with pytest.raises(TipoVehiculoDesconocidoError) as exc:
        proxima_itv(MATRICULA, tipo, date(2020, 1, 1))
    assert "desconocido" in str(exc.value)
    assert "turismo" in str(exc.value)  # enumera los tipos admitidos


def test_tipo_no_texto():
    with pytest.raises(TipoVehiculoDesconocidoError):
        proxima_itv(MATRICULA, None, date(2020, 1, 1))


def test_fecha_referencia_anterior_a_matriculacion():
    with pytest.raises(ValueError):
        proxima_itv(MATRICULA, "turismo", date(1999, 1, 1))


def test_tramos_declarados_para_los_cuatro_tipos():
    assert set(TRAMOS) == {"ciclomotor", "motocicleta", "turismo", "furgoneta"}
    assert [t.nombre for t in TRAMOS["furgoneta"]] == [
        "exento_hasta_2",
        "bienal_2_6",
        "anual_6_10",
        "semestral_mas_10",
    ]
