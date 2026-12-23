# ruff: noqa: T201 — a command-line tool: printing is its output.
"""Runs one agent's eval suite against the configured database and prints
its accuracy, which then shows on /agents/stats. Run from `backend/`:

    uv run python -m app.agents.core.run_evals pat
"""

import sys

from sqlmodel import Session

import app.agents  # noqa: F401  (registers every agent's eval scorer)
from app.agents.core.evals import run_eval_suite
from app.core.db import engine


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m app.agents.core.run_evals <agent-slug>")
        return 2
    with Session(engine) as session:
        results = run_eval_suite(session, argv[0])
    if not results:
        print(f"no eval cases stored for '{argv[0]}'")
        return 1
    passed = sum(r.passed for r in results)
    print(f"{argv[0]}: {passed}/{len(results)} passed ({passed / len(results):.0%})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
