# ADR 0014 — Test database isolation: a recreated database per run, guarded

- **Status:** Accepted
- **Date:** 2026-12-23

## Context

Both test suites ran against the development database (`app`):

- **Backend (pytest).** The session-scoped `db` fixture deleted every department, task and user at teardown. That cascaded to agents, runs and approvals, and it wiped the local admin user more than once.
- **e2e (Playwright).** The suite hit the same `backend` container as interactive development. Seeded approvals, runs and notifications piled up in `app`, and some tests passed or failed depending on what earlier runs had left behind: page-title checks matched an empty state, and a theme test depended on the shared superuser's session.

Only CI was isolated, and only because it runs `docker compose down -v` around each job. The agents coming next (Pat reads mail, and every agent logs runs and LLM calls) would have mixed test noise into the data being developed against.

## Decision

**A separate database, recreated on every run, rather than a transaction rolled back per test.**

Rolling back a transaction per test is the usual lighter option, and it doesn't fit here:

- The application commits inside its own services. `decide_approval` claims and commits, the rules engine commits gate decisions, and the runner commits steps. A wrapping transaction would either be committed through or would need savepoint tricks in every one of them.
- The e2e suite crosses a process boundary: browser → backend container → Postgres. There is no shared transaction to roll back.

A fresh database per run is slower to set up (seconds) and costs nothing to reason about.

- **Backend:** `tests/conftest.py` derives the test database from `TEST_DATABASE_URL`, or from `DATABASE_URL`'s name plus `_test`. It then:
  1. refuses to continue unless the name ends in `_test` and isn't the development database;
  2. drops and recreates the database;
  3. migrates it to head with Alembic, so it is built exactly the way production's schema is;
  4. only then imports the app, so its engine is created against the test database.

  The session fixture re-checks `current_database()` before the first write. The blanket teardown deletes are gone: the next run recreates the database anyway, and leaving one run's rows in place helps when debugging a failure.
- **e2e:** `scripts/e2e.sh` is the only entry point, locally and in CI. It:
  1. checks that `E2E_DATABASE_NAME` (default `app_e2e_test`) matches a strict `*_test` pattern;
  2. drops and recreates that database;
  3. runs the unchanged `prestart.sh` against it;
  4. starts a `backend-test` service (Compose profile `e2e`) pointed at it;
  5. runs Playwright, whose base URL is that service.

  Playwright's global setup aborts unless the variable is set. Running `bunx playwright test` directly therefore fails loudly instead of quietly hitting the development backend.
- **The guard is never exposed over HTTP.** No endpoint reports the database name. The check lives in the script, which already knows the name because it chose it.
- **`prestart.sh` is untouched.** It also runs in production, so the test setup reuses it with a different `DATABASE_URL` rather than changing it.

## Consequences

- **Positive:** neither suite can read or write the development database. A misconfiguration (`TEST_DATABASE_URL` or `E2E_DATABASE_NAME` pointing at `app`) aborts before the first test.
- **Positive:** every run starts from the same state, so tests no longer depend on leftovers. The two order-dependent e2e tests are fixed, and CI and local runs behave the same way.
- **Negative:** e2e runs rebuild the Playwright image by default, because it bakes in the specs and a stale image would run stale tests. That adds time to a local run; `SKIP_BUILD=1` skips it when nothing changed.
- **Negative:** within one run, tests still share one database and run in parallel. They still need unique names for what they create (approval action types, notification titles). That is isolation between runs, not between tests.
- **Every extra argument goes to Playwright**, so a single spec, `--repeat-each`, `--debug` or `--ui` all go through the same guarded setup. `--ui` runs UI mode inside the Playwright container, served at `http://localhost:9323`, against the same test backend. There is no way to point UI mode at the development backend.
