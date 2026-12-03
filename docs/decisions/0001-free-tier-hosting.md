# 0001 — Free-tier hosting for phase 3

## Context

Nexo must be reachable from the internet with zero cost and no credit card
(see project constraints). The backend is a FastAPI app with a Postgres
database; the frontend is a Vite/React SPA. Both need to go live before
PWA installability and UI polish make sense to test for real.

## Decision

- **Backend** — Render free tier, Web Service, deployed from the existing
  `backend/Dockerfile`. Render's free plan has no "pre-deploy command"
  (paid-only), so migrations run as part of the service's start command
  instead: `bash scripts/prestart.sh && fastapi run --workers 4`. Both
  steps in `prestart.sh` (`alembic upgrade head`, initial superuser
  creation) are idempotent, so re-running them on every cold start is
  safe.
- **Database** — Neon Postgres free tier. Autosuspends after 5 minutes of
  inactivity; pairs naturally with Render's own free-tier spin-down
  instead of fighting it.
- **Frontend** — Cloudflare Workers with static assets (Workers Builds,
  Git-connected; Cloudflare now steers new Git-connected projects there
  instead of classic Pages), built from the repo root: it's a Bun
  workspace, so the build command is `bun install && bun run --filter
  frontend build`. Vite's `outDir` is `backend/app/frontend` (the
  backend also serves the SPA directly for local/Docker use), so
  `wrangler.jsonc` at the repo root points its static-assets directory
  there instead of `frontend/dist`.
- **Domain** — provider subdomains (`*.onrender.com`, `*.workers.dev`) for
  now; a custom domain can be added later without code changes.

## Consequences

- Cross-origin frontend/backend split: CORS is already env-driven
  (`FRONTEND_HOST` in `backend/app/main.py`), so no backend code change
  was needed, only setting the right value per environment.
- The SPA needs an explicit fallback so client-side routes (e.g.
  `/tasks`) don't 404 on a direct load or refresh. Workers static assets
  does this via `not_found_handling: "single-page-application"` in
  `wrangler.jsonc`, not via a `_redirects` file (that's the Pages
  mechanism).
- `wrangler` is pinned as a root devDependency so Workers Builds uses a
  known version instead of whatever it would otherwise default to.
- Both backend and database sleep after inactivity; the first request
  after idle time will be slow (cold start on both sides). Acceptable
  for a single-user personal dashboard.
- Production SMTP (for password-reset emails), a custom domain, and
  Sentry are explicitly deferred — not required for a zero-cost
  single-user deployment.
