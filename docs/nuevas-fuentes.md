# Guía de contribución de nuevas fuentes

Cómo añadir estaciones o tarifas de una comunidad que todavía no cubre `itv-es`, sin
inventar datos y sin scraping a ciegas. El objetivo de cada paso es que cualquiera pueda
repetir la captura y verificar de dónde sale cada registro.

## 1. Inventariar la fuente

Antes de escribir código, busca la fuente oficial y anótala en `docs/autopilot/fuentes.md`
con el mismo formato de las tablas que ya hay: comunidad, fuente y organismo, URL canónica
del dataset, formato, fecha de consulta y condiciones de uso.

- Busca primero en el portal de datos abiertos de la comunidad y en `datos.gob.es`
  (términos «ITV», «inspección técnica de vehículos», «estaciones ITV»).
- Guarda la URL canónica del dataset, no la del agregador ni la de un mapa comercial.
- Si la comunidad no publica un listado oficial reutilizable, no se publica: déjala en
  `src/itv_es/data/cobertura.json` con `incluida: false` y su `motivo`.
- El directorio de AECA-ITV está retirado como fuente de estaciones: no se usa para
  publicar registros nuevos ni existentes.

## 2. Comprobar licencia y condiciones

Cada recolector debe respetar `robots.txt`, los términos de uso, los límites de
peticiones y la licencia concreta del conjunto de datos. No supongas una licencia abierta
por ser una web pública:

- Lee la ficha del dataset (o el aviso legal del portal) y anota la licencia real: p. ej.
  CC BY 4.0, CC BY-SA 3.0 ES, condiciones de uso del portal o «sin licencia de
  reutilización declarada».
- La licencia debe cubrir la publicación de los registros. Si la fuente no declara
  condiciones de reutilización (páginas informativas, operadores sin aviso de
  reutilización), la comunidad se queda como ausente con su motivo en `cobertura.json`.
- Cita la atribución que pida la licencia en la columna de condiciones de
  `docs/autopilot/fuentes.md` y no confundas la licencia del portal con la del dataset.
- Comprueba también `robots.txt` del dominio y evita rutas o consultas que prohíba.

## 3. Campos obligatorios por registro

Cada estación publicada en `src/itv_es/data/estaciones.json` usa exactamente los campos
`id`, `nombre`, `operador`, `direccion`, `codigo_postal`, `municipio`, `provincia`,
`comunidad_autonoma`, `lat`, `lon`, `telefono`, `url_cita`, `fuente_url` y `capturado_en`.
Los obligatorios son `id`, `nombre`, `municipio`, `provincia`, `comunidad_autonoma`,
`fuente_url` y `capturado_en`.

- `fuente_url`: URL canónica y concreta de donde sale el registro (debe empezar por
  `http://` o `https://`). No es la portada del portal.
- `capturado_en`: fecha ISO `AAAA-MM-DD` de la captura, la misma que declara el manifiesto.
- Cada tarifa de `src/itv_es/data/tarifas.json` conserva las mismas claves de siempre,
  incluidas `fuente_url`, `vigente_desde`, `capturado_en` y `referencia`.
- No inventes coordenadas, teléfonos ni importes: si la fuente no los trae, el campo queda
  `null` o la comunidad se publica con lo que la fuente sí demuestra.

## 4. Adaptador con fixture grabado (sin red ni claves)

Los tests nunca salen a Internet ni usan credenciales: leen una copia grabada de la
respuesta real de la fuente.

1. Implementa el recolector en `src/itv_es/data/estaciones.py` (o `tarifas.py`), léelo por
   nombre de campo y falla con `EstacionInvalidaError` si el esquema cambia.
2. Registra la fuente en `FUENTES_MANIFIESTO` y su comunidad en `cobertura.json`.
3. Graba la respuesta real en `tests/fixtures/<clave>/` con el formato exacto que publica
   la fuente (CSV, JSON, HTML, XLSX...). Nada de ficheros generados «a mano» con campos
   inventados: las claves del fixture deben ser las mismas que trae la fuente real.
4. Añade el fixture al manifiesto de ejemplo `tests/fixtures/fuentes.json` y un test en
   `tests/test_estaciones.py` que compruebe el recuento, la comunidad, `fuente_url` y
   `capturado_en` de cada registro.

## 5. Petición espaciada respetando robots.txt

Cuando la captura requiera descargar páginas o comprobar enlaces, usa el mismo criterio que
`src/itv_es/core/cita_previa.py`:

- Un `User-Agent` identificable (`itv-es/0.1 (+https://github.com/Huntsman1756/itv-es)`).
- Como mínimo 1 segundo entre peticiones al mismo dominio (`ESPERA_POR_DEFECTO`).
- Lee `robots.txt` (`urllib.robotparser`) antes de pedir una URL y no insistas si la
  prohíbe o no es accesible.
- Cachea en disco lo descargado y evita repetir peticiones; no hay prisa por publicar.
- Respeta los límites que declare la fuente y no lances descargas masivas en los tests: los
  tests usan el fixture grabado.

Con el adaptador y el fixture listos, valida:

```bash
python -m itv_es.data.integridad
pytest -q tests/test_estaciones.py
```
