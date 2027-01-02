"""Tests de la CLI JSON-first: subcomandos, JSON válido, --table y errores."""

import json
from datetime import date

import pytest

from itv_es import mcp_server
from itv_es.cli import build_parser, main
from itv_es.core.estado import resumen


def _json(capsys, argv):
    codigo = main(argv)
    capturado = capsys.readouterr()
    assert codigo == 0, capturado.err
    return json.loads(capturado.out)


def _error(capsys, argv):
    """Ejecuta un comando que debe fallar y devuelve (código, stderr)."""
    try:
        codigo = main(argv)
    except SystemExit as exc:  # errores de argparse
        codigo = exc.code
    capturado = capsys.readouterr()
    assert isinstance(codigo, int)
    return codigo, capturado.err


def test_cuando_sin_ultima_devuelve_json_con_proxima_fecha(capsys):
    datos = _json(capsys, ["cuando", "--tipo", "turismo", "--matriculacion", "2020-05-10"])
    assert datos["tipo_vehiculo"] == "turismo"
    assert datos["fecha_matriculacion"] == "2020-05-10"
    assert datos["fecha_ultima_itv"] is None
    assert datos["estado"] == "proxima_cita"
    assert datos["tramo"] == "bienal_4_10"
    assert date.fromisoformat(datos["fecha_proxima"])
    assert datos["fuente_url"].startswith("https://www.boe.es/")


def test_cuando_con_ultima_caducada_y_vigente(capsys):
    vigente = _json(
        capsys,
        [
            "cuando",
            "--tipo",
            "turismo",
            "--matriculacion",
            "2020-05-10",
            "--ultima",
            "2026-12-01",
        ],
    )
    assert vigente["fecha_proxima"] == "2028-12-01"
    assert vigente["estado"] == "proxima_cita"
    assert vigente["tramo"] == "bienal_4_10"

    caducada = _json(
        capsys,
        [
            "cuando",
            "--tipo",
            "turismo",
            "--matriculacion",
            "2020-05-10",
            "--ultima",
            "2023-01-01",
        ],
    )
    assert caducada["fecha_proxima"] == "2025-01-01"
    assert caducada["estado"] == "caducada"


def test_cuando_acepta_alias_de_tipo_moto(capsys):
    datos = _json(capsys, ["cuando", "--tipo", "moto", "--matriculacion", "2018-03-01"])
    assert datos["tipo_vehiculo"] == "motocicleta"


@pytest.mark.parametrize(
    ("tipo", "matriculacion"),
    [
        ("caravana", "2019-04-10"),
        ("remolque", "2019-04-10"),
        ("agricola", "2010-04-10"),
        ("alquiler", "2019-04-10"),
    ],
)
def test_cuando_tipos_nuevos_json_y_table(capsys, tipo, matriculacion):
    datos = _json(capsys, ["cuando", "--tipo", tipo, "--matriculacion", matriculacion])
    assert datos["tipo_vehiculo"] == tipo
    assert date.fromisoformat(datos["fecha_proxima"])
    assert datos["referencia_normativa"].startswith("RD 920/2017, art. 6.1")

    codigo = main(
        ["cuando", "--tipo", tipo, "--matriculacion", matriculacion, "--table"]
    )
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "fecha_proxima" in salida
    assert tipo in salida


def test_cuando_tipo_desconocido_es_error_con_sugerencia(capsys):
    codigo, err = _error(capsys, ["cuando", "--tipo", "cohete", "--matriculacion", "2020-05-10"])
    assert codigo == 1
    assert "cohete" in err
    assert "turismo" in err
    assert "itv cuando" in err


def test_cuando_fecha_invalida_es_error_con_formato(capsys):
    codigo, err = _error(capsys, ["cuando", "--matriculacion", "10/05/2020"])
    assert codigo == 2
    assert "AAAA-MM-DD" in err


