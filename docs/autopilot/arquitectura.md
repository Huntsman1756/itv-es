# Arquitectura base de itv-es

Repositorio abierto y reutilizable (inspirado en `renfe-cli` y `cines`) que cualquier persona o
agente de IA puede instalar y usar sin servidor propio, sin cuentas y sin claves de API.

## Pilares

1. **Datos oficiales con procedencia (`cat:data`):**
   - Estaciones ITV de toda España desde fuentes oficiales (`datos.gob.es`, DGT, portales
     autonómicos y directorio AECA-ITV), con coordenadas, código postal, operador y enlace directo
     a cita previa.
   - Tarifas oficiales por comunidad autónoma, tipo de vehículo y tasa DGT, distinguiendo con
     claridad comunidades con tarifa regulada y comunidades liberalizadas (Madrid y Murcia).
   - Cada dato conserva su fuente oficial y fecha de captura.
2. **Motor de negocio y servidor MCP (`cat:back`):**
   - Cálculo oficial de próxima ITV según el Real Decreto 920/2017.
   - Búsqueda geográfica de estaciones cercanas y comparativa de ahorro con provincias vecinas.
   - Servidor MCP de solo lectura (`stdio` y `streamable-http`) compatible con Claude Desktop,
     Claude Code, Cursor, Windsurf, VS Code, Codex, ChatGPT y OpenClaw.
3. **CLI JSON-first y experiencia de desarrollo (`cat:dev`):**
   - Salida JSON estructurada por defecto para scripts y agentes, más modo `--table` legible para
     humanos.
   - Instalable en un comando (`uv tool install` / `uvx` / `pip`) y con `SKILL.md` + `llms.txt` +
     `server.json` listos para copiar y pegar.
4. **Visor web local opcional (`cat:front`):**
   - `itv web` levanta un visor ligero en `127.0.0.1` sin dependencias pesadas (claro/oscuro,
     escritorio y móvil) para buscar estaciones, calcular fechas y comparar precios visualmente.
5. **Infra, CI y QA (`cat:infra`, `cat:qa`):**
   - `scripts/ci/run-checks.sh` + GitHub Actions + `Dockerfile` opcional no-root + suite de QA con
     casos reales de España.
