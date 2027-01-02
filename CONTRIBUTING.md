# Cómo contribuir a itv-es

Gracias por ayudar. El proyecto es pequeño: datos en JSON dentro del paquete, un motor en
`src/itv_es/core`, la CLI (`src/itv_es/cli.py`), el servidor MCP (`src/itv_es/mcp_server.py`)
y el visor web opcional (`src/itv_es/web/`).

## Requisitos y comprobaciones

Python >= 3.11 (y [uv](https://docs.astral.sh/uv/) si quieres lanzar la CLI sin instalar).
Antes de abrir un PR, ejecuta el mismo comando que la CI:

```bash
python -m pip install -e ".[dev]" build
bash scripts/ci/run-checks.sh
```

`scripts/ci/run-checks.sh` pasa `ruff check src tests`, valida el dataset
(`python -m itv_es.data.integridad`), valida el manifiesto `server.json`
(`--manifiesto`), ejecuta `pytest -q` (incluye build del wheel/sdist) y comprueba la CLI.
Debe terminar con código 0.

Para iterar solo sobre lo tuyo:

```bash
ruff check src tests
pytest -q tests/test_tarifas.py
python -m itv_es.data.integridad             # estaciones, cobertura y tarifas
python -m itv_es.data.integridad --manifiesto # server.json
itv datos validar                            # equivalente con la CLI instalada
```

## Actualizar tarifas anuales

Las tarifas viven en `src/itv_es/data/tarifas.json` (una entrada por comunidad en
`tarifas`). Cada año, o cuando una comunidad publique nueva orden de precios:

1. Busca la fuente oficial de esa comunidad en `docs/autopilot/fuentes.md` (y consulta el
   contraste con el PDF de AECA-ITV que cita `fuente_contraste_url`).
2. Edita la entrada de la comunidad con **las mismas claves** que ya tiene el fichero
   (`id`, `nombre`, `regimen`, `precios`, `iva_incluido`, `tasa_dgt`,
   `segunda_inspeccion`, `fuente_url`, `vigente_desde`, `vigente_desde_precision`,
   `capturado_en`, `referencia`, `verificado`). Los campos obligatorios y los importes por
   tipo de vehículo (`turismo_gasolina`, `turismo_diesel`, `turismo_electrico`, `moto`,
   `ciclomotor`, `furgoneta`) están documentados en `src/itv_es/data/tarifas.py` y se
   validan automáticamente.
3. Actualiza `fuente_url` (norma o boletín concreto), `referencia` (título y fecha de la
   disposición), `vigente_desde` y `capturado_en` (fecha `AAAA-MM-DD` de la captura).
4. Madrid y Murcia son de régimen **liberalizado**: no publiques un precio único si no
   existe en la fuente; usa la horquilla orientativa y el `aviso` de estación.
5. Si cambia la fuente oficial o aparece un plazo autonómico distinto de segunda
   inspección, actualiza también `docs/autopilot/fuentes.md`.
6. Ajusta o añade un test en `tests/test_tarifas.py` si cambia el régimen o la estructura, y
   ejecuta `python -m itv_es.data.integridad` más `pytest -q tests/test_tarifas.py`.

## Añadir o actualizar estaciones

Para dar de alta una comunidad nueva (inventariar la fuente, comprobar la licencia, grabar
un fixture sin red y respetar `robots.txt`), sigue la [guía de contribución de nuevas
fuentes](docs/nuevas-fuentes.md).

El catálogo es `src/itv_es/data/estaciones.json` (lista ordenada por `id`) y su cobertura
por comunidad es `src/itv_es/data/cobertura.json`. Cada estación usa exactamente estos
campos, en este orden: `id`, `nombre`, `operador`, `direccion`, `codigo_postal`,
`municipio`, `provincia`, `comunidad_autonoma`, `lat`, `lon`, `telefono`, `url_cita`,
`fuente_url`, `capturado_en`. Los obligatorios son `id`, `nombre`, `municipio`, `provincia`,
`comunidad_autonoma`, `fuente_url` y `capturado_en`.

Dos caminos:

- **Regenerar desde fuentes** (recomendado). Prepara un manifiesto JSON con

  ```json
  {
    "capturado_en": "2027-01-01",
    "fuentes": {
      "cataluna": "ruta/estaciones.csv",
      "aeca": ["ruta/indice.html", "ruta/fichas.html"],
      "castilla_leon": "ruta/estaciones.csv",
      "castilla_la_mancha": "ruta/estaciones.csv",
      "madrid": "ruta/estaciones.html",
      "aragon": "ruta/estaciones.html",
      "valencia": "ruta/estaciones.json",
      "extremadura": "ruta/estaciones.xlsx"
    }
  }
  ```

  (hay un ejemplo con los fixtures del repo en `tests/fixtures/fuentes.json`) y ejecuta:

  ```bash
  itv datos regenerar --fuente manifiesto.json --salida src/itv_es/data
  # sin instalar: python -m itv_es.cli datos regenerar ...
  ```

  El recolector lee cada fuente por nombre de campo y falla si cambia el esquema; si añades
  una comunidad nueva, implementa su recolector en `src/itv_es/data/estaciones.py`,
  regístralo en `FUENTES_MANIFIESTO` y en `cobertura.json`, y añade su fixture y test.
- **Edición puntual** de una estación: respeta el orden de claves, mantén el fichero
  ordenado por `id` y actualiza el recuento (`registros`) de esa comunidad en
  `cobertura.json`.

Después valida siempre:

```bash
python -m itv_es.data.integridad
pytest -q tests/test_estaciones.py
```

Cada registro debe conservar su `fuente_url` y `capturado_en`; no inventes datos ni
coordenadas. Si una comunidad no tiene listado oficial reutilizable, márcala en
`cobertura.json` con `incluida: false` y su `motivo`.

## Estilo y PRs

- Cambios pequeños y enfocados: un tema por PR, con su test.
- Mensajes de commit en formato Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`...).
- Los datos y las respuestas de la API van en español; el código y los identificadores,
  coherentes con lo que ya hay en cada fichero.
- Nada de credenciales ni claves en el repo.

## Publicar en PyPI (opcional)

El paquete se instala desde Git. Si alguna vez se publica el nombre `itv-es` en PyPI, hay
instrucciones en [docs/agentes.md](docs/agentes.md).
