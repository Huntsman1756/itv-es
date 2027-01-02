"""Página HTML del visor web local de itv-es (CSS y JS inline, sin recursos externos)."""

import html

from itv_es.core.estado import comunidades_excluidas, texto_no_incluida
from itv_es.core.segunda_inspeccion import REGLAS
from itv_es.data.tarifas import cargar_tarifas


def _filas_comunidades_excluidas() -> str:
    """Filas de las comunidades sin fuente oficial, con su motivo de cobertura."""
    return "\n".join(
        f"        <tr><td>{html.escape(e['comunidad'])}</td>"
        f"<td>{html.escape(texto_no_incluida(e))}</td></tr>"
        for e in comunidades_excluidas()
    )


def _filas_segunda_inspeccion() -> str:
    """Filas de la tabla de plazos de segunda inspección por comunidad."""
    nombres = {t["id"]: t["nombre"] for t in cargar_tarifas()["tarifas"]}
    ordenadas = sorted(REGLAS.values(), key=lambda r: nombres.get(r.comunidad, r.comunidad))
    return "\n".join(
        f"<tr><td>{html.escape(nombres.get(r.comunidad, r.comunidad))}</td>"
        f"<td>{r.plazo_grave_dias}</td><td>{r.plazo_muy_grave_dias}</td></tr>"
        for r in ordenadas
    )


def _celda_cita(estacion: dict) -> str:
    url = estacion.get("url_cita")
    if url:
        return (
            f'<a href="{html.escape(url)}" rel="noopener noreferrer" '
            f'target="_blank">Pedir cita</a>'
        )
    return '<span class="sin-cita">Sin cita previa directa</span>'


def listado_estaciones(estaciones: list[dict]) -> str:
    """Tabla de estaciones con teléfono y enlace de cita o marcado sin cita."""
    filas = []
    for e in estaciones:
        filas.append(
            "<tr>"
            f"<td>{html.escape(e.get('nombre') or '')}</td>"
            f"<td>{html.escape(e.get('municipio') or '')}</td>"
            f"<td>{html.escape(e.get('telefono') or '—')}</td>"
            f"<td>{_celda_cita(e)}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>Estación</th><th>Municipio</th>"
        "<th>Teléfono</th><th>Cita</th></tr></thead><tbody>"
        + "".join(filas)
        + "</tbody></table>"
    )


