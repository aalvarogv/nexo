# Nexo

[![Test Docker Compose](../../actions/workflows/test-docker-compose.yml/badge.svg)](../../actions/workflows/test-docker-compose.yml)
[![Test Backend](../../actions/workflows/test-backend.yml/badge.svg)](../../actions/workflows/test-backend.yml)

Nexo es un dashboard personal diario que centraliza agenda, correo, tareas y tiempo en un solo sitio. Se puede instalar como PWA en iPhone y usar desde cualquier ordenador.

También es un proyecto de portfolio: la calidad del código, la estructura, la documentación y el historial de commits importan tanto como las funcionalidades.

## Estado

En desarrollo temprano. El proyecto se construye de forma incremental, unas pocas horas a la semana, siguiendo la hoja de ruta de más abajo.

## Funcionalidades planeadas

### v1 — primera versión útil
- **Hoy**: eventos de hoy, tareas pendientes, correo importante y tiempo de un vistazo.
- **Agenda**: sincronización bidireccional con iCloud Calendar (CalDAV).
- **Correo**: integración con Gmail — leer, marcar como leído, archivar, responder.
- **Tareas**: nativas de Nexo — crear, editar, completar, fechas límite.
- **Tiempo**: [Open-Meteo](https://open-meteo.com), sin necesidad de API key.

### Más adelante
Hábitos, seguimiento de búsqueda de empleo, correo universitario, actividad de GitHub, seguimiento de ventas de Vinted, finanzas personales, un resumen diario generado por IA, y un bot de Telegram como punto de entrada conversacional.

## Agentes

Nexo está empezando a construir una pequeña plataforma de agentes: workers de propósito único, agrupados por departamento y gobernados por reglas explícitas, cada uno con su propio historial de ejecuciones (ver [`docs/agents/architecture.md`](./docs/agents/architecture.md)). El primer agente, **Meteo**, obtiene y persiste la previsión que alimenta la pantalla "Hoy". El plan gratuito de Render no tiene scheduler en proceso, así que en producción lo dispara un workflow diario de GitHub Actions — ver [ADR 0003](./docs/decisions/0003-meteo-scheduling.md).

## Hoja de ruta

Se construye en bloques pequeños y encadenados, cada uno con su propia rama y pull request.

**Hecho:** configuración del proyecto y despliegue en planes gratuitos (PWA instalable); la pantalla "Hoy", Tareas y Tiempo; la plataforma de agentes — núcleo, motor de reglas con modo dry-run, interfaz de agentes, estadísticas, detección de agentes inactivos, notificaciones por Telegram; Hábitos con **Baymax**; plataforma de agentes v2 — bandeja de aprobaciones de nivel 3, mensajería entre agentes, una capa de LLM independiente del proveedor con enrutado por sensibilidad (los datos privados se quedan en un modelo local), un worker local, un framework de evals y **Centinela** v2; endurecimiento de la plataforma (leases para trabajos de LLM, una base de datos de tests aislada).

**Siguiente**, en orden de construcción (los números de bloque se mantienen del plan original, así que el showcase va ahora después del Bloque 11):

| Bloque | Alcance |
|---|---|
| 7 | **Pat** (Comunicación): lee el correo por IMAP, clasifica, resume y extrae fechas/tareas, redacta respuestas para aprobar — nunca envía |
| 9 | **Florentino** (Organización): seguimiento de candidaturas — entrada de ofertas, encaje con el CV, resúmenes de empresas, packs de preparación |
| 10 | **Mourinho** (Negocio): planificación de contenido para LinkedIn, solo borradores |
| — | **Ingesta de Apple Health**: un endpoint autenticado para un Atajo de iOS, para que los datos base se acumulen antes de Baymax v2 |
| 11 | **Casio** (Agenda): lectura de iCloud Calendar, extracción de reuniones, conflictos y huecos libres; **Meteo** v2: resumen diario accionable, detección de viajes |
| 8 | **Showcase**: una instancia demo pública y de solo lectura, solo con datos sintéticos; capturas, un diagrama de arquitectura y los criterios "automatización vs. agente" aquí; una página pública por agente (qué percibe, qué decide, qué puede hacer y su precisión en evals) |
| 12 | **Baymax** v2 (Salud): datos reales de Apple Health, líneas base, una señal de disponibilidad |
| 13 | **Rocky** (Salud): plan de entrenamiento semanal a partir de la disponibilidad y la previsión |
| 14 | **Lisa** (Organización): una revisión semanal narrada |

Cada agente empieza en dry-run, incluye un conjunto de evals sintético y propone acciones que decide el motor de reglas, no el modelo.

## Stack tecnológico

- ⚡ [**FastAPI**](https://fastapi.tiangolo.com) para la API del backend.
  - 🧰 [SQLModel](https://sqlmodel.tiangolo.com) para las interacciones con la base de datos SQL (ORM).
  - 🔍 [Pydantic](https://docs.pydantic.dev) para la validación de datos y la configuración.
  - 💾 [PostgreSQL](https://www.postgresql.org) como base de datos, con migraciones de Alembic.
- 🚀 [React](https://react.dev) + TypeScript para el frontend.
  - 💃 Construido con [Vite](https://vitejs.dev).
  - 🎨 [Tailwind CSS](https://tailwindcss.com) y [shadcn/ui](https://ui.shadcn.com) para los componentes.
  - 🤖 Un cliente de API generado automáticamente.
  - 📱 Instalable como PWA, mobile-first.
- 🔒 Autenticación JWT y hash seguro de contraseñas.
- 🐋 [Docker Compose](https://www.docker.com) para el desarrollo local.
- ✅ [Pytest](https://pytest.org) para el backend y [Playwright](https://playwright.dev) para tests end-to-end.
- 🏭 CI con GitHub Actions.

## Desarrollo del backend

Documentación del backend: [backend/README.md](./backend/README.md).

## Desarrollo del frontend

Documentación del frontend: [frontend/README.md](./frontend/README.md).

## Desarrollo

Documentación general de desarrollo: [development.md](./development.md). Incluye el flujo local de FastAPI y Vite, los servicios de Docker Compose, la configuración de `.env`, y más.

## Despliegue

Nexo funciona en servicios de capa gratuita, sin tarjeta de crédito: el frontend en Cloudflare Workers (static assets), el backend en Render y Postgres en Neon. Ver [ADR 0001](./docs/decisions/0001-free-tier-hosting.md) para el razonamiento detrás de cada elección.

## Licencia

Nexo está licenciado bajo los términos de la licencia MIT — ver [LICENSE](./LICENSE).

Partió de [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template), de Sebastián Ramírez, usado aquí como punto de partida depurado y adaptado a un producto distinto.
