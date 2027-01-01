"""Suite de QA integral: casos reales de España de extremo a extremo.

Cubre motor, CLI, protocolo MCP, visor web local y trazabilidad de fuentes sin
red externa: los datos salen del dataset empaquetado y los tests solo hablan con
procesos locales (MCP por stdio y visor HTTP en 127.0.0.1).
"""

from __future__ import annotations

import asyncio
import http.client
import json
import os
import sys
import threading
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from itv_es import mcp_server
from itv_es.cli import main
from itv_es.web.server import ServidorWeb

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "src" / "itv_es" / "data"


def _es_url(valor) -> bool:
    return isinstance(valor, str) and valor.startswith("https://")


# 1. Turismo particular gasolina: <4 años, 4-10 años y >10 años.
@pytest.mark.parametrize(
    ("matriculacion", "tramo", "estado", "fecha_proxima"),
    [
        ("2024-01-10", "exento_hasta_4", "exento", "2028-01-10"),
        ("2020-01-10", "bienal_4_10", "proxima_cita", "2028-01-10"),
        ("2012-01-10", "anual_mas_10", "proxima_cita", "2027-01-10"),
    ],
)
def test_qa_turismo_gasolina_tramos(matriculacion, tramo, estado, fecha_proxima):
    resultado = mcp_server.itv_cuando_toca("turismo", matriculacion)

    assert resultado["tipo_vehiculo"] == "turismo"
    assert resultado["tramo"] == tramo
    assert resultado["estado"] == estado
    assert resultado["fecha_proxima"] == fecha_proxima
    assert _es_url(resultado["fuente_url"])


# 2. Motocicleta y furgoneta ligera.
def test_qa_motocicleta_y_furgoneta():
    moto = mcp_server.itv_cuando_toca("motocicleta", "2021-03-01")
    furgoneta = mcp_server.itv_cuando_toca("furgoneta", "2016-03-01")

    assert moto["tramo"] == "bienal_mas_4"
    assert moto["fecha_proxima"].endswith("-03-01")
    assert furgoneta["tramo"] == "semestral_mas_10"
    assert _es_url(moto["fuente_url"]) and _es_url(furgoneta["fuente_url"])


# 3. Comparativa Madrid frente a Guadalajara, Toledo y Segovia.
def test_qa_comparativa_madrid_vecinas():
    madrid = mcp_server.itv_comparar_precios("turismo_gasolina", provincia="Madrid")

    assert madrid["provincia"] == "Madrid"
    assert madrid["comunidad"] == "Comunidad de Madrid"
    assert madrid["precio_local"] is None
    assert "precio libre" in madrid["explicacion"]
    vecinas = {v["provincia"]: v["precio"] for v in madrid["vecinas"]}
    assert {"Guadalajara", "Toledo", "Segovia"} <= set(vecinas)
    assert vecinas["Guadalajara"] == vecinas["Toledo"] == 31.51
    assert vecinas["Segovia"] == 37.71

    segovia = mcp_server.itv_comparar_precios("turismo_gasolina", provincia="Segovia")
    assert segovia["precio_local"] == 37.71
    assert segovia["vecina_mas_barata"]["provincia"] == "Guadalajara"
    assert segovia["ahorro_estimado"] == 6.2


# 4. Tarifas reguladas en Andalucía, Cataluña, País Vasco, Galicia y Baleares.
@pytest.mark.parametrize(
    ("comunidad", "plazo_dias"),
    [
        ("Andalucía", 60),
        ("Cataluña", 15),
        ("País Vasco", 30),
        ("Galicia", 60),
        ("Illes Balears", 7),
    ],
)
def test_qa_tarifas_reguladas_cinco_comunidades(comunidad, plazo_dias):
    resultado = mcp_server.itv_reglas_comunidad(comunidad)

    assert resultado["regimen"] == "regulada"
    assert resultado["aviso"] is None
    assert resultado["precios"]["turismo_gasolina"] > 0
    assert resultado["tasa_dgt"] > 0
    assert _es_url(resultado["fuente_url"])