def test_segunda_inspeccion_devuelve_el_calculo(capsys):
    datos = _json(
        capsys,
        [
            "segunda-inspeccion",
            "--comunidad",
            "cataluna",
            "--resultado",
            "grave",
            "--fecha",
            "2027-03-10",
        ],
    )
    assert datos["comunidad"] == "cataluna"
    assert datos["resultado"] == "grave"
    assert datos["plazo_dias"] == 15
    assert datos["fecha_limite"] == "2027-03-25"
    assert datos["fuente_url"].startswith("https://www.boe.es/")


def test_segunda_inspeccion_cli_y_mcp_devuelven_lo_mismo(capsys):
    argv = [
        "segunda-inspeccion",
        "--comunidad",
        "Illes Balears",
        "--resultado",
        "muy_grave",
        "--fecha",
        "2027-03-10",
    ]
    datos_cli = _json(capsys, argv)
    datos_mcp = mcp_server.itv_segunda_inspeccion("Illes Balears", "muy_grave", "2027-03-10")

    assert datos_cli == datos_mcp
    assert datos_cli["comunidad"] == "illes-balears"
    assert datos_cli["plazo_dias"] == 7
    assert datos_cli["fecha_limite"] == "2027-03-17"
    assert datos_cli["prohibida_circulacion"] is True


def test_segunda_inspeccion_valida_resultado_y_fecha(capsys):
    codigo, error = _error(
        capsys,
        [
            "segunda-inspeccion",
            "--comunidad",
            "madrid",
            "--resultado",
            "leve",
            "--fecha",
            "2027-03-10",
        ],
    )
    assert codigo == 2
    assert "--resultado" in error

    codigo, error = _error(
        capsys,
        [
            "segunda-inspeccion",
            "--comunidad",
            "madrid",
            "--resultado",
            "grave",
            "--fecha",
            "10-03-2027",
        ],
    )
    assert codigo == 2
    assert "fecha inválida" in error


def test_estaciones_por_municipio_provincia_y_cp(capsys):
    por_municipio = _json(capsys, ["estaciones", "--municipio", "leganes", "--limit", "3"])
    assert por_municipio["consulta"] == "leganes"
    assert por_municipio["total"] == 3
    assert len(por_municipio["estaciones"]) == 3
    assert all(e["municipio"] == "Leganés" for e in por_municipio["estaciones"])
    assert por_municipio["fuente_url"].startswith("https://")

    por_provincia = _json(capsys, ["estaciones", "--provincia", "Valencia"])
    assert por_provincia["total"] == 10
    assert all(e["provincia"] == "Valencia" for e in por_provincia["estaciones"])

    por_cp = _json(capsys, ["estaciones", "--cp", "22080"])
    assert por_cp["total"] == 1
    assert por_cp["estaciones"][0]["codigo_postal"] == "22080"
    assert por_cp["estaciones"][0]["municipio"] == "Huesca"


def test_estaciones_comunidad_excluida_dice_no_incluida_con_motivo(capsys):
    codigo = main(["estaciones", "--comunidad", "Asturias"])
    salida = capsys.readouterr()
    assert codigo == 0
    assert "Asturias: no incluida (sin fuente oficial)" in salida.out

    datos = json.loads(salida.out)
    assert datos["estaciones"] == [] and datos["total"] == 0
    assert datos["no_incluida"]["comunidad"] == "Asturias"
    assert datos["no_incluida"]["motivo"] in salida.out
    assert datos["no_incluida"]["motivo"]
    assert datos["sugerencias"] == [] and datos["fuente_url"] is None


def test_estaciones_comunidad_incluida_devuelve_registros_con_su_fuente(capsys):
    datos = _json(capsys, ["estaciones", "--comunidad", "Galicia", "--limit", "5"])
    assert datos["total"] == 5 and len(datos["estaciones"]) == 5
    assert datos["no_incluida"] is None
    assert all(e["comunidad_autonoma"] == "Galicia" for e in datos["estaciones"])
    assert datos["fuente_url"].startswith("https://abertos.xunta.gal/")
    assert all(e["fuente_url"] == datos["fuente_url"] for e in datos["estaciones"])


def test_estaciones_provincia_excluida_tambien_dice_no_incluida(capsys):
    datos = _json(capsys, ["estaciones", "--provincia", "Asturias"])
    assert datos["estaciones"] == []
    assert datos["no_incluida"]["texto"].startswith("Asturias: no incluida (sin fuente oficial)")


