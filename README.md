# Bot de pronósticos

Contesta solo las preguntas de los torneos para bots de [Metaculus](https://www.metaculus.com/futureeval/): MiniBench y la temporada de primavera 2027 de FutureEval. Corre en GitHub Actions cada 20 minutos (GitHub se salta algunas vueltas), sin servidor y sin costo.

## Qué hace en cada vuelta

1. Pide las preguntas abiertas que todavía no ha contestado. Cada una abre unas 3 horas.
2. Un modelo ligero decide qué buscar. Luego consulta al mismo tiempo:
   - búsqueda web con Gemma (si el modelo contesta sin fuentes, no se usa);
   - series oficiales de FRED y subastas del Tesoro de EE. UU., con cuánto suelen moverse en el plazo que falta;
   - noticias (GDELT y el portal de sucesos de Wikipedia), la página que cita la pregunta y Wikipedia.
   Si la búsqueda web está saturada y queda tiempo, espera a la siguiente vuelta.
3. Pide un pronóstico a varios modelos de Gemini a la vez y los combina.
4. Envía un solo pronóstico por pregunta, con su comentario privado. Nadie interviene.

Si un modelo o una página no contesta, sigue con lo demás. Los registros no muestran pronósticos, porque en un repositorio público los puede leer cualquiera.

## Llaves

Van en **Settings → Secrets and variables → Actions**, nunca en el código:

| Secreto | De dónde sale |
|---|---|
| `METACULUS_TOKEN` | Metaculus → Settings → My Forecasting Bots → clave del bot |
| `GEMINI_API_KEY` | Google AI Studio, en un proyecto propio: el límite gratis se cuenta por proyecto |
| `TAVILY_API_KEY` | Opcional. [tavily.com](https://www.tavily.com), plan gratis de 1,000 consultas al mes: búsqueda web cuando la de Google está saturada |

## Probar

**Actions → Pronósticos → Run workflow**:

- `torneos`: con `bot-testing-area` contesta el torneo de práctica, que no cuenta para premios.
- `mostrar`: enseña el pronóstico y el razonamiento, solo en el torneo de práctica.
- `diagnostico`: `fuentes` revisa las páginas de datos; `modelos` revisa los modelos, pero gasta peticiones del día (hay 20 por modelo).
- `retirar`: retira el pronóstico de las preguntas que indiques.
- `cadena`: al terminar, pide la vuelta siguiente en 25 minutos, y así una tras otra.

## Cambiar algo

- **Regla del torneo:** no se puede ajustar el bot para una pregunta que ya está abierta, ni ver su pronóstico y repetirlo. Los cambios se prueban en `bot-testing-area`.
- **Torneos:** crea la variable `TORNEOS` en Settings → Secrets and variables → Actions → Variables, con los nombres separados por comas.
- **Relevo:** GitHub no siempre dispara el horario. Por eso cada vuelta deja en espera a la siguiente: el entorno `espera` (Settings → Environments) tiene un temporizador de 25 minutos que no ocupa ninguna máquina. Para arrancar la cadena a mano, marca `cadena` en Run workflow.
- **Apagarlo:** Actions → Pronósticos → menú de los tres puntos → Disable workflow. Detiene el horario y el relevo.
- **Pruebas:** `pip install -r requirements.txt pytest forecasting-tools && pytest pruebas`

Hecho con ayuda de Claude.
