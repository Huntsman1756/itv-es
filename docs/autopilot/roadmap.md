# Roadmap y esquema de datos de itv-es

## Ahora (01/01/2027)

Antes de proponer, comprueba la orden o la página de verdad: si ya funciona, no es una tarea.

**Ya hecho, no proponerlo:** v0.1, v0.3, v0.4 y v0.5: cálculo de plazos, tarifas con su norma, estaciones, comparador, MCP, visor web y paquete.

**Lo siguiente, por orden:**

1. Estaciones solo de fuentes oficiales (#63) y comparación honrada (#64).
2. Coordenadas de las estaciones que no las tienen, con un geocodificador oficial (CartoCiudad) y su procedencia.
3. Comunidades sin estaciones: Andalucía, Canarias, Baleares, Murcia, Ceuta y Melilla, solo con fuente oficial.
4. Plazos de más vehículos del RD 920/2017: caravanas, remolques, agrícolas y vehículos de alquiler.

Este documento define el alcance de las versiones `v0.1` a `v1.0`, el esquema
previsto de los datos publicados y los riesgos técnicos y legales. Las fuentes
oficiales están inventariadas en `docs/autopilot/fuentes.md`.

## 1. Alcance por versión

### v0.1 (Fase 1: datos y cálculo base)
- Recolector reproducible de estaciones ITV desde fuentes oficiales y
  directorio AECA-ITV de contraste, con deduplicación por dirección/coordenadas.
- Recolector de tarifas reguladas por comunidad y de la tasa DGT, con Madrid y
  Murcia marcadas como liberalizadas.
- Publicación de `estaciones.json` y `tarifas.json` con procedencia y fecha de
  captura por registro.
- CLI `itv` con: búsqueda de estaciones por código postal, municipio y
  coordenadas; cálculo de próxima ITV según el RD 920/2017; consulta de tarifas
  y comparativa con provincias vecinas; salida JSON por defecto y `--table`.
- Tests con fixtures grabados (sin red ni claves).

### v0.2 (calidad de datos y cobertura)
- Validación de cobertura por provincia y detección de huecos.
- Reglas de segunda inspección por comunidad con testado específico.
- Enlaces de cita previa verificados y marcado de estaciones sin enlace.
- Informe de frescura de datos (`capturado_en` por fuente).

### v0.3 (servidor MCP)
- Servidor MCP de solo lectura (`stdio` y `streamable-http`) con herramientas
  para estaciones, cálculo de plazos y tarifas.
- `server.json`, `SKILL.md` y `llms.txt` listos para copiar.

### v0.4 (visor web local)
- `itv web` en `127.0.0.1` sin dependencias pesadas: búsqueda, cálculo y
  comparativa visual de precios, escritorio y móvil, claro/oscuro.

### v0.5 (empaquetado y distribución)
- Instalación con `uv tool install` / `uvx` / `pip`, binario `itv` y `itv-mcp`.
- CI, lint, tests y documentación de uso.

### v1.0 (estabilidad)
- Esquema de datos congelado con versionado semántico y compatibilidad hacia
  atrás en la salida JSON y en las herramientas MCP.
- Cobertura completa de las 17 comunidades y de Ceuta y Melilla, con fuentes
  oficiales verificadas y fecha de captura recuperable.
- Publicación de releases reproducibles y guía de contribución de nuevas
  fuentes.

## 2. Esquema de datos previsto

### 2.1 `estaciones.json`

Contenedor:
```json
{
  "version": "0.1.0",
  "generado_en": "2026-12-31T00:00:00Z",
  "estaciones": []
}
```

Campos por estación (todos los registros incluyen `fuente_url` y `capturado_en`):
```json
{
  "id": "es-and-41001-001",
  "nombre": "ITV de ejemplo",
  "ccaa": "Andalucía",
  "provincia": "Sevilla",
  "municipio": "Sevilla",
  "direccion": "Calle de ejemplo, 1",
  "codigo_postal": "41001",
  "lat": 37.39058,
  "lon": -5.99287,
  "telefono": null,
  "operador": "Operador de ejemplo",
  "url_cita": "https://ejemplo.invalid/cita",
  "horario": null,
  "fuente": "Portal de datos abiertos de Andalucía",
  "fuente_url": "https://www.juntadeandalucia.es/datosabiertos/portal.html",
  "capturado_en": "2026-12-31"
}
```
- `id`: identificador estable generado por provincia/municipio/dirección o
  código del centro si existe; no se reasigna si cambia el orden de la fuente.
- `lat`/`lon`: opcionales (`null` si la fuente no publica coordenadas); si se
  geocodifica, conservar la fuente original en `fuente_url`.
- `url_cita`: `null` si la fuente no ofrece cita previa directa.
- `fuente_url` y `capturado_en`: obligatorios en cada registro para trazabilidad.

### 2.2 `tarifas.json`

Contenedor:
```json
{
  "version": "0.1.0",
  "generado_en": "2026-12-31T00:00:00Z",
  "tarifas": []
}
```

Campos por tarifa:
```json
{
  "id": "es-and-turismo-2026",
  "ccaa": "Andalucía",
  "provincia": null,
  "tipo_vehiculo": "turismo",
  "regimen": "regulado",
  "precio_inspeccion_eur": 0.0,
  "precio_segunda_inspeccion_eur": null,
  "tasa_dgt_eur": null,
  "periodo_validez_desde": "2026-01-01",
  "periodo_validez_hasta": null,
  "fuente": "Orden de precios ITV vigente",
  "fuente_url": "https://www.juntadeandalucia.es/boja/",
  "capturado_en": "2026-12-31"
}
```
- `regimen`: `"regulado"` o `"liberalizado"`. En Madrid y Murcia el precio es
  por estación; si no hay tarifa única oficial, el campo se deja `null` y se
  documenta en `fuente`/`fuente_url` que la tarifa es libre.
- `tasa_dgt_eur`: tasa fija estatal de la DGT cuando aplique; si se registra
  como fila independiente, usar `tipo_vehiculo: "tasa_dgt"`.
- `tipo_vehiculo`: `turismo`, `moto`, `furgoneta`, `camion`, `autocar`,
  `ciclomotor`, `remolque` u otros que publique la fuente.
- `fuente_url` y `capturado_en`: obligatorios en cada registro.

## 3. Volumen real estimado

Estimación inicial a validar en Fase 1 con la captura real:
- Estaciones ITV en España: **~500-600 centros** (orden de magnitud; el número
  exacto depende de la fuente autonómica y de la deduplicación).
- Tarifas: **19 territorios** (17 comunidades + Ceuta y Melilla), de los cuales
  Madrid y Murcia son liberalizados; con 5-8 tipos de vehículo por territorio
  regulado se esperan **~100-200 filas** de tarifas, más la tasa DGT.
- Normativa/plazos: conjunto pequeño de reglas codificadas en el motor, no un
  volcado masivo.

## 4. Riesgos técnicos y legales

- **Fragmentación de fuentes:** no existe un único dataset nacional completo;
  cada comunidad publica formatos, nombres de campo y frecuencias distintas.
  Mitigación: adaptadores por fuente y validación de esquema con fixtures.
- **Datos desactualizados o ausentes:** licencias y tarifas cambian por orden
  autonómica. Mitigación: `capturado_en`, `fuente_url` obligatorios y tests que
  fallan si un registro no los incluye.
- **HTML y PDF:** parte de las tarifas solo están en boletines oficiales o PDF.
  Mitigación: extracción conservadora con revisión de fixtures; no publicar
  importes sin fuente enlazada.
- **Geocodificación:** coordenadas incompletas o inconsistentes. Mitigación:
  marcar `null` cuando falten y no mezclar coordenadas de terceros sin indicar
  procedencia.
- **Límites de acceso y captchas:** se prohíbe scraping agresivo, elusión de
  captchas o bypass de controles. Mitigación: peticiones espaciadas, respeto de
  `robots.txt` y términos de uso, caché local de respuestas y fallback
  explícito si una fuente no publica el enlace.
- **Licencias:** la licencia varía por dataset; no se asume reutilización
  libre sin comprobarla. Mitigación: registrar licencia/condiciones en la ficha
  de fuente y citar atribución en la documentación del proyecto.
- **Datos personales o comerciales:** directorios de estaciones y tarifas deben
  limitarse a información institucional pública; no recolectar datos personales
  de empleados ni contenido no público.
