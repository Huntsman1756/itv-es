---
name: itv-es
description: Consulta la ITV en España (plazos, estaciones, tarifas y comparativa entre provincias) con la CLI `itv` o el servidor MCP `itv-mcp`. Úsala cuando pregunten cuándo toca la ITV, dónde pasarla cerca de un código postal o municipio, cuánto cuesta o si conviene desplazarse a otra provincia.
---

# itv-es: ITV en España para agentes

Paquete Python con datos oficiales empaquetados (sin API keys ni red): calcula la próxima
ITV según el RD 920/2017, busca estaciones por código postal, municipio, provincia o
coordenadas, consulta tarifas por comunidad y tipo de vehículo y compara con provincias
limítrofes. Todo devuelve JSON por defecto.

## Cuándo usarla

- «¿Cuándo me toca pasar la ITV?» → `itv cuando --matriculacion AAAA-MM-DD [--ultima AAAA-MM-DD]`.
- «¿Dónde paso la ITV en <municipio/código postal>?» → `itv estaciones`.
- «¿Cuánto cuesta la ITV en <comunidad>?» → `itv tarifas <comunidad>` o `itv precios --provincia <provincia>`.
- «¿Me compensa ir a otra provincia?» → `itv comparar --provincia <provincia> --tipo <tipo>`.
- «¿Qué cubre el dataset?» → `itv estado`.

## Cómo ejecutarla

El paquete **no está en PyPI**; se ejecuta desde Git con `uvx`:

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv --version
uvx --from git+https://github.com/Huntsman1756/itv-es itv cuando --matriculacion 2020-05-10
uvx --from git+https://github.com/Huntsman1756/itv-es itv estaciones --municipio Madrid --limit 5
uvx --from git+https://github.com/Huntsman1756/itv-es itv tarifas cataluna --tipo turismo_diesel
uvx --from git+https://github.com/Huntsman1756/itv-es itv comparar --provincia Madrid --tipo turismo_diesel
```

La salida es JSON por defecto; añade `--table` (antes o después del subcomando) solo si
quieres una tabla legible por humanos. Todo resultado incluye `fuente_url` o referencias
de procedencia: cítalas al responder.

## Servidor MCP

Para conectar la herramienta a un cliente MCP (Claude Desktop, Claude Code, Cursor,
Windsurf, VS Code Copilot, Codex CLI), usa el entrypoint `itv-mcp` en transporte `stdio`:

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

Configuraciones listas para copiar y pegar en [docs/agentes.md](docs/agentes.md).

Herramientas MCP (solo lectura):

- `itv_cuando_toca(tipo_vehiculo, fecha_matriculacion, fecha_ultima_itv?)`
- `itv_segunda_inspeccion(comunidad, resultado, fecha_primera_inspeccion)`
- `itv_estaciones_cerca(codigo_postal?, municipio?, provincia?, lat?, lon?, limite?)`
- `itv_comparar_precios(tipo_vehiculo, provincia?, codigo_postal?, incluir_vecinas?)`
- `itv_reglas_comunidad(comunidad)`
- `itv_estado_datos()`

Tipos de vehículo para `cuando`/MCP: `turismo`, `motocicleta` (o `moto`), `ciclomotor`,
`furgoneta`, `caravana`, `remolque`, `agricola`, `alquiler`. Para tarifas y `comparar`:
`turismo_gasolina`, `turismo_diesel`,
`turismo_electrico`, `moto`, `ciclomotor`, `furgoneta`.

## Notas para el agente

- No inventes precios ni plazos: ejecuta la herramienta y cita la fuente que devuelve.
- En Madrid y Murcia (tarifas liberalizadas) la respuesta incluye `aviso`: el precio es
  libre y hay que consultarlo en la estación.
- Los datos de estaciones se contrastan con AECA-ITV y fuentes autonómicas; la fecha de
  captura está en `itv estado`.
