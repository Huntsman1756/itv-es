# itv-es

CLI JSON-first para la **ITV en España**, con los datos empaquetados en el propio paquete.
Sin cuentas ni API keys.

> Proyecto en desarrollo guiado por plan abierto en [Issues](https://github.com/Huntsman1756/itv-es/issues).

## Instalación

El paquete **no está publicado en PyPI**: se instala desde Git con `uvx`:

```bash
uvx --from git+https://github.com/Huntsman1756/itv-es itv --version
uvx --from git+https://github.com/Huntsman1756/itv-es itv tarifas castilla-la-mancha
```

## Ya funciona

```bash
itv --version
itv tarifas <comunidad>      # p. ej. itv tarifas cataluna
```

- `itv --version`: nombre y versión del paquete en JSON.
- `itv tarifas <comunidad>`: tarifa por tipo de vehículo y tasa DGT de una comunidad
  autónoma (identificador o nombre, con o sin tildes). Los importes se contrastaron con
  el PDF de tarifas de ITV de **AECA-ITV** (asociación del sector), de **abril de 2025**;
  cada entrada cita además su boletín o disposición oficial de referencia. No es una
  fuente pública oficial centralizada, así que conviene verificar el importe en la
  referencia citada antes de darlo por definitivo.

## En preparación

Todavía no disponible; estas piezas están planificadas en [Issues](https://github.com/Huntsman1756/itv-es/issues):

- **Estaciones**: catálogo de estaciones ITV con búsqueda por código postal, municipio o
  coordenadas y enlace a cita previa.
- **Cuándo toca**: cálculo de caducidad según el Real Decreto 920/2017 (coche, moto,
  furgoneta y segunda inspección).
- **MCP**: servidor MCP (`stdio` y HTTP) para agentes de IA.
- **Visor**: visor local de los datos.

## Licencia

MIT. Ver [LICENSE](LICENSE).
