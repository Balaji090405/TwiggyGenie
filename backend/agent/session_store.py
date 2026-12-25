"""Thread-safe user-isolated conversation session store for Genie."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any
import uuid


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class GenieSession:
    session_id: str
    user_id: int
    messages: list[dict[str, Any]] = field(default_factory=list)
    last_recommendations: list[dict[str, Any]] = field(default_factory=list)
    last_restaurant_id: int | None = None
    pending_confirmation: dict[str, Any] | None = None
    high_value_prompted: bool = False
    created_at: str = field(default_factory=_utcnow_iso)
    updated_at: str = field(default_factory=_utcnow_iso)


class GenieSessionStore:
    """In-memory thread-safe session store enforcing strict user ownership."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, GenieSession] = {}

    def get_or_create(self, user_id: int, session_id: str | None = None) -> GenieSession:
        with self._lock:
            if session_id and session_id in self._sessions:
                session = self._sessions[session_id]
                if session.user_id != user_id:
                    raise PermissionError("Session does not belong to the authenticated user.")
                return session
            new_id = session_id or uuid.uuid4().hex
            session = GenieSession(session_id=new_id, user_id=user_id)
            self._sessions[new_id] = session
            return session

    def get(self, user_id: int, session_id: str) -> GenieSession | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.user_id != user_id:
                return None
            return session

    def delete(self, user_id: int, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.user_id != user_id:
                return False
            del self._sessions[session_id]
            return True

    def touch(self, session: GenieSession) -> None:
        session.updated_at = _utcnow_iso()


SESSION_STORE = GenieSessionStore()
