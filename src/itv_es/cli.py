"""Interfaz de línea de comandos JSON-first para itv-es."""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from itv_es import __version__
from itv_es.core.cita_previa import (
    CACHE_DIAS_POR_DEFECTO,
    ESPERA_POR_DEFECTO,
    VerificadorCitaPrevia,
)
from itv_es.core.segunda_inspeccion import RESULTADOS
from itv_es.data.estaciones import (
    DIRECTORIO_DATOS,
    EstacionInvalidaError,
    construir_cobertura,
    escribir_dataset,
    recolectar_desde_manifiesto,
    serializar_dataset,
    validar_dataset,
    validar_ficheros,
)
from itv_es.data.frescura import (
    UMBRAL_DIAS_POR_DEFECTO,
    FrescuraInvalidaError,
    cargar_frescura,
)
from itv_es.data.geocodificacion import geocodificar_estaciones
from itv_es.data.tarifas import TarifaInvalidaError, cargar_tarifas


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return " ".join(sin_tildes.lower().split())


def _servidor_mcp():
    """Importa el servidor MCP solo cuando el subcomando lo necesita.

    ``mcp_server`` importa helpers de este módulo, así que la importación se
    hace dentro de la función para evitar el ciclo al cargar la CLI.
    """
    from itv_es import mcp_server

    return mcp_server


def _error(mensaje: str, codigo: int = 1) -> int:
    print(f"Error: {mensaje}", file=sys.stderr)
    return codigo


def _valor_celda(valor: Any) -> str:
    if valor is None:
        return "-"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, (str, int, float)):
        return str(valor)
    return json.dumps(valor, ensure_ascii=False)


def _tabla_texto(filas: list[dict[str, Any]], columnas: Sequence[str] | None = None) -> str:
    if not filas:
        return "(sin resultados)"
    columnas = list(columnas or filas[0].keys())
    celdas = [[_valor_celda(fila.get(columna)) for columna in columnas] for fila in filas]
    anchos = [
        max(len(columna), *(len(fila[i]) for fila in celdas))
        for i, columna in enumerate(columnas)
    ]
    cabecera = "  ".join(columna.upper().ljust(anchos[i]) for i, columna in enumerate(columnas))
    separador = "  ".join("-" * ancho for ancho in anchos)
    cuerpo = [
        "  ".join(valor.ljust(anchos[i]) for i, valor in enumerate(fila)) for fila in celdas
    ]
    return "\n".join([cabecera.rstrip(), separador, *cuerpo])


def _pares(clave: str, valor: Any) -> list[str]:
    if isinstance(valor, dict):
        lineas: list[str] = []
        for subclave, subvalor in valor.items():
            lineas.extend(_pares(f"{clave}.{subclave}", subvalor))
        return lineas
    return [f"{clave}: {_valor_celda(valor)}"]


def _formato_tabla(datos: Any, columnas: Sequence[str] | None = None) -> str:
    if isinstance(datos, list):
        return _tabla_texto(datos, columnas)
    if not isinstance(datos, dict):
        return _valor_celda(datos)
    lineas: list[str] = []
    bloques: list[str] = []
    for clave, valor in datos.items():
        if isinstance(valor, list) and valor and isinstance(valor[0], dict):
            bloques.append(f"{clave} ({len(valor)}):\n" + _tabla_texto(valor, columnas))
        else:
            lineas.extend(_pares(clave, valor))
    if lineas:
        bloques.insert(0, "\n".join(lineas))
    return "\n\n".join(bloques)


def _imprimir(datos: Any, args: argparse.Namespace, columnas: Sequence[str] | None = None) -> None:
    if getattr(args, "table", False):
        print(_formato_tabla(datos, columnas))
        return
    print(json.dumps(datos, ensure_ascii=False, indent=2))


_COLUMNAS_ESTACIONES = ("id", "nombre", "municipio", "provincia", "codigo_postal", "telefono")
_COLUMNAS_VECINAS = ("provincia", "comunidad", "precio", "ahorro")


def _buscar_tarifa(tarifas: list[dict], comunidad: str) -> dict | None:
    buscado = _normalizar(comunidad)
    slug = buscado.replace(" ", "-")
    for entrada in tarifas:
        claves = {
            _normalizar(entrada.get("id", "")),
            _normalizar(entrada.get("nombre", "")),
            _normalizar(entrada.get("nombre", "")).replace(" ", "-"),
        }
        if buscado in claves or slug in claves:
            return entrada
    return None


