# Infraestructura: CI, Docker y releases

Comprobaciones local y remota del proyecto. No hay despliegue automático en servidores.

## Comprobaciones locales

Un solo comando ejecuta todo lo que corre la CI:

```bash
bash scripts/ci/run-checks.sh
```

Lanza `ruff check src tests`, valida la integridad de `estaciones.json`,
`cobertura.json` y `tarifas.json`, valida el manifiesto `server.json`, ejecuta
`pytest` (incluye el build del wheel y del sdist) y comprueba la CLI instalada.
Termina con código 0 si todo pasa.

Cada validador se puede lanzar por separado:

```bash
python -m itv_es.data.integridad               # dataset de datos
python -m itv_es.data.integridad --manifiesto  # server.json
```

## Integración continua

`.github/workflows/ci.yml` se ejecuta en cada `push` a `main` y en cada pull
request, en una matriz con **Python 3.11 y 3.12**: instala el paquete con las
dependencias de desarrollo, pasa `ruff`, valida el dataset, valida `server.json`
(una sola vez por job), ejecuta `pytest` y construye el wheel, lo instala en un
entorno limpio y comprueba los entrypoints `itv` e `itv-mcp`.

## Docker

El `Dockerfile` es multi-stage: compila el wheel en una etapa con toolchain y en
la etapa final solo instala el wheel sobre `python:3.12-slim`, con el usuario sin
privilegios `itv` (uid 1001). No hace falta Python en la máquina anfitriona.

```bash
docker build -t itv-es .

# MCP por streamable-http (por defecto), escuchando en todas las interfaces
docker run --rm -p 8765:8765 itv-es

# MCP por stdio (para clientes que lanzan el proceso y hablan por stdin/stdout)
docker run -i --rm itv-es itv-mcp --transport stdio

# Visor web local
docker run --rm -p 8080:8080 itv-es itv web --host 0.0.0.0 --port 8080
```

Los datos JSON van empaquetados en el wheel, así que el contenedor no necesita
volúmenes ni red en tiempo de ejecución.

## Publicar una release

1. Sube `version` en `pyproject.toml` y en `server.json` (deben coincidir; el
   validador de integridad falla si no).
2. Ejecuta `bash scripts/ci/run-checks.sh` y espera la CI en verde.
3. Crea el tag y súbelo al repositorio:

```bash
git tag -a v0.1.0 -m "itv-es 0.1.0"
git push origin v0.1.0
```

4. Crea la release en GitHub sobre ese tag, con las notas generadas o escritas a mano:

```bash
gh release create v0.1.0 --title "itv-es 0.1.0" --generate-notes
```

El paquete **no se publica en PyPI**: la distribución es por Git
(`uvx --from git+https://github.com/Huntsman1756/itv-es itv ...`), que es lo que
declara `server.json`.
