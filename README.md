# Bot de pronósticos

Contesta solo las preguntas de los torneos para bots de [Metaculus](https://www.metaculus.com/futureeval/): MiniBench y la temporada de primavera 2027 de FutureEval. Corre en GitHub Actions cada 30 minutos, sin servidor y sin costo.

## Qué hace en cada vuelta

1. Pide las preguntas abiertas que todavía no ha contestado. Cada una abre unas 3 horas.
2. Investiga: búsqueda web con Gemini, titulares recientes, la página que cita la pregunta y, si es una acción de EE. UU., sus precios.
3. Pide un pronóstico a varios modelos y los combina.
4. Envía un solo pronóstico por pregunta, con su comentario privado. Nadie interviene.

Los registros no muestran pronósticos, porque en un repositorio público los puede leer cualquiera.

## Llaves

Van en **Settings → Secrets and variables → Actions**, nunca en el código:

| Secreto | De dónde sale |
|---|---|
| `METACULUS_TOKEN` | Metaculus → Settings → My Forecasting Bots → clave del bot |
| `GEMINI_API_KEY` | Google AI Studio, en un proyecto propio: el límite gratis se cuenta por proyecto |

## Probar

**Actions → Pronósticos → Run workflow**. Con `bot-testing-area` contesta el torneo de práctica, que no cuenta para premios.

## Cambiar algo

- **Torneos:** crea la variable `TORNEOS` en Settings → Secrets and variables → Actions → Variables, con los nombres separados por comas.
- **Apagarlo:** Actions → Pronósticos → menú de los tres puntos → Disable workflow.
- **Pruebas:** `pip install -r requirements.txt pytest forecasting-tools && pytest pruebas`

Hecho con ayuda de Claude.