# 5. Búsqueda de estaciones por código postal y municipio con tildes y erratas.
def test_qa_estaciones_por_cp_municipio_tildes_y_erratas():
    por_cp = mcp_server.itv_estaciones_cerca(codigo_postal="45600")
    assert por_cp["estaciones"]
    assert all(e["codigo_postal"] == "45600" for e in por_cp["estaciones"])

    con_tilde = mcp_server.itv_estaciones_cerca(municipio="Sabiñánigo")
    sin_tilde = mcp_server.itv_estaciones_cerca(municipio="Sabinanigo")
    assert con_tilde["total"] == sin_tilde["total"] > 0
    assert all(e["municipio"] == "Sabiñánigo" for e in con_tilde["estaciones"])

    errata = mcp_server.itv_estaciones_cerca(municipio="Guadalajra")
    assert errata["estaciones"] == []
    assert errata["sugerencias"][:1] == ["Guadalajara"]


# 6. Reglas de segunda inspección en al menos 3 comunidades.
def test_qa_segunda_inspeccion_tres_comunidades():
    cataluna = mcp_server.itv_reglas_comunidad("Cataluña")["segunda_inspeccion"]
    andalucia = mcp_server.itv_reglas_comunidad("Andalucía")["segunda_inspeccion"]
    madrid = mcp_server.itv_reglas_comunidad("Madrid")["segunda_inspeccion"]

    assert cataluna == {"plazo_dias": 15, "coste": "gratuita"}
    assert andalucia == {"plazo_dias": 60, "coste": "gratuita"}
    assert madrid["plazo_dias"] == 15
    assert madrid["coste"] == "tarifa_reducida"


# 7. Flujo completo de servidor MCP: list_tools + las 5 herramientas reales.
def _conectar_stdio_mcp():
    entorno = {**os.environ, "PYTHONPATH": str(RAIZ / "src")}
    parametros = StdioServerParameters(
        command=sys.executable,
        args=["-m", "itv_es.mcp_server"],
        env=entorno,
        cwd=RAIZ,
    )

    async def ejecutar():
        async with (
            stdio_client(parametros) as (lectura, escritura),
            ClientSession(lectura, escritura) as session,
        ):
            await session.initialize()
            nombres = {t.name for t in (await session.list_tools()).tools}
            respuestas = {}
            for nombre, argumentos in {
                "itv_cuando_toca": {
                    "tipo_vehiculo": "turismo",
                    "fecha_matriculacion": "2020-01-10",
                },
                "itv_segunda_inspeccion": {
                    "comunidad": "Cataluña",
                    "resultado": "grave",
                    "fecha_primera_inspeccion": "2027-03-10",
                },
                "itv_estaciones_cerca": {"codigo_postal": "45600"},
                "itv_comparar_precios": {
                    "tipo_vehiculo": "turismo_gasolina",
                    "provincia": "Segovia",
                },
                "itv_reglas_comunidad": {"comunidad": "Cataluña"},
                "itv_estado_datos": {},
            }.items():
                resultado = await session.call_tool(nombre, argumentos)
                assert not resultado.is_error, nombre
                respuestas[nombre] = resultado.structured_content
            return nombres, respuestas

    return asyncio.run(asyncio.wait_for(ejecutar(), timeout=60))


def test_qa_mcp_list_tools_y_seis_herramientas():
    nombres, respuestas = _conectar_stdio_mcp()

    assert nombres == {
        "itv_cuando_toca",
        "itv_segunda_inspeccion",
        "itv_estaciones_cerca",
        "itv_comparar_precios",
        "itv_reglas_comunidad",
        "itv_estado_datos",
    }
    assert respuestas["itv_cuando_toca"]["fecha_proxima"] == "2028-01-10"
    assert respuestas["itv_segunda_inspeccion"]["fecha_limite"] == "2027-03-25"
    assert respuestas["itv_estaciones_cerca"]["estaciones"]
    assert respuestas["itv_comparar_precios"]["precio_local"] == 37.71
    assert respuestas["itv_reglas_comunidad"]["segunda_inspeccion"]["plazo_dias"] == 15
    assert respuestas["itv_estado_datos"]["total_estaciones"] > 0
    for datos in respuestas.values():
        assert _es_url(datos["fuente_url"])


