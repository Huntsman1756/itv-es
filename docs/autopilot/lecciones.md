# Lecciones de este repo

- 2026-12-31 (#18): Al integrar una fuente de datos externa, valida que los fixtures de test usen exactamente los nombres de campo reales de esa fuente antes de dar por buena la implementación.
- 2027-01-01 (#16): Antes de implementar funciones que leen campos por nombre, valida los fixtures de test contra la estructura real de los datos del repo (mismo conjunto de claves que el modelo o esquema)
- 2027-01-01 (#27): Si una tarea falla por un error transitorio (429 rate limit), reintenta en la siguiente ronda sin cambiar el enfoque y documenta el progreso en commits tempranos para no perder trabajo
- 2027-01-01 (#30): Cuando el issue exige un formato de entregable concreto (p. ej. informe con tabla y enumeración de casos no verificados), inclúyelo literalmente en la respuesta, no solo en el diff de datos
- 2027-01-01 (#43): Al tocar los imports de un punto de entrada ejecutable por módulo, comprueba que el bloque `if __name__ == "__main__":` sigue siendo válido ejecutándolo o pasando lint antes de informar éxito
- 2027-01-01 (#44): Cuando un test verifica contenido generado (descripciones, mensajes, textos), aserta propiedades semánticas del criterio de aceptación (p. ej. idioma español con marcadores concretos), no solo longitud o existencia
- 2027-01-01 (#8): Cuando el paquete no está en un registro público, referencia siempre el origen que controlas (Git/GitHub) en server.json y guías, y sincroniza las aserciones de los tests con ese mismo registro
- 2027-01-02 (#62): Al añadir validaciones nuevas más estrictas a un pipeline existente, ejecútalas primero contra el dataset publicado real del repo para comprobar que los datos actuales las cumplen antes de dar por correcta la implementación
- 2027-01-01 (#69): Al documentar licencias en cobertura.json, describe las condiciones reales de la fuente citada sin atribuir licencias (p. ej. CC BY del portal) que no amparan los registros publicados
- 2027-01-01 (#70): Cuando una respuesta web incluye metadatos derivados (p. ej. fuente_url común), calcúlalos sobre exactamente la misma lista que se serializa, no sobre otra variable
- 2027-01-02 (#64): Cuando cambies el contrato de salida de una función (nuevos campos o campos renombrados), actualiza a la vez todos los consumidores (CLI, MCP, web y tests) y ejecuta un caso real end-to-end antes de informar éxito
- 2027-01-02 (#77): Al reescribir JS embebido en PAGINA_HTML, no substituyas ni vacíes contenedores existentes del DOM que ya renderizan contenido en servidor; añade solo al contenedor de resultados propio
- 2027-01-02 (#84): Cuando añadas valores nuevos a un enum o dict del dominio (p. ej. TRAMOS), sincroniza a la vez help de CLI, docstrings MCP y README/SKILL/llms.txt usando exactamente las claves literales aceptadas, y añade un test que ejercite cada valor documentado
