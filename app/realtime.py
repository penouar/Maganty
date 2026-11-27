"""Real-time push to open apps (Server-Sent Events).

Notifications are queued on the database session and published only AFTER the transaction commits,
so an app never receives (and acknowledges) a notification that does not exist yet.
One API worker (see README), so an in-memory hub is enough."""
import asyncio
import json
from collections import defaultdict

from sqlalchemy import event
from sqlalchemy.orm import Session

_subscribers: dict[int, set[asyncio.Queue]] = defaultdict(set)


def subscribe(user_id: int) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _subscribers[user_id].add(q)
    return q


def unsubscribe(user_id: int, q: asyncio.Queue) -> None:
    _subscribers[user_id].discard(q)
    if not _subscribers[user_id]:
        _subscribers.pop(user_id, None)


def is_connected(user_id: int) -> bool:
    return bool(_subscribers.get(user_id))


def format_event(event_name: str, payload: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"


def publish(user_id: int, event_name: str, payload: dict) -> None:
    msg = format_event(event_name, payload)
    for q in list(_subscribers.get(user_id, ())):
        try:
            q.put_nowait(msg)
        except asyncio.QueueFull:  # a stuck client must not block the others; it will catch up by polling
            pass


def queue_after_commit(session, user_id: int, event_name: str, payload: dict) -> None:
    """Call with an AsyncSession or Session; the message is sent when that transaction commits."""
    sync = getattr(session, "sync_session", session)
    sync.info.setdefault("realtime", []).append((user_id, event_name, payload))


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    for user_id, name, payload in session.info.pop("realtime", []):
        publish(user_id, name, payload)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop("realtime", None)
