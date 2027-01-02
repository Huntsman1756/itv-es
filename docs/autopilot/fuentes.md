# Inventario de fuentes oficiales de la ITV en España (Fase 0)

Fecha de inventario: 2026-12-31. Este documento lista las fuentes oficiales o
institucionales que se usarán en `itv-es` para estaciones, tarifas y normativa.
No es una autorización para scrapear: cada recolector de Fase 1 debe respetar
`robots.txt`, términos de uso, límites de peticiones y la licencia concreta de
cada conjunto de datos.

## 1. Estaciones ITV

| Fuente | URL | Formato | Frecuencia | Licencia / reutilización |
| --- | --- | --- | --- | --- |
| Catálogo de datos abiertos del Gobierno de España (`datos.gob.es`) | https://datos.gob.es/es/catalogo/conjuntos-datos | HTML, API JSON/XML | Variable según dataset | Variable por conjunto; gran parte CC-BY 4.0 o similar. Verificar la licencia de cada ficha. |
| API del catálogo `datos.gob.es` | https://datos.gob.es/apidata/catalog/dataset | JSON/XML | Bajo demanda | Sujeta al aviso legal y a la licencia del dataset enlazado. |
| DGT (información general y datos abiertos) | https://www.dgt.es/inicio/ | HTML | Puntual/variable | Aviso legal de la DGT; sin licencia abierta general presumida. |
| Directorio de estaciones AECA-ITV | https://www.aeca-itv.com/la-itv/donde-pasar-la-itv/ | HTML/JS (mapa) | Continua, sin histórico público | **Retirada como fuente de estaciones**: sin licencia de reutilización; no se usa para publicar registros. |
| Portal de datos abiertos de Andalucía | https://www.juntadeandalucia.es/datosabiertos/portal.html | HTML, CSV/JSON | Variable | Según ficha del dataset (habitualmente reutilización abierta). |
| Portal de datos abiertos de Aragón | https://opendata.aragon.es/ | HTML, CSV/JSON/RDF | Variable | Según ficha del dataset. |
| Portal de datos abiertos de Canarias | https://datos.canarias.es/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Portal de datos abiertos de Castilla-La Mancha | https://datosabiertos.castillalamancha.es/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Portal de datos abiertos de Castilla y León | https://datosabiertos.jcyl.es/ | HTML, CSV/JSON/XML | Variable | Según ficha del dataset. |
| Portal de transparencia y datos abiertos de Cataluña | https://analisi.transparenciacatalunya.cat/ | HTML, CSV/JSON/API Socrata | Variable | Según ficha del dataset. |
| Portal de datos abiertos de la Generalitat Valenciana | https://dadesobertes.gva.es/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Portal de datos abiertos de Galicia | https://abertos.xunta.gal/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Portal de datos abiertos de la Comunidad de Madrid | https://datos.comunidad.madrid/ | HTML, CSV/JSON/XML | Variable | Según ficha del dataset. |
| Portal de datos abiertos de la Región de Murcia | https://datosabiertos.regiondemurcia.es/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Open Data Euskadi | https://opendata.euskadi.eus/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Portal de datos abiertos de las Illes Balears | https://dadesobertes.caib.es/ | HTML, CSV/JSON | Variable | Según ficha del dataset. |
| Portal de transparencia del Principado de Asturias | https://transparencia.asturias.es/ | HTML, CSV/PDF | Variable | Según ficha del dataset. |
| ITV CyL | https://analisis.datosabiertos.jcyl.es/explore/dataset/centros-de-inspeccion-tecnica-de-vehiculos-en-castilla-y-leon/ | CSV | Variable | CC BY 4.0 |
| ITV CLM | https://datosabiertos.castillalamancha.es/conjunto-datos/estaciones-de-itv-autorizadas-en-el-territorio-de-castilla-la-mancha | CSV/XLSX | 2026 | CC BY-SA 3.0 ES |
| ITV Aragón | https://www.aragon.es/itv/directorio-de-estaciones | HTML | 2025 | CC BY 4.0 |
| ITV Madrid | https://www.comunidad.madrid/industria/inspeccion-tecnica-vehiculos-itv | HTML | Variable | Reutilización según aviso legal |
| ITV Cataluña (7dyp-y4dd) | https://analisi.transparenciacatalunya.cat/api/v3/views/7dyp-y4dd/export.csv?accessType=DOWNLOAD | CSV/JSON Socrata | Variable | Condiciones de uso de los datos abiertos de la Generalitat (ficha Socrata: «See Terms of Use», atribución Departament d'Empresa i Treball) |
| ITV Comunitat Valenciana (tmv-est-itv) | https://dadesobertes.gva.es/dataset/f5b0a27c-0ae5-41a4-93bb-d18ea34243ec | CSV/JSON | Variable | CC BY (Creative Commons Attribution) |
| ITV Extremadura | https://www.juntaex.es/documents/77055/5801338/Estaciones_ITV.xlsx | XLSX | Variable | Documento oficial de la Junta de Extremadura; no declara licencia de reutilización |