def _cmd_tarifas(args: argparse.Namespace) -> int:
    try:
        tarifas = cargar_tarifas(args.datos)["tarifas"]
    except TarifaInvalidaError as exc:
        return _error(str(exc), 2)
    comunidad = getattr(args, "comunidad", None) or getattr(args, "provincia", None)
    entrada = _buscar_tarifa(tarifas, comunidad)
    if entrada is None:
        disponibles = ", ".join(t["id"] for t in tarifas)
        return _error(
            f"comunidad desconocida: {comunidad!r}; probá con una de: {disponibles} "
            f"(p. ej. itv precios --provincia {tarifas[0]['id']})."
        )
    if getattr(args, "tipo", None):
        precios = entrada.get("precios", {})
        if args.tipo not in precios:
            return _error(
                f"tipo de vehículo desconocido: {args.tipo!r}; "
                f"usa uno de: {', '.join(precios)}."
            )
        entrada = {**entrada, "tipo": args.tipo, "precio": precios[args.tipo]}
    _imprimir(entrada, args)
    return 0


def _cmd_informe_frescura(args: argparse.Namespace) -> int:
    try:
        datos = cargar_frescura(args.datos, umbral_dias=args.umbral_dias)
    except (FrescuraInvalidaError, ValueError) as exc:
        return _error(str(exc), 2)
    _imprimir(datos, args)
    return 0


def _cmd_cuando(args: argparse.Namespace) -> int:
    try:
        datos = _servidor_mcp().itv_cuando_toca(args.tipo, args.matriculacion, args.ultima)
    except ValueError as exc:
        return _error(
            f"{exc}. Probá con: itv cuando --tipo turismo --matriculacion 2020-05-10 "
            "[--ultima 2024-05-08] (fechas en formato AAAA-MM-DD)."
        )
    _imprimir(datos, args)
    return 0


def _cmd_segunda_inspeccion(args: argparse.Namespace) -> int:
    try:
        datos = _servidor_mcp().itv_segunda_inspeccion(
            args.comunidad, args.resultado, args.fecha
        )
    except ValueError as exc:
        return _error(
            f"{exc}. Probá con: itv segunda-inspeccion --comunidad cataluna "
            "--resultado grave --fecha 2027-03-10."
        )
    _imprimir(datos, args)
    return 0


def _cmd_estaciones(args: argparse.Namespace) -> int:
    consulta = args.cp or args.municipio or args.provincia or args.comunidad
    if not consulta:
        return _error(
            "indicá --cp, --municipio, --provincia o --comunidad "
            "(p. ej. itv estaciones --municipio Madrid)."
        )
    datos = _servidor_mcp().itv_estaciones_cerca(
        codigo_postal=args.cp,
        municipio=args.municipio,
        provincia=args.provincia,
        comunidad=args.comunidad,
        limite=args.limit,
    )
    if datos.get("no_incluida"):
        _imprimir(datos, args, _COLUMNAS_ESTACIONES)
        return 0
    if not datos["estaciones"]:
        pistas = datos["sugerencias"]
        if pistas:
            return _error(
                f"no hay estaciones ITV para {consulta!r}; quizá quisiste decir: "
                f"{', '.join(pistas)}. Probá con: itv estaciones --municipio "
                f'"{pistas[0]}" o --provincia "{pistas[0]}".'
            )
        return _error(
            f"no hay estaciones ITV para {consulta!r}. Probá con: "
            "itv estaciones --municipio Madrid o --provincia Valencia; "
            "consultá la cobertura con: itv estado."
        )
    _imprimir(datos, args, _COLUMNAS_ESTACIONES)
    return 0


def _cmd_comparar(args: argparse.Namespace) -> int:
    try:
        datos = _servidor_mcp().itv_comparar_precios(args.tipo, provincia=args.provincia)
    except ValueError as exc:
        return _error(
            f"{exc}. Probá con: itv comparar --provincia Valencia --tipo turismo_gasolina."
        )
    _imprimir(datos, args, _COLUMNAS_VECINAS)
    return 0


def _cmd_estado(args: argparse.Namespace) -> int:
    _imprimir(_servidor_mcp().itv_estado_datos(), args)
    return 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    return _servidor_mcp().main(["--transport", args.transport, "--port", str(args.port)])


