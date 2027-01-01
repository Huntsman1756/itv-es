Recorte real de estaciones ITV de España (fuente AECA-ITV).

Fuente: directorio «Dónde pasar la ITV» de AECA-ITV (www.aeca-itv.com),
        listado en docs/autopilot/fuentes.md.
URL del índice:
        https://www.aeca-itv.com/la-itv/donde-pasar-la-itv/
URL de las fichas (una por estación):
        https://www.aeca-itv.com/map-location/<slug>/
Fecha de captura: 2027-01-01

indice.html: recorte continuo del HTML real del índice. Se conservan, sin
        modificar, unos 2.000 caracteres anteriores y 1.200 posteriores al
        arreglo JavaScript de marcadores de MapifyPro y 8 entradas reales de
        ese arreglo (el índice publica 436); el resto de la página y los demás
        marcadores se eliminan por tamaño.
fichas.html: los 8 bloques <script type="application/ld+json" ...> reales de
        las páginas de estación de esos mismos 8 marcadores, copiados sin
        modificar (una línea por bloque); el resto de cada página se elimina
        por tamaño.

Estaciones recortadas (slug -> comunidad):
        itv-o-carballino, itv-tambre (Galicia)
        itv-itvasa-pruvia-llanera (Asturias)
        itv-maliano, itv-itevelesa-los-corrales-de-buelna (Cantabria)
        itv-zarautz (País Vasco)
        itv-huarte (Navarra)
        itv-iteverfisa-logrono (La Rioja)
Se incluyen a propósito itv-zarautz e itv-huarte (sin addressRegion) e
        itv-maliano (addressRegion publicado erróneo) para cubrir los casos
        límite de la normalización de provincia.
