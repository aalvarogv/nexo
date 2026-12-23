import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import register_action_executor
from app.agents.core.rules import propose_action
from app.agents.models import Agent, AgentRun, Approval, ProposedAction
from app.core.config import settings
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


def _propose_level_3(
    db: Session, action_type: str, *, payload: dict | None = None
) -> tuple[Agent, ProposedAction]:
    agent = create_test_agent(db, mode="live", autonomy={action_type: 3})
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    gate = propose_action(
        db, agent, run, action_type, "needs approval", payload=payload
    )
    return agent, gate.proposed_action


def test_read_approvals_with_no_filter_includes_a_pending_one(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent, proposed_action = _propose_level_3(
        db, "test_api_pending_action", payload={"k": "v"}
    )

    response = client.get(
        f"{settings.API_V1_STR}/agents/approvals", headers=superuser_token_headers
    )
    assert response.status_code == 200
    rows = response.json()["data"]
    matching = [r for r in rows if r["proposed_action_id"] == str(proposed_action.id)]
    assert len(matching) == 1
    assert matching[0]["status"] == "pending"
    assert matching[0]["agent_id"] == str(agent.id)
    assert matching[0]["action_type"] == "test_api_pending_action"
    assert matching[0]["payload"] == {"k": "v"}


def test_read_approvals_with_no_filter_also_includes_resolved_ones(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    """No `status` query param means "every status" — the inbox UI relies on
    this to show history (approved/rejected/expired) alongside pending.
    """
    _agent, proposed_action = _propose_level_3(db, "test_api_resolved_action")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()
    client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "rejected"},
    )

    response = client.get(
        f"{settings.API_V1_STR}/agents/approvals", headers=superuser_token_headers
    )
    assert response.status_code == 200
    rows = response.json()["data"]
    matching = [r for r in rows if r["id"] == str(approval.id)]
    assert len(matching) == 1
    assert matching[0]["status"] == "rejected"


def test_read_approvals_expires_overdue_ones_as_a_side_effect(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    _agent, proposed_action = _propose_level_3(db, "test_api_overdue_action")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()
    approval.expires_at = get_datetime_utc() - timedelta(minutes=1)
    db.add(approval)
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/agents/approvals",
        headers=superuser_token_headers,
        params={"status": "expired"},
    )
    assert response.status_code == 200
    ids = [r["id"] for r in response.json()["data"]]
    assert str(approval.id) in ids


def test_read_approvals_rejects_an_unrecognised_status(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """A typo'd status (e.g. "approve" for "approved") must be a 422, not
    a silent empty list that looks like "no approvals"."""
    response = client.get(
        f"{settings.API_V1_STR}/agents/approvals",
        headers=superuser_token_headers,
        params={"status": "approve"},
    )
    assert response.status_code == 422


def test_decide_approval_approves_and_runs_the_executor(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    calls: list[dict] = []

    @register_action_executor("test_api_approve_action")
    def _execute(
        _session: Session,
        _agent: Agent,
        _run: AgentRun,
        proposed_action: ProposedAction,
    ) -> None:
        calls.append(proposed_action.payload)

    _agent, proposed_action = _propose_level_3(
        db, "test_api_approve_action", payload={"target": "x"}
    )
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert calls == [{"target": "x"}]


def test_decide_approval_rejects(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    _agent, proposed_action = _propose_level_3(db, "test_api_reject_action")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "rejected"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"


def test_decide_approval_without_an_executor_returns_500(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    _agent, proposed_action = _propose_level_3(db, "test_api_no_executor_action")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved"},
    )
    assert response.status_code == 500


def test_decide_approval_already_resolved_returns_409(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    _agent, proposed_action = _propose_level_3(db, "test_api_already_resolved_action")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()
    client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "rejected"},
    )

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "rejected"},
    )
    assert response.status_code == 409


def test_decide_approval_not_found_returns_404(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{uuid.uuid4()}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved"},
    )
    assert response.status_code == 404


def test_decide_approval_with_an_invalid_edit_returns_422_with_field_errors(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    from pydantic import BaseModel

    class _Payload(BaseModel):
        count: int

    @register_action_executor("test_api_invalid_edit", payload_model=_Payload)
    def _execute(*_args: object) -> None:
        pass

    _agent, proposed_action = _propose_level_3(
        db, "test_api_invalid_edit", payload={"count": 1}
    )
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved", "edited_payload": {"count": "many"}},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["count"]


def test_decide_approval_past_its_expiry_returns_409(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    @register_action_executor("test_api_expired_decision")
    def _execute(*_args: object) -> None:
        pass

    _agent, proposed_action = _propose_level_3(db, "test_api_expired_decision")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()
    approval.expires_at = get_datetime_utc() - timedelta(seconds=1)
    db.add(approval)
    db.commit()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "expired"


def test_decide_approval_whose_executor_fails_returns_409_and_lists_as_failed(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    @register_action_executor("test_api_executor_fails")
    def _execute(*_args: object) -> None:
        raise ActionPreconditionError("target is gone")

    _agent, proposed_action = _propose_level_3(db, "test_api_executor_fails")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved"},
    )
    assert response.status_code == 409
    assert (
        response.json()["detail"] == "approved, but the action failed: target is gone"
    )

    listed = client.get(
        f"{settings.API_V1_STR}/agents/approvals",
        headers=superuser_token_headers,
        params={"status": "failed"},
    )
    assert listed.status_code == 200
    rows = [r for r in listed.json()["data"] if r["id"] == str(approval.id)]
    assert rows[0]["status"] == "failed"
    assert rows[0]["error"] == "target is gone"
    assert rows[0]["seconds_remaining"] is None


def test_decide_approval_hides_an_unexpected_executor_error(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    @register_action_executor("test_api_executor_crashes")
    def _execute(*_args: object) -> None:
        raise RuntimeError("INSERT INTO mail VALUES ('someone@example.com')")

    _agent, proposed_action = _propose_level_3(db, "test_api_executor_crashes")
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action.id)
    ).one()

    response = client.post(
        f"{settings.API_V1_STR}/agents/approvals/{approval.id}/decision",
        headers=superuser_token_headers,
        json={"decision": "approved"},
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail == "approved, but the action failed: RuntimeError — see server logs"
    assert "example.com" not in detail
    db.refresh(proposed_action)
    assert proposed_action.error == "RuntimeError — see server logs"