PAGINA_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>itv-es · visor web local</title>
<style>
:root {
  --bg: #f5f6f8; --surface: #ffffff; --text: #0f1720; --muted: #5f6b7a;
  --border: #dde2e8; --accent: #1f5fbf; --accent-soft: #edf2fa;
  --ok: #11703f; --warn: #855400; --bad: #b42318;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0c1016; --surface: #131a22; --text: #e7edf3; --muted: #8b98a7;
    --border: #273240; --accent: #5b9cf0; --accent-soft: rgba(91,156,240,.14);
    --ok: #57c98f; --warn: #e3b448; --bad: #f47b72;
  }
}
:root[data-theme="light"] {
  --bg: #f5f6f8; --surface: #ffffff; --text: #0f1720; --muted: #5f6b7a;
  --border: #dde2e8; --accent: #1f5fbf; --accent-soft: #edf2fa;
}
:root[data-theme="dark"] {
  --bg: #0c1016; --surface: #131a22; --text: #e7edf3; --muted: #8b98a7;
  --border: #273240; --accent: #5b9cf0; --accent-soft: rgba(91,156,240,.14);
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
}
header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 14px 24px; border-bottom: 1px solid var(--border); background: var(--surface);
}
header h1 { font-size: 18px; margin: 0; }
main { max-width: 1200px; margin: 0 auto; padding: 24px; }
section { margin-bottom: 40px; }
h2 { font-size: 18px; margin: 0 0 12px; }
form { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; }
label { display: flex; flex-direction: column; font-size: 12.5px; color: var(--muted); gap: 4px; }
input, select {
  min-height: 38px; padding: 6px 10px; border: 1px solid var(--border);
  border-radius: 6px; background: var(--surface); color: var(--text); font: inherit;
}
button {
  min-height: 38px; padding: 0 14px; border: 1px solid var(--border); border-radius: 6px;
  background: var(--surface); color: var(--text); font: inherit; cursor: pointer;
}
button.primary { background: var(--accent); color: #ffffff; border-color: var(--accent); }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.resultado { margin-top: 14px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
th { color: var(--muted); font-weight: 600; }
.src { color: var(--muted); font-size: 12px; margin-top: 8px; }
.aviso { color: var(--warn); }
.sin-cita { color: var(--warn); font-size: 12px; }
a { color: var(--accent); }
@media (max-width: 480px) {
  header { padding: 12px 16px; }
  main { padding: 16px; }
  form { flex-direction: column; align-items: stretch; }
  input, select, button { width: 100%; font-size: 16px; }
}
</style>
</head>
<body>
<header>
  <h1>itv-es · visor web local</h1>
  <button type="button" id="tema" aria-label="Cambiar tema claro u oscuro">Tema</button>
</header>
<main>
  <section id="bloque-cuando">
    <h2>¿Cuándo me toca la ITV?</h2>
    <form id="form-cuando">
      <label for="matricula">Matrícula
        <input id="matricula" name="matricula" type="text" autocomplete="off" placeholder="1234ABC" required>
      </label>
      <label for="fecha-matriculacion">Fecha de matriculación
        <input id="fecha-matriculacion" name="fecha_matriculacion" type="date" required>
      </label>
      <label for="tipo-vehiculo">Tipo de vehículo
        <select id="tipo-vehiculo" name="tipo_vehiculo">
          <option value="turismo">Turismo</option>
          <option value="motocicleta">Motocicleta</option>
          <option value="furgoneta">Furgoneta</option>
          <option value="caravana">Caravana</option>
          <option value="remolque">Remolque</option>
          <option value="agricola">Agrícola</option>
          <option value="alquiler">Alquiler</option>
        </select>
      </label>
      <label for="fecha-ultima">Última ITV (opcional)
        <input id="fecha-ultima" name="fecha_ultima_itv" type="date">
      </label>
      <button type="submit" class="primary">Calcular</button>
    </form>
    <div class="resultado" id="resultado-cuando" role="status" aria-live="polite"></div>
  </section>

  <section id="bloque-estaciones">
    <h2>Estaciones cercanas</h2>
    <form id="form-estaciones">
      <label for="consulta-estacion">Provincia o municipio
        <input id="consulta-estacion" name="provincia" type="text" autocomplete="off" placeholder="Valencia" required>
      </label>
      <button type="submit" class="primary">Buscar estaciones</button>
    </form>
    <div class="resultado" id="resultado-estaciones" role="status" aria-live="polite"></div>
    <div id="bloque-listado-estaciones">
{{LISTADO_ESTACIONES}}
    </div>
  </section>

  <section id="bloque-comparar">
    <h2>Comparador de tarifas</h2>
    <form id="form-comparar">
      <label for="provincia-comparar">Provincia
        <input id="provincia-comparar" name="provincia" type="text" autocomplete="off" placeholder="Valencia" required>
      </label>
      <label for="tipo-comparar">Tipo de vehículo
        <select id="tipo-comparar" name="tipo_vehiculo">
          <option value="turismo_gasolina">Turismo gasolina</option>
          <option value="turismo_diesel">Turismo diésel</option>
          <option value="turismo_electrico">Turismo eléctrico</option>
          <option value="moto">Moto</option>
          <option value="ciclomotor">Ciclomotor</option>
          <option value="furgoneta">Furgoneta</option>
        </select>
      </label>
      <button type="submit" class="primary">Comparar</button>
    </form>
    <div class="resultado" id="resultado-comparar" role="status" aria-live="polite"></div>
  </section>

  <section id="bloque-estaciones-excluidas">
    <h2>Comunidades sin fuente oficial de estaciones</h2>
    <p class="src">Estas comunidades no se publican: no hay listado oficial reutilizable.</p>
    <table>
      <thead>
        <tr><th>Comunidad</th><th>Estado</th></tr>
      </thead>
      <tbody>
{{FILAS_COMUNIDADES_EXCLUIDAS}}
      </tbody>
    </table>
  </section>

  <section id="bloque-segunda-inspeccion">
    <h2>Reglas de segunda inspección por comunidad</h2>
    <table>
      <thead>
        <tr><th>Comunidad</th><th>Defectos graves (días)</th><th>Defectos muy graves (días)</th></tr>
      </thead>
      <tbody>
{{FILAS_SEGUNDA_INSPECCION}}
      </tbody>
    </table>
  </section>
</main>
<script>
(function () {
  var raiz = document.documentElement;
  document.getElementById("tema").addEventListener("click", function () {
    var actual = raiz.getAttribute("data-theme");
    var oscuro = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    var siguiente = actual ? (actual === "dark" ? "light" : "dark") : (oscuro ? "light" : "dark");
    raiz.setAttribute("data-theme", siguiente);
  });

  function el(tag, texto) {
    var nodo = document.createElement(tag);
    if (texto !== undefined) nodo.textContent = texto;
    return nodo;
  }

  function enlace(texto, url) {
    var a = el("a", texto);
    a.href = url;
    a.rel = "noopener noreferrer";
    a.target = "_blank";
    return a;
  }

  function fallo(contenedor, mensaje) {
    contenedor.textContent = "";
    contenedor.appendChild(el("p", mensaje));
  }

  document.getElementById("form-cuando").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var datos = new URLSearchParams(new FormData(ev.target));
    var cont = document.getElementById("resultado-cuando");
    fetch("/api/cuando?" + datos.toString())
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, datos: j }; }); })
      .then(function (res) {
        if (!res.ok) { fallo(cont, res.datos.error || "Error al calcular"); return; }
        cont.textContent = "";
        cont.appendChild(el("p", "Próxima ITV: " + res.datos.fecha_proxima + " (" + res.datos.estado + ")"));
        var pie = el("p", "Fuente oficial");
        pie.className = "src";
        pie.appendChild(document.createTextNode(": "));
        pie.appendChild(enlace(res.datos.fuente_url, res.datos.fuente_url));
        cont.appendChild(pie);
      })
      .catch(function () { fallo(cont, "No se pudo consultar el servidor local"); });
  });

  document.getElementById("form-estaciones").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var datos = new URLSearchParams(new FormData(ev.target));
    var cont = document.getElementById("resultado-estaciones");
    fetch("/api/estaciones?" + datos.toString())
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, datos: j }; }); })
      .then(function (res) {
        if (!res.ok) { fallo(cont, res.datos.error || "Error en la búsqueda"); return; }
        cont.textContent = "";
        if (res.datos.no_incluida) { cont.appendChild(el("p", res.datos.no_incluida.texto)); return; }
        if (!res.datos.estaciones.length) { cont.appendChild(el("p", "Sin estaciones para esa consulta")); return; }
        var tabla = el("table");
        var cab = el("tr");
        ["Estación", "Municipio", "Teléfono", "Cita"].forEach(function (t) { cab.appendChild(el("th", t)); });
        tabla.appendChild(cab);
        res.datos.estaciones.forEach(function (e) {
          var fila = el("tr");
          fila.appendChild(el("td", e.nombre || ""));
          fila.appendChild(el("td", e.municipio || ""));
          fila.appendChild(el("td", e.telefono || "—"));
          var td = el("td");
          if (e.enlace_cita) td.appendChild(enlace("Pedir cita", e.enlace_cita));
          else {
            var sinCita = el("span", "Sin cita previa directa");
            sinCita.className = "sin-cita";
            td.appendChild(sinCita);
          }
          fila.appendChild(td);
          tabla.appendChild(fila);
        });
        cont.appendChild(tabla);
      })
      .catch(function () { fallo(cont, "No se pudo consultar el servidor local"); });
  });

  document.getElementById("form-comparar").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var datos = new URLSearchParams(new FormData(ev.target));
    var cont = document.getElementById("resultado-comparar");
    fetch("/api/comparar?" + datos.toString())
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, datos: j }; }); })
      .then(function (res) {
        if (!res.ok) { fallo(cont, res.datos.error || "Error al comparar"); return; }
        var d = res.datos;
        cont.textContent = "";
        var resumen = "Precio local: " + (d.precio_local == null ? "—" : d.precio_local + " €");
        if (d.ahorro_estimado != null) resumen += " · Ahorro estimado: " + d.ahorro_estimado + " €";
        cont.appendChild(el("p", resumen));
        if (d.explicacion) {
          var aviso = el("p", d.explicacion);
          aviso.className = "aviso";
          cont.appendChild(aviso);
        }
        function tablaVecinas(titulo, filas) {
          if (!filas || !filas.length) return;
          cont.appendChild(el("p", titulo));
          var tabla = el("table");
          var cab = el("tr");
          ["Provincia", "Precio", "Ahorro"].forEach(function (t) { cab.appendChild(el("th", t)); });
          tabla.appendChild(cab);
          filas.forEach(function (v) {
            var fila = el("tr");
            fila.appendChild(el("td", v.provincia));
            fila.appendChild(el("td", v.precio == null ? "—" : v.precio + " €"));
            fila.appendChild(el("td", v.ahorro == null ? "—" : v.ahorro + " €"));
            tabla.appendChild(fila);
          });
          cont.appendChild(tabla);
        }
        tablaVecinas("Vecinas más baratas", d.vecinas);
        tablaVecinas("Vecinas más caras", d.vecinas_mas_caras);
        var pie = el("p", "Fuente oficial");
        pie.className = "src";
        pie.appendChild(document.createTextNode(": "));
        pie.appendChild(enlace(d.fuente_url, d.fuente_url));
        cont.appendChild(pie);
      })
      .catch(function () { fallo(cont, "No se pudo consultar el servidor local"); });
  });
})();
</script>
</body>
</html>
"""
PAGINA_BASE = PAGINA_HTML.replace(
    "{{FILAS_SEGUNDA_INSPECCION}}", _filas_segunda_inspeccion()
).replace("{{FILAS_COMUNIDADES_EXCLUIDAS}}", _filas_comunidades_excluidas())
PAGINA_HTML = PAGINA_BASE.replace("{{LISTADO_ESTACIONES}}", "")


def pagina_estaciones(estaciones: list[dict]) -> str:
    return PAGINA_BASE.replace("{{LISTADO_ESTACIONES}}", listado_estaciones(estaciones))


def pagina_con_cita(estaciones: list[dict]) -> str:
    con_cita = [e for e in estaciones if e.get("url_cita")]
    return PAGINA_BASE.replace(
        "{{LISTADO_ESTACIONES}}",
        "<h2>Cita previa</h2>\n" + listado_estaciones(con_cita),
    )
