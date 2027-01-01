# Informe de QA integral (issue #11)

Suite: `tests/test_qa_e2e.py` (16 tests, sin red: dataset empaquetado, MCP por
stdio local y visor HTTP en 127.0.0.1). Resultado: `16 passed`.

| Caso | Cobertura |
| --- | --- |
| 1. Turismo gasolina | Tramos <4, 4-10 y >10 años (`exento_hasta_4`, `bienal_4_10`, `anual_mas_10`). |
| 2. Moto y furgoneta | `bienal_mas_4` y `semestral_mas_10`. |
| 3. Comparativa Madrid | Vecinas Guadalajara, Toledo (31,51 €) y Segovia (37,71 €); ahorro Segovia→Guadalajara 6,20 €. |
| 4. Tarifas reguladas | Andalucía, Cataluña, País Vasco, Galicia e Illes Balears. |
| 5. Búsqueda | CP 45600; «Sabiñánigo» con y sin tilde; errata «Guadalajra» sugiere «Guadalajara». |
| 6. Segunda inspección | Cataluña (15 días), Andalucía (60), Madrid (15, tarifa reducida). |
| 7. MCP | `list_tools` y llamada real a las 5 herramientas por protocolo stdio. |
| 8. CLI | `--json`, `--table` y códigos de error 1 (comunidad desconocida) y 2 (fecha inválida). |
| 9. Visor local | HTTP 200 HTML, `lang="es"`, `<header>`/`<main>`, etiquetas `for`, `aria-label`, `role="status"`. |
| 10. Trazabilidad | Todas las estaciones, tarifas y comparativas traen `fuente_url` https. |

Comprobado: `python -m pytest tests/test_qa_e2e.py -q`, `ruff check` y
`ruff format --check` sobre el test nuevo.

Pendiente: `bash scripts/ci/run-checks.sh` completo lo ejecuta autopilot; no se
ejecutó aquí. Sin pruebas contra servidores externos por diseño.