Fuentes descartadas en la captura del 2027-01-01 (se publican en `cobertura.json`
como ausentes con su motivo): Andalucía, Región de Murcia, Canarias, Illes Balears,
Ceuta y Melilla no ofrecen listado oficial reutilizable de estaciones en sus
portales de datos abiertos. El directorio de AECA-ITV queda retirado como fuente
de estaciones por no dar licencia de reutilización: no se usa para publicar
registros, ni nuevos ni existentes (ver 1.1).

### 1.1 Comunidades que salían de AECA-ITV (consulta 2027-01-01)

Consulta hecha el 2027-01-01 sobre los catálogos y portales oficiales: catálogo
de `datos.gob.es`, portal de datos abiertos de la comunidad y portal
autonómico de industria. La referencia a AECA-ITV como fuente de estas seis
comunidades queda retirada.

| Comunidad | Fuente oficial | URL | Fecha de consulta | Condiciones de uso |
| --- | --- | --- | --- | --- |
| Asturias | ITVASA (empresa pública del Principado de Asturias): estaciones de ITV | https://itvasa.es/pl_estaciones.html | 2027-01-01 | Página oficial sin condiciones de reutilización declaradas; no apta para republicar |
| Cantabria | Gobierno de Cantabria, D.G. de Industria: contacto ITV | https://dgicc.cantabria.es/web/direccion-general-industria/contacto-itv | 2027-01-01 | Portal con licencia CC BY 3.0 ES, pero sin listado de estaciones publicado |
| Galicia | Xunta de Galicia, Abert@s: Estacións de Inspección Técnica de Vehículos (ITV) | https://abertos.xunta.gal/catalogo/territorio-vivienda-transporte/-/dataset/0304/estacions-inspeccion-tecnica-vehiculos | 2027-01-01 | CC BY-SA 4.0; dataset reutilizable (26 estaciones, actualizado 13-10-2025) |
| La Rioja | Gobierno de La Rioja, Dato Abierto: Estaciones ITV autorizadas | https://datos.gob.es/es/catalogo/a17002943-estaciones-itv-autorizadas | 2027-01-01 | CC BY 4.0; dataset reutilizable (ficha https://web.larioja.org/dato-abierto/datoabierto?n=opd-1089, actualizado 16-06-2024) |
| Navarra | Gobierno de Navarra: Inspección técnica de vehículos (ITV) | https://www.navarra.es/es/tramites/on/-/line/Tramites-vehiculos-ITV | 2027-01-01 | Página oficial sin condiciones de reutilización declaradas; no hay dataset de estaciones en Open Data Navarra |
| País Vasco | Gobierno Vasco: Inspección técnica de vehículos, listado de estaciones | https://www.euskadi.eus/gobierno-vasco/-/inspeccion-tecnica-de-vehiculos/ | 2027-01-01 | Página oficial sin condiciones de reutilización declaradas; no hay dataset de estaciones en Open Data Euskadi |

Resultado: solo Galicia y La Rioja publican un conjunto de datos oficial
reutilizable de estaciones ITV. Asturias, Cantabria, Navarra y País Vasco no
publican listado reutilizable: su única fuente oficial es una página
informativa sin condiciones de reutilización declaradas, así que no se puede
republicar. Con la parte 2 de #63, `estaciones.json` rehace Galicia (26
registros, CSV de Abert@s) y La Rioja (8 registros, WFS/IDErioja) desde esas
fuentes oficiales y retira por completo Asturias, Cantabria, Navarra y País
Vasco, que quedan en `cobertura.json` con `incluida: false` y su motivo.

