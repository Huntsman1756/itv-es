# itv-es

[![CI](https://github.com/Huntsman1756/itv-es/actions/workflows/ci.yml/badge.svg)](https://github.com/Huntsman1756/itv-es/actions/workflows/ci.yml)
[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-green.svg)](LICENSE)

CLI JSON-first, servidor MCP y visor web local con los datos de la **ITV en España**
empaquetados en el propio paquete: sin cuentas, sin API keys y sin red en tiempo de ejecución.

## Pruébalo en un comando

No hace falta instalar nada (requiere [uv](https://docs.astral.sh/uv/)):

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv cuando --matriculacion 2020-05-10
```

El paquete **no está publicado en PyPI**: todas las vías de instalación apuntan al
repositorio Git para no depender de un nombre que no controlamos.

## Instalación

```bash
# 1 línea, como herramienta permanente
uv tool install git+https://github.com/Huntsman1756/itv-es
# ...o sin instalar nada
uvx --from git+https://github.com/Huntsman1756/itv-es itv --version
# ...o con pip en tu entorno
pip install git+https://github.com/Huntsman1756/itv-es
# ...o con Docker (imagen no-root; por defecto arranca el servidor MCP)
docker build -t itv-es . && docker run --rm itv-es itv --version
```

Requiere Python >= 3.11. La dependencia `mcp>=2.0` solo la usa el servidor MCP.

## Salida CLI real

JSON por defecto (para scripts y agentes); `--table` para leerlo a ojo.

```console
$ itv cuando --matriculacion 2020-05-10
{
  "tipo_vehiculo": "turismo",
  "fecha_matriculacion": "2020-05-10",
  "fecha_ultima_itv": null,
  "fecha_proxima": "2028-05-10",
  "estado": "proxima_cita",
  "tramo": "bienal_4_10",
  "meses_cumplidos": 79,
  "fuente_url": "https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841"
}
```

```console
$ itv tarifas castilla-la-mancha --tipo turismo_diesel
{
  "id": "castilla-la-mancha",
  "nombre": "Castilla-La Mancha",
  "regimen": "regulada",
  "precios": {
    "turismo_gasolina": 31.51,
    "turismo_diesel": 41.72,
    "turismo_electrico": 31.51,
    "moto": 14.5,
    "ciclomotor": 14.5,
    "furgoneta": 31.51
  },
  "iva_incluido": false,
  "tasa_dgt": 4.18,
  "segunda_inspeccion": { "plazo_dias": 60, "coste": "gratuita" },
  "fuente_url": "https://docm.jccm.es/docm/descargarArchivo.do?ruta=2024/12/30/pdf/2024_10359.pdf&tipo=rutaDocm",
  "vigente_desde": "2025-01-01",
  "capturado_en": "2027-01-01",
  "referencia": "Resolución de 20/12/2024, de la Dirección General de Transición Energética (DOCM Nº 251, 2024-12-30)",
  "verificado": true,
  "tipo": "turismo_diesel",
  "precio": 41.72
}
```

```console
$ itv estaciones --municipio Madrid --limit 2 --table
consulta: Madrid
total: 2
sugerencias: []
fuente_url: https://www.aeca-itv.com/la-itv/donde-pasar-la-itv/

estaciones (2):
ID          NOMBRE    MUNICIPIO  PROVINCIA  CODIGO_POSTAL  TELEFONO
----------  --------  ---------  ---------  -------------  ------------
es-md-2802  ITV 2802  Madrid     Madrid     -              91 785 91 12
es-md-2810  ITV 2810  Madrid     Madrid     -              91 734 73 95
```

### Órdenes

| Orden | Ejemplo | Resultado |
| --- | --- | --- |
| `itv --version` | — | nombre y versión en JSON |
| `itv cuando` | `--matriculacion 2020-05-10 [--ultima 2024-05-08] [--tipo turismo]` | próxima inspección según RD 920/2017 |
| `itv segunda-inspeccion` | `--comunidad cataluna --resultado grave --fecha 2027-03-10` | plazo y fecha límite de la segunda inspección |
| `itv estaciones` | `[--cp 28001] [--municipio Madrid] [--provincia Valencia] [--limit 10]` | estaciones, `sugerencias` y `fuente_url` |
| `itv tarifas` | `<comunidad> [--tipo turismo_diesel] [--datos ruta.json]` | precios, tasa DGT y norma citada |
| `itv precios` | `--provincia <provincia> [--tipo ...]` | alias de `tarifas` por provincia o comunidad |
| `itv comparar` | `--provincia <provincia> --tipo <tipo>` | tarifa local, vecinas más baratas y ahorro |
| `itv estado` | — | cobertura, fechas de captura y fuentes |
| `itv web` | `[--host 127.0.0.1] [--port 8080]` | visor web local (ver más abajo) |
| `itv mcp` | `[--transport stdio\|streamable-http] [--port 8765]` | arranca el servidor MCP |
| `itv datos` | `validar [--datos dir]` / `regenerar --fuente manifiesto.json` | mantenimiento del dataset |

Tipos de vehículo: `cuando` acepta `turismo`, `motocicleta` (`moto`), `ciclomotor`,
`furgoneta`, `caravana`, `remolque`, `agricola` y `alquiler`; `tarifas` y `comparar`
aceptan `turismo_gasolina`, `turismo_diesel`,
`turismo_electrico`, `moto`, `ciclomotor` y `furgoneta`.

## Servidor MCP: copiar y pegar

El servidor (`itv-mcp`, solo lectura, `stdio` por defecto) expone `itv_cuando_toca`,
`itv_segunda_inspeccion`, `itv_estaciones_cerca`, `itv_comparar_precios`,
`itv_reglas_comunidad` e `itv_estado_datos`.
Guías completas y VS Code Copilot en [docs/agentes.md](docs/agentes.md).

**Claude Desktop** (`claude_desktop_config.json` en macOS
`~/Library/Application Support/Claude/`, en Windows `%APPDATA%\Claude\`). Reinicia la app:

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Huntsman1756/itv-es", "itv-mcp"]
    }
  }
}
```

**Claude Code** (una línea por terminal, o igual que arriba en `.mcp.json`):

```bash
claude mcp add itv-es -- uvx --from git+https://github.com/Huntsman1756/itv-es itv-mcp
```

**Cursor** (`.cursor/mcp.json` en el proyecto o `~/.cursor/mcp.json`; activa el servidor en
Settings → MCP):

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Huntsman1756/itv-es", "itv-mcp"]
    }
  }
}
```

**Windsurf** (`~/.codeium/windsurf/mcp_config.json`):

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Huntsman1756/itv-es", "itv-mcp"]
    }
  }
}
```

