# Nexo - Frontend

The frontend is built with [Vite](https://vitejs.dev/), [React](https://react.dev/), [TypeScript](https://www.typescriptlang.org/), [TanStack Query](https://tanstack.com/query), [TanStack Router](https://tanstack.com/router), [Tailwind CSS](https://tailwindcss.com/), and [shadcn/ui](https://ui.shadcn.com/).

## Requirements

- [Bun](https://bun.sh/)

## Quick Start

From the project root, install the dependencies and start the frontend development server:

```bash
bun install
bun run dev
```

Then open <http://localhost:5173/> in your browser.

Run `uv run bash scripts/prestart.sh` and `uv run fastapi dev` from the `backend` directory, with PostgreSQL running in Docker Compose. See [../development.md](../development.md) for the complete setup.

To serve the frontend with FastAPI, run `bun run build` from the `frontend` directory and open `http://localhost:8000`.

Check `frontend/package.json` to see the other available commands.

## Removing the Frontend

If you are developing an API-only app and want to remove the frontend, you can do it easily:

- Remove the `./frontend` directory.

- In the `backend/app/main.py` file, remove the `app.frontend()` call.

- In the `backend/Dockerfile` file, remove the frontend build stage and the `COPY --from=frontend-build` instruction.

- In the `compose.override.yml` file, remove the `playwright` service.

Done, you now have an API-only app. 🤓

## Generate Client

### Automatically

- From the project root, run the script:

```bash
bash ./scripts/generate-client.sh
```

- Commit the changes.

### Manually

- Make sure the backend is running.

- Download the OpenAPI JSON file from `http://localhost:8000/api/v1/openapi.json` and copy it to a new file `openapi.json` at the root of the `frontend` directory.

- To generate the frontend client, run:

```bash
bun run generate-client
```

- Commit the changes.

Regenerate the client whenever backend changes affect the OpenAPI schema.

## Using a Remote API

By default, the built frontend uses the same origin as the FastAPI app. If you want to use a remote API while running the Vite development server, you can set the environment variable `VITE_API_URL` to the URL of the remote API. For example, you can set it in the `frontend/.env` file:

```env
VITE_API_URL=https://my-domain.example.com
```

Then, when you run the frontend, it will use that URL as the base URL for the API.

## Code Structure

The frontend code is structured as follows:

- `frontend/src` - The main frontend code.
- `frontend/public` - Static assets.
- `frontend/src/client` - The generated OpenAPI client.
- `frontend/src/components` - The components of the frontend, including the shadcn/ui components in `frontend/src/components/ui`.
- `frontend/src/hooks` - Custom hooks.
- `frontend/src/lib` - Shared frontend utilities.
- `frontend/src/routes` - The frontend routes and pages.

## End-to-End Testing with Playwright

The end-to-end tests run against a dedicated backend (`backend-test`, Docker Compose profile `e2e`) and a database that is dropped and recreated on every run, so they never touch the development database. Run them from the repository root with:

```bash
bash scripts/e2e.sh
```

The script refuses to run unless the database name (`E2E_DATABASE_NAME`, default `app_e2e_test`) ends in `_test`, recreates that database, runs the same `prestart.sh` as production against it, starts `backend-test`, and runs Playwright in its container. Extra arguments go to `playwright test`:

```bash
bash scripts/e2e.sh tests/approvals.spec.ts --repeat-each=2
bash scripts/e2e.sh --ui   # UI mode, served at http://localhost:9323
```

Running `bunx playwright test` directly aborts in its global setup, on purpose: without the script it would hit whatever backend is running, usually the development one. Set `SKIP_BUILD=1` to reuse already-built images (the Playwright image bakes in the specs, so rebuild after editing them).

To update the tests, navigate to the tests directory and modify the existing test files or add new ones as needed.

For more information on writing and running Playwright tests, refer to the official [Playwright documentation](https://playwright.dev/docs/intro).