Notas de extracción:
- No todas las comunidades publican un directorio completo de estaciones ITV en
  su portal de datos abiertos. Cuando no exista dataset, la comunidad no se
  publica: no se usa el directorio de AECA-ITV (retirado) ni se inventan
  registros.
- `datos.gob.es` agrega conjuntos de varias administraciones; conviene buscar
  por «ITV», «inspección técnica de vehículos» y «estaciones ITV», y conservar
  la URL canónica del dataset, no la del agregador.

### 1.2 Fuentes oficiales para las comunidades sin cobertura (parte 1 de #88)

Entradas nuevas para las seis comunidades sin listado reutilizable en su portal
de datos abiertos. Cada cargador de `src/itv_es/data/estaciones.py` lee una de
estas fuentes y sus fixtures se graban en el formato real indicado, sin red.

| Comunidad | Fuente oficial | URL | Formato | Fecha de consulta | Condiciones de uso |
| --- | --- | --- | --- | --- | --- |
| Andalucía | Veiasa (Junta de Andalucía): estaciones fijas | https://www.veiasa.es/itv/estaciones-itv/estaciones-fijas | HTML con GeoJSON incrustado | 2027-01-01 | Página oficial de la empresa pública; sin licencia de reutilización declarada |
| Canarias | Gobierno de Canarias, D.G. de Industria: estaciones ITV | https://www.gobiernodecanarias.org/industria/temas/itv/Estaciones_ITV/itv_canarias.json | JSON | 2027-01-01 | Portal oficial del Gobierno de Canarias |
| Illes Balears | Consell de Mallorca: Servei d'ITV, fichas de estación | https://www.conselldemallorca.es/itv | HTML | 2027-01-01 | Página oficial del Consell de Mallorca |
| Región de Murcia | Región de Murcia (MUI): listado de estaciones ITV autorizadas | https://mui.carm.es/web/mui/listado-de-estaciones-itv-autorizadas | HTML | 2027-01-01 | Página oficial de la CARM |
| Ceuta | Itevelesa (operador de las estaciones ITV de Ceuta) | https://www.itevelesa.com/es/nuestras-estaciones/itv-ceuta | HTML con JSON-LD | 2027-01-01 | Operador oficial de las estaciones de Ceuta |
| Melilla | Ivesur (operador de las estaciones ITV de Melilla) | https://melilla.ivesur.es/?page_id=247 | HTML | 2027-01-01 | Operador oficial de las estaciones de Melilla |

## 2. Tarifas oficiales

Régimen general: las tarifas de inspección se fijan por cada comunidad
autónoma (o ciudad autónoma) dentro del marco del Real Decreto 920/2017 y de la
normativa de tasas y precios públicos aplicable. La Comunidad de Madrid y la
Región de Murcia tienen el régimen **liberalizado**: los precios los fijan las
entidades de inspección, con obligación de publicidad de tarifas; no existe una
tarifa única oficial por vehículo y el dato debe marcarse como
`regimen: "liberalizado"` y tomarse de la estación o de su listado público.

### 2.1 Tasa estatal de la DGT

| Fuente | URL | Formato | Frecuencia | Licencia |
| --- | --- | --- | --- | --- |
| DGT - tasas y precios públicos | https://www.dgt.es/nuestros-servicios/tasas/ | HTML/PDF | Cuando cambia la norma presupuestaria | Aviso legal de la DGT |

La tasa fija de la DGT (anotación de la inspección en el Registro de Vehículos)
se captura aparte de la tarifa autonómica, con su propio `fuente_url` y
`capturado_en`. No se hardcodea el importe: se lee de la fuente oficial.

### 2.2 Tarifas por comunidad y ciudad autónoma

La fuente primaria de cada tarifa regulada es la disposición publicada en el
boletín oficial de la comunidad y, cuando exista, la página de precios de la
consejería competente. Los enlaces siguientes son los portales oficiales o
boletines donde localizar la tarifa vigente.