**Codex CLI** (`~/.codex/config.toml`):

```toml
[mcp_servers.itv-es]
command = "uvx"
args = ["--from", "git+https://github.com/Huntsman1756/itv-es", "itv-mcp"]
```

Si prefieres HTTP en vez de `stdio`:

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv-mcp --transport streamable-http --port 8765
```

## Preguntas reales para un agente IA

Con la CLI o el servidor MCP configurado, cosas que puedes pedirle:

- «¿Cuándo me toca pasar la ITV de un turismo matriculado el 10 de mayo de 2020?»
- «Mi última ITV fue el 8 de mayo de 2024 y el coche es de 2019: ¿me toca ya o el año que viene?»
- «Busca estaciones ITV en el código postal 28001 y dame teléfono y enlace a cita previa.»
- «¿Cuánto cuesta una ITV de diésel en Castilla-La Mancha y qué norma lo regula?»
- «Compara el precio del diésel en Madrid con las provincias vecinas y dime dónde ahorro.»
- «¿Qué comunidades tienen tarifas liberalizadas y cuáles no tengo cubiertas en el dataset?»

## Visor web local: `itv web`

`itv web` levanta un visor ligero en `http://127.0.0.1:8080/` (claro/oscuro, móvil y
escritorio, sin dependencias pesadas) para buscar estaciones, calcular fechas, comparar precios
y consultar la cobertura sin memorizar la CLI:

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv web --port 8080
```

Las fuentes oficiales de cada datos —y las descartadas, con su motivo— están inventariadas en
[docs/autopilot/fuentes.md](docs/autopilot/fuentes.md).

## Datos y límites

- Cada respuesta cita su `fuente_url` y fecha de captura (`capturado_en`); el catálogo de
  estaciones viene de portales autonómicos, AECA-ITV y datos.gob.es.
- Las tarifas se contrastaron con el PDF de **AECA-ITV** de abril de 2025 y cada entrada cita
  además su boletín o disposición oficial. Verifica el importe en esa referencia antes de darlo
  por definitivo.
- Madrid y Murcia tienen tarifas liberalizadas: la respuesta incluye `aviso` y el precio se
  consulta en la estación.
- Recursos para agentes: [SKILL.md](SKILL.md), [llms.txt](llms.txt) y [server.json](server.json).
- ¿Quieres actualizar tarifas o añadir estaciones? Mira [CONTRIBUTING.md](CONTRIBUTING.md).

## English summary

**itv-es** is a JSON-first CLI, a read-only MCP server (`itv-mcp`) and a local web viewer for
the Spanish periodic vehicle inspection (ITV): next inspection date per Royal Decree 920/2017,
station lookup by postcode/municipality/coordinates, official regional fees per vehicle type,
price comparison with neighbouring provinces and dataset coverage. All data ships inside the
package — no accounts, no API keys, no network at runtime.

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv cuando --matriculacion 2020-05-10
```

Install with `uv tool install git+https://github.com/Huntsman1756/itv-es`, `pip install` from
Git, or the `Dockerfile`. MCP client setup for Claude Desktop, Claude Code, Cursor, Windsurf
and Codex is above and in [docs/agentes.md](docs/agentes.md). Note: the package is **not**
published on PyPI; always install from Git. Licensed MIT.

## Licencia

MIT. Ver [LICENSE](LICENSE).