def _cmd_web(args: argparse.Namespace) -> int:
    from itv_es.web import ServidorWeb

    servidor = ServidorWeb(args.host, args.port)
    host, puerto = servidor.server_address[:2]
    print(f"Visor web de itv-es en http://{host}:{puerto}/ (Ctrl+C para salir)", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nVisor web detenido.")
    finally:
        servidor.server_close()
    return 0


def _actualizar_urls_cita(
    estaciones: list[dict[str, Any]],
    *,
    cache_path: Path,
    espera: float = ESPERA_POR_DEFECTO,
    cache_dias: float = CACHE_DIAS_POR_DEFECTO,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    verificador = VerificadorCitaPrevia(
        cache_path=cache_path, espera=espera, cache_dias=cache_dias
    )
    resultados = {r.id: r for r in verificador.verificar_estaciones(estaciones)}
    actualizadas: list[str] = []
    errores: list[str] = []
    nuevas: list[dict[str, Any]] = []
    for estacion in estaciones:
        resultado = resultados.get(estacion.get("id"))
        nueva = dict(estacion)
        if resultado is not None:
            if resultado.estado == "error" and estacion.get("url_cita"):
                errores.append(estacion["id"])
            if (
                resultado.estado == "sin_cita"
                and resultado.url is not None
                and nueva.get("url_cita")
            ):
                nueva["url_cita"] = None
                actualizadas.append(estacion["id"])
        nuevas.append(nueva)
    resumen = {
        "ok": True,
        "verificadas": len(estaciones),
        "actualizadas": actualizadas,
        "errores": errores,
    }
    return nuevas, resumen


def _cmd_datos(args: argparse.Namespace) -> int:
    directorio = Path(getattr(args, "datos", None) or DIRECTORIO_DATOS)
    try:
        if args.accion == "regenerar":
            destino = Path(args.salida) if args.salida else directorio
            estaciones = recolectar_desde_manifiesto(args.fuente)
            resumen = {"ok": True, "registros": len(estaciones), "salida": str(destino)}
            if getattr(args, "geocodificar", False):
                estaciones, geocodificacion = geocodificar_estaciones(estaciones)
                resumen["geocodificacion"] = geocodificacion
            cobertura = construir_cobertura(estaciones)
            validar_dataset(estaciones, cobertura)
            if getattr(args, "verificar_citas", False):
                cache = (
                    Path(args.cache) if args.cache else destino / ".cache_cita_previa.json"
                )
                estaciones, citas = _actualizar_urls_cita(
                    estaciones, cache_path=cache, espera=args.espera
                )
                resumen["citas"] = citas
            escribir_dataset(destino, estaciones, cobertura)
        elif args.accion == "validar":
            resumen = validar_ficheros(directorio)
        elif args.accion == "verificar-citas":
            ruta = directorio / "estaciones.json"
            estaciones = json.loads(ruta.read_text(encoding="utf-8"))
            cache = Path(args.cache) if args.cache else directorio / ".cache_cita_previa.json"
            estaciones, resumen = _actualizar_urls_cita(
                estaciones, cache_path=cache, espera=args.espera
            )
            ruta.write_text(serializar_dataset(estaciones), encoding="utf-8")
            resumen["datos"] = str(directorio)
        else:
            print("Uso: itv datos {validar,regenerar,verificar-citas}", file=sys.stderr)
            return 1
    except (EstacionInvalidaError, OSError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return 0


def _parser_tabla() -> argparse.ArgumentParser:
    """``--table`` aceptado también después del subcomando sin pisar el global."""
    tabla = argparse.ArgumentParser(add_help=False)
    tabla.add_argument(
        "--table",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Muestra la salida como tabla legible en vez de JSON.",
    )
    return tabla


def _fecha(valor: str) -> str:
    try:
        date.fromisoformat(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"fecha inválida: {valor!r}; usa el formato AAAA-MM-DD (p. ej. 2020-05-10)"
        ) from None
    return valor


def _limite(valor: str) -> int:
    try:
        limite = int(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(f"límite inválido: {valor!r}") from None
    if limite < 1:
        raise argparse.ArgumentTypeError("el límite debe ser un entero >= 1")
    return limite


def _espera(valor: str) -> float:
    try:
        numero = float(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("debe ser un número >= 0") from exc
    if numero < 0:
        raise argparse.ArgumentTypeError("debe ser un número >= 0")
    return numero


def _puerto(valor: str) -> int:
    try:
        puerto = int(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(f"puerto inválido: {valor!r}") from None
    if not 1 <= puerto <= 65535:
        raise argparse.ArgumentTypeError("el puerto debe estar entre 1 y 65535")
    return puerto


def _puerto_web(valor: str) -> int:
    try:
        puerto = int(valor)
    except ValueError:
        raise argparse.ArgumentTypeError(f"puerto inválido: {valor!r}") from None
    if not 0 <= puerto <= 65535:
        raise argparse.ArgumentTypeError("el puerto debe estar entre 0 y 65535")
    return puerto


def _umbral_dias(valor: str) -> int:
    try:
        numero = int(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("debe ser un entero >= 0") from exc
    if numero < 0:
        raise argparse.ArgumentTypeError("debe ser un entero >= 0")
    return numero


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="itv",
        description="CLI JSON-first para consultar estaciones, tarifas y plazos de la ITV en España.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Muestra la versión en JSON y termina.",
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="Muestra la salida como tabla legible en vez de JSON.",
    )
    tabla = _parser_tabla()
    subcomandos = parser.add_subparsers(dest="comando")
    tarifas = subcomandos.add_parser(
        "tarifas",
        parents=[tabla],
        help="Consulta la tarifa o horquilla por tipo de vehículo de una comunidad.",
    )
    tarifas.add_argument(
        "comunidad",
        help="Identificador o nombre de la comunidad (p. ej. cataluna, madrid).",
    )
    tarifas.add_argument(
        "--tipo",
        default=None,
        help="Tipo de vehículo concreto (p. ej. turismo_diesel) del que mostrar el precio.",
    )
    tarifas.add_argument(
        "--datos",
        default=None,
        help="Ruta alternativa al JSON de tarifas (por defecto, el dataset del paquete).",
    )
    precios = subcomandos.add_parser(
        "precios",
        parents=[tabla],
        help="Alias de tarifas: consulta la tarifa de una provincia o comunidad.",
    )
    precios.add_argument(
        "--provincia",
        required=True,
        help="Provincia o comunidad (p. ej. Madrid, cataluna).",
    )
    precios.add_argument(
        "--tipo",
        default=None,
        help="Tipo de vehículo concreto (p. ej. turismo_diesel) del que mostrar el precio.",
    )
    precios.add_argument(
        "--datos",
        default=None,
        help="Ruta alternativa al JSON de tarifas (por defecto, el dataset del paquete).",
    )
    cuando = subcomandos.add_parser(
        "cuando",
        parents=[tabla],
        help="Calcula cuándo toca la próxima ITV de un vehículo (RD 920/2017).",
    )
    cuando.add_argument(
        "--tipo",
        default="turismo",
        help="turismo, motocicleta (o moto), ciclomotor, furgoneta, caravana, "
        "remolque, agricola o alquiler (por defecto turismo).",
    )
    cuando.add_argument(
        "--matriculacion",
        type=_fecha,
        required=True,
        help="Primera matriculación en formato AAAA-MM-DD (p. ej. 2020-05-10).",
    )
    cuando.add_argument(
        "--ultima",
        type=_fecha,
        default=None,
        help="Fecha de la última ITV en formato AAAA-MM-DD (p. ej. 2024-05-08).",
    )
    segunda = subcomandos.add_parser(
        "segunda-inspeccion",
        parents=[tabla],
        help="Calcula el plazo de segunda inspección tras un resultado desfavorable.",
    )
    segunda.add_argument(
        "--comunidad",
        required=True,
        help="Comunidad del vehículo (id o nombre, p. ej. cataluna o Cataluña).",
    )
    segunda.add_argument(
        "--resultado",
        required=True,
        choices=RESULTADOS,
        help="Resultado de la inspección: grave, muy_grave o no_subsanable.",
    )
    segunda.add_argument(
        "--fecha",
        type=_fecha,
        required=True,
        help="Fecha de la primera inspección en formato AAAA-MM-DD (p. ej. 2027-03-10).",
    )
    estaciones = subcomandos.add_parser(
        "estaciones",
        parents=[tabla],
        help="Busca estaciones ITV por código postal, municipio o provincia.",
    )
    estaciones.add_argument("--cp", default=None, help="Código postal (p. ej. 28001).")
    estaciones.add_argument(
        "--municipio", default=None, help="Municipio (sin distinguir tildes ni mayúsculas)."
    )
    estaciones.add_argument("--provincia", default=None, help="Provincia.")
    estaciones.add_argument(
        "--comunidad",
        default=None,
        help="Comunidad autónoma (las excluidas se responden con su motivo).",
    )
    estaciones.add_argument(
        "--limit",
        type=_limite,
        default=10,
        help="Número máximo de estaciones devueltas (por defecto 10).",
    )
    comparar = subcomandos.add_parser(
        "comparar",
        parents=[tabla],
        help="Compara la tarifa local con las provincias limítrofes más baratas.",
    )
    comparar.add_argument(
        "--provincia",
        required=True,
        help="Provincia o código postal de partida (p. ej. Madrid, 28001).",
    )
    comparar.add_argument(
        "--tipo",
        required=True,
        help="turismo_gasolina, turismo_diesel, turismo_electrico, moto, ciclomotor o furgoneta.",
    )
    frescura = subcomandos.add_parser(
        "informe-frescura",
        parents=[tabla],
        help="Informe de frescura por fuente: registros y capturado_en antiguo/reciente.",
    )
    frescura.add_argument(
        "--datos",
        default=None,
        help="Ruta alternativa al JSON de tarifas (por defecto, el dataset del paquete).",
    )
    frescura.add_argument(
        "--umbral-dias",
        type=_umbral_dias,
        default=UMBRAL_DIAS_POR_DEFECTO,
        help=f"Días de antigüedad para marcar una fuente (por defecto {UMBRAL_DIAS_POR_DEFECTO}).",
    )
    subcomandos.add_parser(
        "estado",
        parents=[tabla],
        help="Muestra la cobertura, las fechas y las fuentes del dataset.",
    )
    mcp = subcomandos.add_parser(
        "mcp",
        parents=[tabla],
        help="Arranca el servidor MCP (stdio o streamable-http).",
    )
    mcp.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="Transporte MCP: stdio (por defecto) o streamable-http.",
    )
    mcp.add_argument(
        "--port",
        type=_puerto,
        default=8765,
        help="Puerto de escucha en streamable-http (por defecto 8765).",
    )
    web = subcomandos.add_parser(
        "web",
        parents=[tabla],
        help="Arranca el visor web local (HTML y API JSON en localhost).",
    )
    web.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host de escucha (por defecto 127.0.0.1).",
    )
    web.add_argument(
        "--port",
        type=_puerto_web,
        default=8080,
        help="Puerto de escucha, 0 para uno efímero (por defecto 8080).",
    )
    datos = subcomandos.add_parser("datos", help="Valida o regenera el dataset de estaciones ITV.")
    acciones = datos.add_subparsers(dest="accion")
    validar = acciones.add_parser("validar", help="Valida estaciones.json y cobertura.json.")
    validar.add_argument("--datos", default=None, help="Directorio del dataset a validar.")
    regenerar = acciones.add_parser("regenerar", help="Reconstruye el dataset desde sus fuentes.")
    regenerar.add_argument("--fuente", required=True, help="Manifiesto JSON con las fuentes.")
    regenerar.add_argument("--salida", default=None, help="Directorio donde escribir el dataset.")
    regenerar.add_argument(
        "--geocodificar",
        action="store_true",
        help="Rellena con CartoCiudad las coordenadas nulas y anota su procedencia.",
    )
    regenerar.add_argument(
        "--verificar-citas",
        action="store_true",
        help="Verifica los url_cita y los deja en null si la fuente no ofrece cita previa.",
    )
    regenerar.add_argument("--cache", default=None, help="Ruta de la caché de verificación.")
    regenerar.add_argument(
        "--espera",
        type=_espera,
        default=ESPERA_POR_DEFECTO,
        help=f"Segundos entre peticiones al mismo dominio (por defecto {ESPERA_POR_DEFECTO}).",
    )
    verificar_citas = acciones.add_parser(
        "verificar-citas",
        help="Verifica los url_cita del dataset y los deja en null si no hay cita previa.",
    )
    verificar_citas.add_argument(
        "--datos", default=None, help="Directorio del dataset a actualizar."
    )
    verificar_citas.add_argument("--cache", default=None, help="Ruta de la caché de verificación.")
    verificar_citas.add_argument(
        "--espera",
        type=_espera,
        default=ESPERA_POR_DEFECTO,
        help=f"Segundos entre peticiones al mismo dominio (por defecto {ESPERA_POR_DEFECTO}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(json.dumps({"name": "itv-es", "version": __version__}, ensure_ascii=False))
        return 0
    if args.comando in {"tarifas", "precios"}:
        return _cmd_tarifas(args)
    if args.comando == "informe-frescura":
        return _cmd_informe_frescura(args)
    if args.comando == "cuando":
        return _cmd_cuando(args)
    if args.comando == "segunda-inspeccion":
        return _cmd_segunda_inspeccion(args)
    if args.comando == "estaciones":
        return _cmd_estaciones(args)
    if args.comando == "comparar":
        return _cmd_comparar(args)
    if args.comando == "estado":
        return _cmd_estado(args)
    if args.comando == "mcp":
        return _cmd_mcp(args)
    if args.comando == "web":
        return _cmd_web(args)
    if args.comando == "datos":
        return _cmd_datos(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
