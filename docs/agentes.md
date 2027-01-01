# Configurar itv-es en agentes de IA

El paquete **no está publicado en PyPI**. Todas las guías arrancan el servidor MCP con
`uvx --from git+https://github.com/Huntsman1756/itv-es itv-mcp` (no `uvx --from itv-es`,
para evitar depender de un nombre de PyPI que no controlamos) y la CLI con
`uvx --from git+https://github.com/Huntsman1756/itv-es itv ...`.

Requiere [uv](https://docs.astral.sh/uv/) instalado. La primera ejecución descarga el
repositorio y la dependencia `mcp>=2.0`; después queda en caché.

## Claude Desktop

Edita `claude_desktop_config.json` (`~/Library/Application Support/Claude/` en macOS,
`%APPDATA%\Claude\` en Windows):

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Huntsman1756/itv-es",
        "itv-mcp"
      ]
    }
  }
}
```

Reinicia Claude Desktop; aparecerán las herramientas `itv_cuando_toca`,
`itv_segunda_inspeccion`, `itv_estaciones_cerca`, `itv_comparar_precios`,
`itv_reglas_comunidad` e `itv_estado_datos`.

## Claude Code

Una línea por terminal:

```bash
claude mcp add itv-es -- uvx --from git+https://github.com/Huntsman1756/itv-es itv-mcp
```

O en `.mcp.json` del proyecto:

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Huntsman1756/itv-es",
        "itv-mcp"
      ]
    }
  }
}
```

## Cursor

Crea `.cursor/mcp.json` en el proyecto o edita `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Huntsman1756/itv-es",
        "itv-mcp"
      ]
    }
  }
}
```

Activa el servidor en Settings → MCP.

## Windsurf

Edita `~/.codeium/windsurf/mcp_config.json`:

```json
{
  "mcpServers": {
    "itv-es": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Huntsman1756/itv-es",
        "itv-mcp"
      ]
    }
  }
}
```

## VS Code Copilot

Crea `.vscode/mcp.json` en el proyecto (o usa `MCP: Add Server` → stdio):

```json
{
  "servers": {
    "itv-es": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Huntsman1756/itv-es",
        "itv-mcp"
      ]
    }
  }
}
```

## Codex CLI

Añade a `~/.codex/config.toml`:

```toml
[mcp_servers.itv-es]
command = "uvx"
args = ["--from", "git+https://github.com/Huntsman1756/itv-es", "itv-mcp"]
```

## CLI con cualquier agente

Cualquier agente que pueda ejecutar comandos (o que tenga una skill tipo `SKILL.md`) puede
usar la CLI, que devuelve JSON por defecto:

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv --version
uvx --from git+https://github.com/Huntsman1756/itv-es itv cuando --matriculacion 2020-05-10
uvx --from git+https://github.com/Huntsman1756/itv-es itv estaciones --municipio Madrid --limit 5
uvx --from git+https://github.com/Huntsman1756/itv-es itv tarifas cataluna --tipo turismo_diesel
uvx --from git+https://github.com/Huntsman1756/itv-es itv comparar --provincia Madrid --tipo turismo_diesel
```

Si quieres evitar repetir `--from ...` en cada orden, instálalo como herramienta y usa `itv`:

```bash
uv tool install git+https://github.com/Huntsman1756/itv-es
itv cuando --matriculacion 2020-05-10
```

Para HTTP en lugar de `stdio`:

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv-mcp --transport streamable-http --port 8765
```

## Publicar en PyPI (opcional)

El proyecto no publica en PyPI con credenciales privadas. Si se decide publicar el nombre
`itv-es`:

```bash
python -m build
# subir dist/* a PyPI con tu propio token, p. ej.:
uv publish --token "$PYPI_TOKEN" dist/*
```

Solo después de publicar se podría usar `uvx --from itv-es itv-mcp`; hasta entonces, las
configuraciones de arriba apuntan a Git.
