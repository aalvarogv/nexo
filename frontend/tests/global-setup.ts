/**
 * Refuses to run the suite unless it was started through scripts/e2e.sh,
 * which checks the database name and recreates that database first.
 * Running `bunx playwright test` directly would otherwise hit whatever
 * backend is up — usually the development one.
 */
export default function globalSetup(): void {
  const database = process.env.E2E_DATABASE_NAME
  if (!database?.endsWith("_test")) {
    throw new Error(
      "E2E_DATABASE_NAME is not set to a *_test database: run the e2e " +
        "suite with `bash scripts/e2e.sh`, which uses a dedicated backend " +
        "and a freshly recreated database.",
    )
  }
}