| Territorio | Régimen | Fuente oficial (boletín/portal) | Formato | Frecuencia |
| --- | --- | --- | --- | --- |
| Andalucía | Regulado | https://www.juntadeandalucia.es/boja/ · https://www.juntadeandalucia.es/ | HTML/PDF | Al cambiar la orden de precios |
| Aragón | Regulado | https://www.aragon.es/ | HTML/PDF | Al cambiar la orden de precios |
| Asturias | Regulado | https://sede.asturias.es/bopa · https://www.asturias.es/ | HTML/PDF | Al cambiar la resolución de precios |
| Illes Balears | Regulado | https://www.caib.es/eboibfront/ · https://www.caib.es/ | HTML/PDF | Al cambiar la disposición de precios |
| Canarias | Regulado | https://www.gobiernodecanarias.org/ | HTML/PDF | Al cambiar la orden de precios |
| Cantabria | Regulado | https://boc.cantabria.es/ · https://www.cantabria.es/ | HTML/PDF | Al cambiar la orden de precios |
| Castilla-La Mancha | Regulado | https://docm.castillalamancha.es/ | HTML/PDF | Al cambiar la orden de precios |
| Castilla y León | Regulado | https://bocyl.jcyl.es/ | HTML/PDF | Al cambiar la orden de precios |
| Cataluña | Regulado | https://dogc.gencat.cat/ | HTML/PDF | Al cambiar la orden de precios |
| Comunitat Valenciana | Regulado | https://dogv.gva.es/ | HTML/PDF | Al cambiar la orden de precios |
| Extremadura | Regulado | https://doe.juntaex.es/ | HTML/PDF | Al cambiar la orden de precios |
| Galicia | Regulado | https://www.xunta.gal/dog/ | HTML/PDF | Al cambiar la orden de precios |
| La Rioja | Regulado | https://www.larioja.org/ | HTML/PDF | Al cambiar la orden de precios |
| Navarra | Regulado | https://www.navarra.es/ | HTML/PDF | Al cambiar la orden de precios |
| País Vasco | Regulado | https://www.euskadi.eus/ | HTML/PDF | Al cambiar la orden de precios |
| Ceuta | Regulado | https://www.ceuta.es/ | HTML/PDF | Al cambiar la orden de precios |
| Melilla | Regulado | https://www.melilla.es/ | HTML/PDF | Al cambiar la orden de precios |
| Comunidad de Madrid | **Liberalizado** | https://www.comunidad.madrid/ · https://www.bocm.es/ | HTML/PDF | Tarifas por estación; revisar publicidad de precios |
| Región de Murcia | **Liberalizado** | https://www.carm.es/ · https://www.borm.es/ | HTML/PDF | Tarifas por estación; revisar publicidad de precios |

Cada fila de `tarifas.json` debe guardar la norma o página concreta de la que
salió el importe (`fuente_url`), la fecha de captura (`capturado_en`) y el
régimen (`regulado`/`liberalizado`). En Madrid y Murcia no se debe publicar un
precio único autonómico si no existe en la fuente.

## 3. Normativa y plazos

| Norma | URL | Formato | Uso |
| --- | --- | --- | --- |
| Real Decreto 920/2017, de 23 de octubre, por el que se regula la inspección técnica de vehículos | https://www.boe.es/buscar/act.php?id=BOE-A-2017-12841 | HTML (consolidado), PDF | Periodos de inspección (art. 7 y anexo I), segunda inspección, régimen de precios y obligaciones. |
| Real Decreto 750/2022, de 13 de septiembre, que modifica el RD 920/2017 | https://www.boe.es/buscar/act.php?id=BOE-A-2022-14968 | HTML | Modificaciones de artículo 3 y anexo I vigentes. |
| BOE - legislación consolidada | https://www.boe.es/buscar/legislacion.php | HTML | Búsqueda de normas estatales y autonómicas citadas. |

Plazos y reglas de segunda inspección:
- La periodidad de inspección se deriva del RD 920/2017 (antigüedad y tipo de
  vehículo), con cómputo desde la fecha de matriculación o de la última
  inspección favorable.
- La regla de segunda inspección (plazo para subsanar defectos y fecha de nueva
  inspección) se aplica según el RD 920/2017 y la instrucción/orden de cada
  comunidad; cuando una comunidad fije un plazo distinto o una tasa específica
  de segunda inspección, debe registrarse con su `fuente_url` autonómica.
- La normativa de reutilización de información del sector público (Ley 37/2007)
  aplica a los documentos y datos reutilizables; no ampara la elusión de
  controles técnicos, captchas ni límites de acceso.
