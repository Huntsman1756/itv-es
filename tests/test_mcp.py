"""Tests del servidor MCP: esquemas, llamadas directas y protocolo MCP real."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from itv_es.core.caducidad import proxima_itv
from itv_es.data.tarifas import TIPOS_VEHICULO, cargar_tarifas
from itv_es.mcp_server import (
    build_parser,
    itv_comparar_precios,
    itv_cuando_toca,
    itv_estaciones_cerca,
    itv_estado_datos,
    itv_reglas_comunidad,
    itv_segunda_inspeccion,
    main,
    server,
)

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "src" / "itv_es" / "data"
CASO_E2E = json.loads(
    (RAIZ / "tests" / "fixtures" / "e2e_core" / "caso.json").read_text(encoding="utf-8")
)
ENTORNO_SUBPROCESO = {**os.environ, "PYTHONPATH": str(RAIZ / "src")}
PARAMETROS_ESPERADOS = {
    "itv_cuando_toca": {"tipo_vehiculo", "fecha_matriculacion", "fecha_ultima_itv"},
    "itv_segunda_inspeccion": {"comunidad", "resultado", "fecha_primera_inspeccion"},
    "itv_estaciones_cerca": {
        "codigo_postal",
        "municipio",
        "provincia",
        "comunidad",
        "lat",
        "lon",
        "limite",
    },
    "itv_comparar_precios": {"tipo_vehiculo", "provincia", "codigo_postal", "incluir_vecinas"},
    "itv_reglas_comunidad": {"comunidad"},
    "itv_estado_datos": set(),
}


def _es_url(valor):
    return isinstance(valor, str) and valor.startswith("https://")


def _descripcion_en_espanol(descripcion):
    """Verifica que la descripción de una herramienta esté en español."""
    if not descripcion or len(descripcion) <= 20:
        return False
    if " de " not in descripcion:
        return False
    return any(
        marca in descripcion for marca in (" la ", " el ", " del ", " ITV", "datos")
    )


def test_list_tools_expone_las_seis_herramientas_con_esquema_tipado():
    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}

    assert set(tools) == set(PARAMETROS_ESPERADOS)
    for nombre, parametros in PARAMETROS_ESPERADOS.items():
        tool = tools[nombre]
        assert _descripcion_en_espanol(tool.description), nombre
        propiedades = tool.input_schema["properties"]
        assert parametros <= set(propiedades), nombre
        for esquema in propiedades.values():
            assert "type" in esquema or "anyOf" in esquema
        if nombre == "itv_comparar_precios":
            assert propiedades["incluir_vecinas"]["type"] == "boolean"
        if nombre == "itv_estaciones_cerca":
            assert propiedades["limite"]["type"] == "integer"


def test_cuando_toca_matriculacion_conocida():
    resultado = itv_cuando_toca("turismo", "2021-06-10")
    esperado = proxima_itv(date(2021, 6, 10), "turismo")

    assert resultado["fecha_proxima"] == esperado.fecha_proxima.isoformat()
    assert resultado["estado"] == esperado.estado == "proxima_cita"
    assert resultado["tramo"] == "bienal_4_10"
    assert _es_url(resultado["fuente_url"])


def test_cuando_toca_remolque_devuelve_fecha_valida():
    resultado = itv_cuando_toca("remolque", "2020-01-10")

    assert resultado["tipo_vehiculo"] == "remolque"
    assert resultado["estado"] == "proxima_cita"
    assert resultado["tramo"] == "anual_hasta_10"
    fecha = date.fromisoformat(resultado["fecha_proxima"])
    assert fecha > date(2020, 1, 10)
    assert resultado["referencia_normativa"].startswith("RD 920/2017, art. 6.1")
    assert _es_url(resultado["fuente_url"])


def test_cuando_toca_turismo_y_moto_conservan_su_salida():
    turismo = itv_cuando_toca("turismo", "2020-05-10")
    moto = itv_cuando_toca("moto", "2018-03-01")

    assert turismo["tipo_vehiculo"] == "turismo"
    assert turismo["tramo"] == "bienal_4_10"
    assert moto["tipo_vehiculo"] == "motocicleta"
    assert moto["tramo"] == "bienal_mas_4"
    for datos in (turismo, moto):
        assert datos["referencia_normativa"].startswith("RD 920/2017, art. 6.1")
        assert _es_url(datos["fuente_url"])


def test_cuando_toca_con_ultima_itv_vencida():
    resultado = itv_cuando_toca("turismo", "2000-01-01", "2020-01-01")

    assert resultado["estado"] == "caducada"
    assert resultado["fecha_proxima"] == "2021-01-01"
    assert resultado["tramo"] == "anual_mas_10"
    assert _es_url(resultado["fuente_url"])


def test_segunda_inspeccion_por_comunidad():
    cataluna = itv_segunda_inspeccion("Cataluña", "grave", "2027-03-10")
    madrid = itv_segunda_inspeccion("madrid", "muy_grave", "2027-03-10")
    generico = itv_segunda_inspeccion("Narnia", "grave", "2027-03-10")

    assert cataluna["comunidad"] == "cataluna"
    assert cataluna["plazo_dias"] == 15
    assert cataluna["fecha_limite"] == "2027-03-25"
    assert cataluna["prohibida_circulacion"] is False
    assert _es_url(cataluna["fuente_url"])
    assert madrid["plazo_dias"] == 15 and madrid["prohibida_circulacion"] is True
    assert generico["comunidad"] is None and generico["plazo_dias"] == 60
    with pytest.raises(ValueError, match="resultado"):
        itv_segunda_inspeccion("madrid", "leve", "2027-03-10")


def test_segunda_inspeccion_mcp_y_cli_devuelven_lo_mismo(capsys):
    from itv_es.cli import main as cli_main

    assert (
        cli_main(
            [
                "segunda-inspeccion",
                "--comunidad",
                "pais-vasco",
                "--resultado",
                "grave",
                "--fecha",
                "2027-03-10",
            ]
        )
        == 0
    )
    datos_cli = json.loads(capsys.readouterr().out)
    datos_mcp = itv_segunda_inspeccion("pais-vasco", "grave", "2027-03-10")

    assert datos_cli == datos_mcp
    assert datos_cli["plazo_dias"] == 30
    assert datos_cli["fecha_limite"] == "2027-04-09"


def test_estaciones_cerca_por_codigo_postal_conocido():
    resultado = itv_estaciones_cerca(codigo_postal="45600", provincia="Toledo")

    assert resultado["estaciones"]
    assert all(e["codigo_postal"] == "45600" for e in resultado["estaciones"])
    assert all(e["municipio"] == "Talavera de la Reina" for e in resultado["estaciones"])
    assert all(_es_url(e["fuente_url"]) for e in resultado["estaciones"])
    assert _es_url(resultado["fuente_url"])


def test_estaciones_cerca_comunidad_excluida_devuelve_motivo():
    cobertura = json.loads((DATOS / "cobertura.json").read_text(encoding="utf-8"))
    motivos = {e["comunidad"]: e["motivo"] for e in cobertura if not e["incluida"]}
    for comunidad, motivo in motivos.items():
        resultado = itv_estaciones_cerca(comunidad=comunidad, limite=5)
        assert resultado["estaciones"] == [] and resultado["total"] == 0
        assert resultado["sugerencias"] == []
        assert resultado["no_incluida"]["comunidad"] == comunidad
        assert resultado["no_incluida"]["motivo"] == motivo
        assert resultado["no_incluida"]["texto"] == (
            f"{comunidad}: no incluida (sin fuente oficial). {motivo}"
        )


def test_estaciones_cerca_comunidad_incluida_no_marca_no_incluida():
    resultado = itv_estaciones_cerca(comunidad="País Vasco", limite=5)
    assert resultado["no_incluida"]["motivo"] == (
        "Sin listado oficial reutilizable: la página autonómica de ITV no declara "
        "condiciones de reutilización"
    )
    incluida = itv_estaciones_cerca(comunidad="Cataluña", limite=3)
    assert incluida["no_incluida"] is None
    assert incluida["total"] == 3
    assert all(e["comunidad_autonoma"] == "Cataluña" for e in incluida["estaciones"])
    assert _es_url(incluida["fuente_url"])


def test_estaciones_cerca_por_coordenadas():
    resultado = itv_estaciones_cerca(lat=43.490683, lon=-8.1964, limite=1)

    assert resultado["total"] == 1
    estacion = resultado["estaciones"][0]
    assert estacion["id"] == "es-ga-itv-ferrol"
    assert estacion["distancia_km"] == 0.0
    assert resultado["fuente_url"] == estacion["fuente_url"]


def test_comparar_precios_provincia_con_tarifas():
    tarifas = {t["id"]: t for t in cargar_tarifas()["tarifas"]}
    resultado = itv_comparar_precios("turismo_gasolina", provincia="Huesca")

    assert resultado["provincia"] == "Huesca"
    assert resultado["comunidad"] == "Aragón"
    assert resultado["precio_local"] == tarifas["aragon"]["precios"]["turismo_gasolina"]
    assert resultado["vecinas"]
    assert resultado["vecina_mas_barata"] is not None
    assert resultado["aviso"] is None
    assert _es_url(resultado["fuente_url"])
    assert resultado["fuente_url"] == tarifas["aragon"]["fuente_url"]


def test_comparar_precios_guadalajara_y_segovia():
    guadalajara = itv_comparar_precios("turismo_diesel", provincia="Guadalajara")
    assert guadalajara["vecinas"] == []
    assert guadalajara["vecina_mas_barata"] is None
    assert guadalajara["ahorro_estimado"] == 0.0
    assert "ya es la más barata de la zona" in guadalajara["explicacion"]
    assert all(vecina["precio"] > guadalajara["precio_local"]
               for vecina in guadalajara["vecinas_mas_caras"])
    assert all(vecina["estacion_cercana"] is None
               for vecina in guadalajara["vecinas_mas_caras"])
    assert all(vecina["estacion_provincia"] is not None
               for vecina in guadalajara["vecinas_mas_caras"])
    assert "no incluyen el coste del desplazamiento" in guadalajara["explicacion"]
    assert "no incluyen IVA/IGIC" in guadalajara["explicacion"]

    segovia = itv_comparar_precios("turismo_gasolina", provincia="Segovia")
    assert [vecina["provincia"] for vecina in segovia["vecinas"]] == ["Guadalajara"]
    assert segovia["vecina_mas_barata"]["provincia"] == "Guadalajara"
    assert segovia["ahorro_estimado"] == 6.2
    assert segovia["estacion_cercana"] is None
    assert segovia["estacion_provincia"]["provincia"] == "Guadalajara"


def test_comparar_precios_sin_vecinas():
    resultado = itv_comparar_precios(
        "turismo_gasolina", provincia="Huesca", incluir_vecinas=False
    )

    assert resultado["vecinas"] == []
    assert resultado["vecinas_mas_caras"] == []
    assert resultado["vecina_mas_barata"] is None
    assert resultado["estacion_cercana"] is None
    assert resultado["estacion_provincia"] is None
    assert resultado["ahorro_estimado"] is None
    assert "incluir_vecinas=false" in resultado["explicacion"]


def test_comparar_precios_comunidad_liberalizada_incluye_aviso():
    resultado = itv_comparar_precios("turismo_gasolina", codigo_postal="28001")

    assert resultado["comunidad"] == "Comunidad de Madrid"
    assert resultado["precio_local"] is None
    assert resultado["ahorro_estimado"] is None
    assert "libre" in resultado["aviso"]
    assert "precio libre" in resultado["explicacion"]
    assert _es_url(resultado["fuente_url"])


def test_reglas_comunidad_regulada():
    resultado = itv_reglas_comunidad("Andalucía")
    tarifas = {t["id"]: t for t in cargar_tarifas()["tarifas"]}
    entrada = tarifas["andalucia"]

    assert resultado["regimen"] == "regulada"
    assert resultado["precios"] == entrada["precios"]
    assert set(resultado["precios"]) == set(TIPOS_VEHICULO)
    assert resultado["tasa_dgt"] == entrada["tasa_dgt"] == 4.18
    assert resultado["segunda_inspeccion"] == entrada["segunda_inspeccion"]
    assert resultado["aviso"] is None
    assert _es_url(resultado["fuente_url"])


def test_reglas_comunidad_liberalizada_incluye_aviso():
    resultado = itv_reglas_comunidad("Madrid")

    assert resultado["regimen"] == "liberalizada"
    assert resultado["aviso"] == resultado["aviso_estacion"]
    assert "libre" in resultado["aviso"]
    assert _es_url(resultado["fuente_url"])


def test_estado_datos():
    estaciones = json.loads((DATOS / "estaciones.json").read_text(encoding="utf-8"))
    resultado = itv_estado_datos()

    assert resultado["total_estaciones"] == len(estaciones)
    assert resultado["comunidades_cubiertas"]
    assert resultado["fechas_actualizacion"]
    assert resultado["fuentes"]
    assert isinstance(resultado["cobertura"], list)
    assert _es_url(resultado["fuente_url"])


def test_herramienta_desconocida_falla_con_error_claro():
    with pytest.raises(ValueError, match="Comunidad desconocida"):
        itv_reglas_comunidad("Narnia")
    with pytest.raises(ValueError, match="codigo_postal"):
        itv_estaciones_cerca()


def test_cli_por_defecto_stdio():
    args = build_parser().parse_args([])

    assert args.transport == "stdio"
    assert args.host == "127.0.0.1"
    assert args.port == 8765


def test_cli_rechaza_transporte_invalido(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--transport", "ws"])

    assert excinfo.value.code == 2
    assert "invalid choice: 'ws'" in capsys.readouterr().err


@pytest.mark.parametrize("puerto", ["0", "65536", "abc"])
def test_cli_rechaza_puerto_fuera_de_rango(capsys, puerto):
    with pytest.raises(SystemExit) as excinfo:
        main(["--transport", "streamable-http", "--port", puerto])

    assert excinfo.value.code == 2
    assert "puerto" in capsys.readouterr().err


async def _payload(session, nombre, argumentos):
    resultado = await session.call_tool(nombre, argumentos)
    assert not resultado.is_error
    datos = resultado.structured_content
    assert isinstance(datos, dict), nombre
    return datos


async def _verificar_protocolo(session):
    """list_tools tipado y llamada real a las 6 herramientas por protocolo."""
    await session.initialize()
    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    assert set(tools) == set(PARAMETROS_ESPERADOS)
    for nombre, parametros in PARAMETROS_ESPERADOS.items():
        tool = tools[nombre]
        assert _descripcion_en_espanol(tool.description), nombre
        propiedades = tool.input_schema["properties"]
        assert parametros <= set(propiedades), nombre
        for esquema in propiedades.values():
            assert "type" in esquema or "anyOf" in esquema

    cuando_toca = await _payload(
        session,
        "itv_cuando_toca",
        {
            "tipo_vehiculo": "turismo",
            "fecha_matriculacion": "2018-05-10",
            "fecha_ultima_itv": "2025-05-10",
        },
    )
    assert cuando_toca["tramo"] == "bienal_4_10"
    assert _es_url(cuando_toca["fuente_url"])

    segunda = await _payload(
        session,
        "itv_segunda_inspeccion",
        {
            "comunidad": "Cataluña",
            "resultado": "grave",
            "fecha_primera_inspeccion": "2027-03-10",
        },
    )
    assert segunda["plazo_dias"] == 15
    assert segunda["fecha_limite"] == "2027-03-25"

    estaciones = await _payload(
        session, "itv_estaciones_cerca", {"codigo_postal": "45600", "limite": 3}
    )
    assert estaciones["estaciones"]
    assert all(e["codigo_postal"] == "45600" for e in estaciones["estaciones"])
    assert _es_url(estaciones["fuente_url"])

    liberalizada = await _payload(
        session,
        "itv_comparar_precios",
        {"tipo_vehiculo": "turismo_gasolina", "codigo_postal": "28001"},
    )
    assert "libre" in liberalizada["aviso"]
    assert _es_url(liberalizada["fuente_url"])

    reglas = await _payload(session, "itv_reglas_comunidad", {"comunidad": "Madrid"})
    assert reglas["regimen"] == "liberalizada"
    assert "libre" in reglas["aviso"]
    assert _es_url(reglas["fuente_url"])

    estado = await _payload(session, "itv_estado_datos", {})
    assert estado["total_estaciones"] > 0
    assert estado["fechas_actualizacion"]
    assert _es_url(estado["fuente_url"])
    return cuando_toca


async def _conectar_stdio():
    parametros = StdioServerParameters(
        command=sys.executable,
        args=["-m", "itv_es.mcp_server"],
        env=ENTORNO_SUBPROCESO,
        cwd=RAIZ,
    )
    async with (
        stdio_client(parametros) as (lectura, escritura),
        ClientSession(lectura, escritura) as session,
    ):
        return await _verificar_protocolo(session)


def test_protocolo_stdio_herramientas_reales():
    async def ejecutar():
        async with asyncio.timeout(60):
            return await _conectar_stdio()

    cuando_toca = asyncio.run(ejecutar())
    assert cuando_toca["fuente_url"] == "https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841"


def _puerto_libre():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def _esperar_escucha(proc, puerto):
    limite = time.monotonic() + 30
    while time.monotonic() < limite:
        if proc.poll() is not None:
            raise AssertionError(
                f"el servidor HTTP terminó antes de escuchar: {proc.stderr.read().decode()}"
            )
        try:
            with socket.create_connection(("127.0.0.1", puerto), timeout=0.5):
                return
        except OSError:
            await asyncio.sleep(0.2)
    raise AssertionError(f"el servidor no escuchó en el puerto {puerto} a tiempo")


def _lanzar_servidor_http(puerto):
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "itv_es.mcp_server",
            "--transport",
            "streamable-http",
            "--host",
            "127.0.0.1",
            "--port",
            str(puerto),
        ],
        env=ENTORNO_SUBPROCESO,
        cwd=RAIZ,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


async def _conectar_http():
    puerto = _puerto_libre()
    proc = await asyncio.to_thread(_lanzar_servidor_http, puerto)
    try:
        await _esperar_escucha(proc, puerto)
        url = f"http://127.0.0.1:{puerto}/mcp"
        async with (
            streamable_http_client(url) as (lectura, escritura),
            ClientSession(lectura, escritura) as session,
        ):
            return await _verificar_protocolo(session)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
        if proc.stderr:
            proc.stderr.close()


def test_protocolo_http_list_tools_y_llamada_real():
    async def ejecutar():
        async with asyncio.timeout(90):
            return await _conectar_http()

    cuando_toca = asyncio.run(ejecutar())
    esperado = CASO_E2E["esperado"]
    assert cuando_toca["fecha_proxima"] == esperado["fecha_proxima"]
    assert cuando_toca["tramo"] == esperado["tramo"]
