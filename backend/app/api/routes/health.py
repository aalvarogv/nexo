"""Apple Health ingestion: an iOS Shortcut on the owner's iPhone posts
daily totals here with a dedicated token (ADR 0017). Storage only — no
agent reads these yet (Baymax v2, Block 12)."""

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Boolean, literal_column
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import col, func, select

from app.api.deps import HealthTokenDep, SessionDep, get_current_active_superuser
from app.models import (
    HealthIngestBatch,
    HealthIngestResult,
    HealthSample,
    HealthSamplePublic,
    HealthSamplesPublic,
    get_datetime_utc,
)

router = APIRouter(prefix="/health", tags=["health"])

# How far back a sample may be: a first backfill of about a year.
MAX_AGE_DAYS = 400
# Samples accepted per rolling 24 hours: far above a daily Shortcut (six
# metrics), low enough that a leaked token can't fill the database.
MAX_DAILY_SAMPLES = 5_000


@router.post("/ingest", response_model=HealthIngestResult)
def ingest(
    session: SessionDep, _token: HealthTokenDep, batch: HealthIngestBatch
) -> Any:
    now = get_datetime_utc()
    today = now.date()
    for sample in batch.samples:
        # One day of slack: the phone's local date can be ahead of UTC.
        if sample.day > today + timedelta(days=1):
            raise HTTPException(
                status_code=422, detail="A sample is dated in the future"
            )
        if sample.day < today - timedelta(days=MAX_AGE_DAYS):
            raise HTTPException(
                status_code=422,
                detail=f"Samples older than {MAX_AGE_DAYS} days are not accepted",
            )
    recent = session.exec(
        select(func.count())
        .select_from(HealthSample)
        .where(col(HealthSample.received_at) >= now - timedelta(days=1))
    ).one()
    if recent + len(batch.samples) > MAX_DAILY_SAMPLES:
        raise HTTPException(status_code=429, detail="Daily ingestion limit reached")

    # The last value for a metric and day in the batch wins. One atomic
    # upsert: a re-sent day (the Shortcut retried after a cold start, even
    # while the first request is still running) updates instead of failing
    # on the unique constraint.
    latest = {(s.metric, s.day): s.value for s in batch.samples}
    insert = pg_insert(HealthSample).values(
        [
            {
                "id": uuid.uuid4(),
                "metric": metric,
                "day": day,
                "value": value,
                "source": "apple_health",
                "received_at": now,
            }
            for (metric, day), value in latest.items()
        ]
    )
    rows = session.exec(  # type: ignore[call-overload]
        insert.on_conflict_do_update(
            index_elements=["metric", "day", "source"],
            set_={"value": insert.excluded.value, "received_at": now},
        ).returning(literal_column("xmax = 0", Boolean))  # true when new
    ).all()
    inserted = [bool(row[0]) for row in rows]
    session.commit()
    stored = sum(inserted)
    updated = len(inserted) - stored
    return HealthIngestResult(
        received=len(batch.samples), stored=stored, updated=updated
    )


@router.get(
    "/samples",
    response_model=HealthSamplesPublic,
    dependencies=[Depends(get_current_active_superuser)],
)
def read_samples(
    session: SessionDep,
    days: int = Query(default=14, ge=1, le=MAX_AGE_DAYS),
) -> Any:
    """For the owner to check the Shortcut works: the last `days` days."""
    since = get_datetime_utc().date() - timedelta(days=days)
    rows = session.exec(
        select(HealthSample)
        .where(HealthSample.day >= since)
        .order_by(col(HealthSample.day).desc(), col(HealthSample.metric))
    ).all()
    return HealthSamplesPublic(
        data=[HealthSamplePublic.model_validate(r) for r in rows], count=len(rows)
    )
