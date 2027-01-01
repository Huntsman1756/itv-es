import json
from pathlib import Path

from itv_es.core.estado import resumen

DATOS = Path(__file__).resolve().parents[1] / "src" / "itv_es" / "data"


def test_resumen_estructura_y_coherencia_con_cobertura():
    cobertura = json.loads((DATOS / "cobertura.json").read_text(encoding="utf-8"))
    estaciones = json.loads((DATOS / "estaciones.json").read_text(encoding="utf-8"))

    datos = resumen()
    assert set(datos) == {
        "total_estaciones",
        "comunidades_cubiertas",
        "fechas_actualizacion",
        "fuentes",
    }
    assert datos["total_estaciones"] == len(estaciones)
    assert datos["total_estaciones"] == sum(
        entrada["registros"] for entrada in cobertura if entrada["incluida"]
    )
    assert datos["comunidades_cubiertas"] == sorted(
        entrada["comunidad"] for entrada in cobertura if entrada["incluida"]
    )
    assert datos["fechas_actualizacion"] == sorted({e["capturado_en"] for e in estaciones})
    assert "2027-01-01" in datos["fechas_actualizacion"]
    assert datos["fuentes"] == sorted({e["fuente_url"] for e in estaciones})
    assert datos["fuentes"]
