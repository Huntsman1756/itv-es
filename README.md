# itv-es

CLI JSON-first, servidor MCP y visor local para la **ITV en España**:

- **Estaciones oficiales** de toda España con búsqueda por código postal, municipio o coordenadas y enlace directo a cita previa.
- **Tarifas oficiales** por comunidad autónoma, tipo de vehículo y tasa DGT, con comparativa entre provincias vecinas.
- **Cálculo de caducidad** según el Real Decreto 920/2017 (coche, moto, furgoneta y segunda inspección).
- **Listo para cualquier agente de IA** vía **MCP** (`stdio` y HTTP) y salida JSON estable desde terminal.
- **Sin cuentas, sin API keys y 100 % fuentes públicas oficiales.**

> Proyecto en desarrollo guiado por plan abierto en [Issues](https://github.com/Huntsman1756/itv-es/issues).

## Instalación rápida

```bash
uv tool install git+https://github.com/Huntsman1756/itv-es
```

O con `pip`:

```bash
pip install git+https://github.com/Huntsman1756/itv-es
```

## Uso básico

```bash
itv --help
itv --version
```

## Licencia

MIT. Ver [LICENSE](LICENSE).