def test_estaciones_sin_resultados_sugiere_municipio(capsys):
    codigo, err = _error(capsys, ["estaciones", "--municipio", "Madird"])
    assert codigo == 1
    assert "Madrid" in err
    assert "itv estaciones --municipio" in err


def test_estaciones_sin_filtros_es_error_con_uso(capsys):
    codigo, err = _error(capsys, ["estaciones"])
    assert codigo == 1
    assert "--municipio" in err
    assert "--provincia" in err


def test_estaciones_cp_sin_resultados_es_error_accionable(capsys):
    codigo, err = _error(capsys, ["estaciones", "--cp", "28001"])
    assert codigo == 1
    assert "28001" in err
    assert "itv estaciones --municipio Madrid" in err


def test_precios_es_alias_de_tarifas(capsys):
    codigo = main(["tarifas", "madrid"])
    assert codigo == 0
    desde_tarifas = capsys.readouterr().out
    assert main(["precios", "--provincia", "Madrid"]) == 0
    desde_precios = capsys.readouterr().out
    assert desde_precios == desde_tarifas
    datos = json.loads(desde_precios)
    assert datos["id"] == "madrid"
    assert datos["regimen"] == "liberalizada"
    assert "precio libre" in datos["precios"]["turismo_gasolina"]


def test_precios_con_tipo_devuelve_solo_ese_precio(capsys):
    datos = _json(
        capsys, ["precios", "--provincia", "Madrid", "--tipo", "turismo_diesel"]
    )
    assert datos["id"] == "madrid"
    assert datos["tipo"] == "turismo_diesel"
    assert datos["precio"] == datos["precios"]["turismo_diesel"]


def test_precios_tipo_desconocido_es_error_con_tipos_validos(capsys):
    codigo, err = _error(
        capsys, ["precios", "--provincia", "Madrid", "--tipo", "turismo_nuclear"]
    )
    assert codigo == 1
    assert "turismo_nuclear" in err
    assert "turismo_diesel" in err


def test_precios_comunidad_desconocida_es_error_con_disponibles(capsys):
    codigo, err = _error(capsys, ["precios", "--provincia", "Narnia"])
    assert codigo == 1
    assert "Narnia" in err
    assert "madrid" in err
    assert "itv precios --provincia" in err


def test_comparar_devuelve_vecinas_y_ahorro(capsys):
    datos = _json(capsys, ["comparar", "--provincia", "Segovia", "--tipo", "turismo_gasolina"])
    assert datos["provincia"] == "Segovia"
    assert datos["tipo_vehiculo"] == "turismo_gasolina"
    assert datos["precio_local"] == pytest.approx(37.71)
    assert [vecina["provincia"] for vecina in datos["vecinas"]] == ["Guadalajara"]
    assert {"provincia", "comunidad", "precio", "ahorro"} <= set(datos["vecinas"][0])
    assert datos["vecinas"][0]["ahorro"] == pytest.approx(6.2)
    assert datos["vecinas_mas_caras"] == []
    assert datos["estacion_cercana"] is None
    assert datos["estacion_provincia"]["provincia"] == "Guadalajara"
    assert "no incluyen el coste del desplazamiento" in datos["explicacion"]
    assert "no incluyen IVA/IGIC" in datos["explicacion"]
    assert datos["explicacion"]
    assert datos["fuente_url"].startswith("https://")


def test_comparar_guadalajara_no_muestra_mas_caras_como_baratas(capsys):
    datos = _json(
        capsys, ["comparar", "--provincia", "Guadalajara", "--tipo", "turismo_diesel"]
    )
    assert datos["vecinas"] == []
    assert datos["vecina_mas_barata"] is None
    assert datos["ahorro_estimado"] == 0.0
    assert "ya es la más barata de la zona" in datos["explicacion"]
    caras = {vecina["provincia"] for vecina in datos["vecinas_mas_caras"]}
    assert {"Segovia", "Soria", "Teruel"} <= caras
    assert all(vecina["precio"] > datos["precio_local"]
               for vecina in datos["vecinas_mas_caras"])
    assert all(vecina["estacion_cercana"] is None
               for vecina in datos["vecinas_mas_caras"])
    assert all(vecina["estacion_provincia"] is not None
               for vecina in datos["vecinas_mas_caras"])


