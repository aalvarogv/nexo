# ADR 0009 — Agent messaging: fixed pairs, not a pub/sub broker

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

From Block 7 onward, agents need to hand things to each other: Pat routes a job-alert email to Florentino, a meeting request to Casio, a booking to both Casio and Meteo; Meteo publishes a "bad weather on day X" event for Rocky; Baymax publishes a daily readiness signal for Rocky; Florentino's target roles shape Mourinho's content themes. `docs/agents/architecture.md` §13 (the interaction map) already lists every one of these pairs. This block builds the mechanism they'll run on — no real sender or receiver exists yet (the first one ships in Block 7), so this is proven with unit tests using fake registered test agents, the same way `app.agents.core.rules` was proven before Meteo existed to exercise it.

## Decision

**Event schema.** One table, `agent_message`: `id, from_agent_id, to_agent_id, event_type, payload (JSON), created_at, consumed_at`. `event_type` is a plain string (e.g. `"trip_detected"`), not an enum — new event types are just new strings a future block introduces, no migration needed to add one.

**Delivery: one row per receiver, not a broadcast.** The interaction map is fixed in code, not configurable data — nothing subscribes dynamically. So `publish_message(session, from_agent, to_agent, event_type, payload)` always names one specific receiver; an event two agents care about (Pat's "booking/trip" → Casio *and* Meteo) means the sender calls `publish_message` twice. This is deliberately simpler than a real pub/sub broker with topics and dynamic subscribers: there's no infra budget for a message broker (zero-cost, Postgres-only), and nothing in this project's roadmap needs a receiver set that changes without a code change anyway.

**Consumption: polling, not push.** A receiving agent calls `fetch_unconsumed_messages(session, agent, event_type=None)` on its own next run (scheduled, event or manual) and `mark_consumed(session, message)` once it's handled one — oldest first, so an agent that processes messages one at a time still handles them in publish order. This mirrors the project's existing polling patterns (the local worker polling for LLM jobs, Block 5's `trigger-due` sweep polling for due agents) rather than introducing a second delivery mechanism (e.g. a webhook callback) just for this.

**Ordering and delivery guarantees.** At-least-once, not exactly-once: `mark_consumed` is a separate call after the receiver has processed a message, so a crash between "fetched" and "marked consumed" would redeliver it on the next poll. No receiver exists yet to need idempotent handling, but this is the trade-off — explicit here so Block 7+ agents design their consumption to tolerate a message arriving twice (e.g. keying any side effect on the message's `id`) rather than assuming exactly-once. Ordering is guaranteed per-receiver (oldest `created_at` first) but not globally across receivers — irrelevant here, since nothing correlates messages across different receivers.

## Consequences

- **Positive:** adding a new event type or a new sender/receiver pair needs no schema change and no new infrastructure — just a new `event_type` string and a call to `publish_message`/`fetch_unconsumed_messages` in the two agents involved.
- **Negative:** no fan-out primitive — an event that later needs a third receiver means a code change (one more `publish_message` call at the sender) and a migration-free but still real change to the sender's logic, not just new receiver-side config.
- **Known gap:** nothing purges old consumed messages yet. Acceptable for now (nothing publishes anything in production until Block 7); revisit if message volume ever makes that worth doing.
