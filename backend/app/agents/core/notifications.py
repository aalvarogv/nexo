"""Per-agent notification policy: immediate delivery vs. daily digest, with
quiet hours. See docs/agents/architecture.md §4 "Notification policy".

Flushing queued digest notifications (those with `sent_at is None`) is not
built yet — this module only decides, at the moment a level-2 action
executes, whether to mark a `Notification` delivered right away.
"""

from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.agents.core.telegram import send_telegram_message
from app.agents.models import Agent, Notification

DEFAULT_TIMEZONE = "Europe/Madrid"


def notification_policy(agent: Agent) -> dict:
    return agent.config.get("notifications", {"mode": "immediate"})


def _agent_timezone(agent: Agent) -> ZoneInfo:
    schedule = agent.schedule or {}
    return ZoneInfo(schedule.get("timezone", DEFAULT_TIMEZONE))


def is_quiet_hour(agent: Agent, now: datetime) -> bool:
    quiet_hours = notification_policy(agent).get("quiet_hours")
    if not quiet_hours:
        return False

    local_time = now.astimezone(_agent_timezone(agent)).time()
    start = time.fromisoformat(quiet_hours["start"])
    end = time.fromisoformat(quiet_hours["end"])

    if start <= end:
        return start <= local_time < end
    return local_time >= start or local_time < end  # wraps past midnight


def should_deliver_now(agent: Agent, now: datetime) -> bool:
    if notification_policy(agent).get("mode") == "digest":
        return False
    return not is_quiet_hour(agent, now)


def deliver(notification: Notification) -> None:
    """Echoes an immediately-delivered notification to Telegram, if
    configured (docs/decisions/0005-telegram-notifications.md). A no-op for
    anything queued for a digest (`sent_at is None`) — there's nothing to
    push yet — and for an owner who hasn't set up a bot.
    """
    if notification.sent_at is None:
        return
    send_telegram_message(f"{notification.title}\n\n{notification.body}")