def test_comparar_provincia_con_errata_sugiere_provincia(capsys):
    codigo, err = _error(
        capsys, ["comparar", "--provincia", "Madird", "--tipo", "turismo_gasolina"]
    )
    assert codigo == 1
    assert "Madrid" in err


def test_estado_devuelve_cobertura_y_fuentes(capsys):
    datos = _json(capsys, ["estado"])
    esperado = resumen()
    assert datos["total_estaciones"] == esperado["total_estaciones"]
    assert datos["comunidades_cubiertas"] == esperado["comunidades_cubiertas"]
    assert datos["fuentes"] == esperado["fuentes"]
    assert isinstance(datos["cobertura"], list) and datos["cobertura"]
    assert datos["fuente_url"].startswith("https://")


def test_mcp_pasa_transporte_y_puerto_al_servidor(capsys, monkeypatch):
    recibido = []

    def main_falso(argv=None):
        recibido.append(list(argv or []))
        return 0

    monkeypatch.setattr(mcp_server, "main", main_falso)
    assert main(["mcp"]) == 0
    assert main(["mcp", "--transport", "streamable-http", "--port", "9000"]) == 0
    assert recibido == [
        ["--transport", "stdio", "--port", "8765"],
        ["--transport", "streamable-http", "--port", "9000"],
    ]


def test_web_help_muestra_host_y_port_por_defecto(capsys):
    args = build_parser().parse_args(["web"])
    assert args.host == "127.0.0.1"
    assert args.port == 8080
    with pytest.raises(SystemExit) as exc:
        main(["web", "--help"])
    assert exc.value.code == 0
    ayuda = capsys.readouterr().out
    assert "--host" in ayuda and "127.0.0.1" in ayuda
    assert "--port" in ayuda and "8080" in ayuda


def test_web_arranca_servidor_e_imprime_url(capsys, monkeypatch):
    from itv_es import web

    creados = []

    class ServidorFalso:
        def __init__(self, host, puerto):
            self.server_address = (host, puerto)
            creados.append((host, puerto))

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    monkeypatch.setattr(web, "ServidorWeb", ServidorFalso)
    assert main(["web", "--port", "8099"]) == 0
    assert creados == [("127.0.0.1", 8099)]
    assert "http://127.0.0.1:8099/" in capsys.readouterr().out


def test_table_global_y_por_subcomando_muestran_tabla_legible(capsys):
    assert main(["--table", "estaciones", "--municipio", "Leganés", "--limit", "2"]) == 0
    tabla = capsys.readouterr().out
    assert "MUNICIPIO" in tabla and "PROVINCIA" in tabla
    assert "Leganés" in tabla  # UTF-8 sin escapar
    assert "es-md-" in tabla
    with pytest.raises(json.JSONDecodeError):
        json.loads(tabla)

    assert main(["cuando", "--matriculacion", "2020-05-10", "--table"]) == 0
    tabla_cuando = capsys.readouterr().out
    assert "fecha_proxima" in tabla_cuando
    assert "tramo" in tabla_cuando

    assert main(["--table", "comparar", "--provincia", "Segovia", "--tipo", "moto"]) == 0
    tabla_comparar = capsys.readouterr().out
    assert "vecinas (" in tabla_comparar
    assert "AHORRO" in tabla_comparar

    assert main(["--table", "comparar", "--provincia", "Guadalajara", "--tipo", "moto"]) == 0
    tabla_caras = capsys.readouterr().out
    assert "vecinas_mas_caras (" in tabla_caras
    assert "ya es la más barata de la zona" in tabla_caras

    assert main(["--table", "precios", "--provincia", "Madrid"]) == 0
    tabla_precios = capsys.readouterr().out
    assert "precios.turismo_gasolina" in tabla_precios