# 8. Flujo completo de CLI (--json y --table) y códigos de error.
def test_qa_cli_json_table_y_codigos_de_error(capsys):
    assert main(["tarifas", "andalucia"]) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["regimen"] == "regulada"
    assert _es_url(datos["fuente_url"])

    assert main(["estaciones", "--municipio", "Toledo", "--limit", "2", "--table"]) == 0
    tabla = capsys.readouterr().out
    assert "MUNICIPIO" in tabla and "CODIGO_POSTAL" in tabla
    assert "Toledo" in tabla and "{" not in tabla

    assert main(["tarifas", "Narnia"]) == 1
    error = capsys.readouterr()
    assert error.out == ""
    assert "comunidad desconocida" in error.err

    with pytest.raises(SystemExit) as excinfo:
        main(["cuando", "--matriculacion", "10-05-2020"])
    assert excinfo.value.code == 2
    assert "fecha inválida" in capsys.readouterr().err


# 9. HTTP y accesibilidad básica del visor local `itv web`.
def test_qa_web_http_y_accesibilidad():
    httpd = ServidorWeb("127.0.0.1", 0)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    puerto = httpd.server_address[1]
    try:
        conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        conexion.request("GET", "/")
        respuesta = conexion.getresponse()
        estado, tipo = respuesta.status, respuesta.getheader("Content-Type")
        html = respuesta.read().decode("utf-8")
        conexion.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        hilo.join(timeout=5)

    assert estado == 200
    assert tipo == "text/html; charset=utf-8"
    assert '<html lang="es">' in html
    assert "<header>" in html and "<main>" in html
    assert '<label for="matricula">' in html
    assert '<label for="fecha-matriculacion">' in html
    assert 'aria-label="Cambiar tema claro u oscuro"' in html
    assert 'role="status"' in html


# 10. Segunda inspección de extremo a extremo: CLI -> JSON publicado -> HTML.
def test_qa_e2e_segunda_inspeccion_cli_json_y_pagina(capsys):
    assert (
        main(
            [
                "segunda-inspeccion",
                "--comunidad",
                "Illes Balears",
                "--resultado",
                "grave",
                "--fecha",
                "2027-03-10",
            ]
        )
        == 0
    )
    publicado = json.loads(capsys.readouterr().out)
    assert publicado["comunidad"] == "illes-balears"
    assert publicado["resultado"] == "grave"
    assert publicado["plazo_dias"] == 7
    assert publicado["fecha_limite"] == "2027-03-17"
    assert _es_url(publicado["fuente_url"])

    httpd = ServidorWeb("127.0.0.1", 0)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    puerto = httpd.server_address[1]
    try:
        conexion = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        conexion.request("GET", "/")
        respuesta = conexion.getresponse()
        html = respuesta.read().decode("utf-8")
        conexion.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        hilo.join(timeout=5)

    assert "Reglas de segunda inspección por comunidad" in html
    assert "<td>Illes Balears</td><td>7</td><td>7</td>" in html
    assert f"<td>{publicado['plazo_dias']}</td>" in html


# 11. Trazabilidad: ninguna respuesta de precio o estación sale sin fuente_url.
def test_qa_trazabilidad_fuente_url():
    estaciones = json.loads((DATOS / "estaciones.json").read_text(encoding="utf-8"))
    assert estaciones
    assert all(_es_url(e["fuente_url"]) for e in estaciones)

    tarifas = json.loads((DATOS / "tarifas.json").read_text(encoding="utf-8"))["tarifas"]
    for entrada in tarifas:
        reglas = mcp_server.itv_reglas_comunidad(entrada["id"])
        assert _es_url(reglas["fuente_url"]), entrada["id"]

    for consulta in ("Toledo", "45600", "Segovia"):
        busqueda = mcp_server.itv_estaciones_cerca(
            codigo_postal=consulta if consulta.isdigit() else None,
            municipio=None,
            provincia=consulta if not consulta.isdigit() else None,
            limite=50,
        )
        assert _es_url(busqueda["fuente_url"])
        assert all(_es_url(e["fuente_url"]) for e in busqueda["estaciones"])

    comparativa = mcp_server.itv_comparar_precios("turismo_gasolina", provincia="Toledo")
    assert _es_url(comparativa["fuente_url"])
    assert _es_url(comparativa["procedencia"]["local"]["fuente_url"])
    assert _es_url(comparativa["procedencia"]["vecina_mas_barata"]["fuente_url"])
    assert comparativa["estacion_cercana"] is None
    assert _es_url(comparativa["estacion_provincia"]["fuente_url"])
