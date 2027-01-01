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
| Directorio de estaciones AECA-ITV | https://www.aeca-itv.com/la-itv/donde-pasar-la-itv/ | HTML/JS (mapa) | Continua, sin histórico público | Directorio de la asociación; uso personal informativo. No asumir licencia de reutilización masiva. |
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
portales de datos abiertos. El directorio de AECA-ITV no da licencia de
reutilización: no se usa para publicar registros nuevos.

Notas de extracción:
- No todas las comunidades publican un directorio completo de estaciones ITV en
  su portal de datos abiertos. Cuando no exista dataset, el recolector debe usar
  la fuente autonómica oficial de autorización de centros o el directorio de
  AECA-ITV como fuente secundaria de contraste, dejando `fuente_url` explícita y
  sin inventar registros.
- `datos.gob.es` agrega conjuntos de varias administraciones; conviene buscar
  por «ITV», «inspección técnica de vehículos» y «estaciones ITV», y conservar
  la URL canónica del dataset, no la del agregador.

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
