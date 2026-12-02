"""Ephemeral dashboard sessions and owner confirmation challenges."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock
from typing import Any, Callable, Iterator

from fastapi import HTTPException, Request, Response

from creatoros.approval import OWNER_PUBLIC_KEY, assert_owner_key, unlock_owner_key
from creatoros.errors import ApprovalRequiredError
from creatoros.production import ProductionScope
from creatoros.storage import StorageEngine

OWNER_COOKIE = "__Host-creatoros-owner"
LOGIN_COOKIE = "__Host-creatoros-login"
IDLE_SECONDS = 900
SESSION_SECONDS = 28_800
CHALLENGE_SECONDS = 120


def _same(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


@dataclass(frozen=True)
class AgentAccess:
    digest: bytes
    scope: ProductionScope

    @classmethod
    def from_token(cls, token: str, scope: ProductionScope) -> AgentAccess:
        if len(token) < 32 or not scope.brand_id or any(char.isspace() for char in token):
            raise ValueError("Agent access needs a random token of at least 32 characters and an explicit brand.")
        return cls(hashlib.sha256(token.encode("utf-8")).digest(), scope)


@dataclass
class Challenge:
    action: str
    content: dict[str, Any]
    digest: str
    expires_at: float


@dataclass
class OwnerSession:
    key: Any
    csrf: str
    expires_at: float
    idle_until: float
    challenges: dict[str, Challenge] = field(default_factory=dict)


class DashboardAuth:
    def __init__(
        self, storage: StorageEngine, owner_key: Path | None, *,
        agent: AgentAccess | None = None, clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.storage = storage
        self.owner_key = owner_key
        self.agent = agent
        self.clock = clock
        self._guard = RLock()
        self._bootstrap_key = secrets.token_bytes(32)
        self._sessions: dict[str, OwnerSession] = {}
        self._login_after = 0.0

    def _prune_locked(self, now: float) -> None:
        for token, session in list(self._sessions.items()):
            if now >= min(session.expires_at, session.idle_until):
                del self._sessions[token]
            else:
                session.challenges = {
                    token: value for token, value in session.challenges.items() if now < value.expires_at
                }

    def prune(self) -> None:
        with self._guard:
            self._prune_locked(self.clock())

    def clear(self) -> None:
        with self._guard:
            self._sessions.clear()

    def _bootstrap_signature(self, message: str) -> str:
        return hmac.new(self._bootstrap_key, message.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def _cookie(response: Response, name: str, value: str, max_age: int) -> None:
        response.set_cookie(name, value, max_age=max_age, path="/", secure=True, httponly=True, samesite="strict")

    def _session_locked(self, request: Request) -> OwnerSession | None:
        now = self.clock()
        self._prune_locked(now)
        return self._sessions.get(request.cookies.get(OWNER_COOKIE, ""))

    def status(self, request: Request, response: Response) -> dict[str, Any]:
        if request.headers.get("authorization") is not None:
            raise HTTPException(403, "This operation requires a browser owner session.")
        with self._guard:
            session = self._session_locked(request)
            if session:
                return {"unlocked": True, "csrf": session.csrf}
            nonce = secrets.token_urlsafe(32)
            message = f"{nonce}.{int(self.clock()) + 300}"
            self._cookie(response, LOGIN_COOKIE, f"{message}.{self._bootstrap_signature(message)}", 300)
            return {
                "unlocked": False, "csrf": nonce, "owner_key_configured": self.owner_key is not None,
                "owner_enrolled": (self.storage.root / OWNER_PUBLIC_KEY).is_file(),
                "owner_key_available": self.owner_key is not None and self.owner_key.is_file(),
            }

    def unlock(self, request: Request, response: Response, password: str) -> dict[str, Any]:
        if request.headers.get("authorization") is not None:
            raise HTTPException(403, "Agent credentials cannot unlock an owner session.")
        cookie = request.cookies.get(LOGIN_COOKIE, "")
        supplied = request.headers.get("x-csrf-token", "")
        try:
            nonce, expires, signature = cookie.split(".")
            valid = bool(supplied) and _same(nonce, supplied) and self.clock() < int(expires)
            valid = valid and _same(signature, self._bootstrap_signature(f"{nonce}.{expires}"))
        except ValueError:
            valid = False
        if not valid:
            raise HTTPException(403, "Refresh the owner unlock form and try again.")
        if self.owner_key is None:
            raise HTTPException(409, "Enroll an owner key with the CLI and restart with --owner-key.")
        with self._guard:
            if self.clock() < self._login_after:
                raise HTTPException(429, "Wait a moment before trying the owner key again.")
            try:
                key = unlock_owner_key(self.storage, self.owner_key, password.encode("utf-8"))
            except ApprovalRequiredError as exc:
                self._login_after = self.clock() + 2
                raise HTTPException(401, "Could not unlock the enrolled owner key.") from exc
            self._sessions.clear()
            now = self.clock()
            token = secrets.token_urlsafe(32)
            session = OwnerSession(key, secrets.token_urlsafe(32), now + SESSION_SECONDS, now + IDLE_SECONDS)
            self._sessions[token] = session
            self._cookie(response, OWNER_COOKIE, token, SESSION_SECONDS)
            self._cookie(response, LOGIN_COOKIE, "", 0)
            return {"unlocked": True, "csrf": session.csrf}

    def read_access(self, request: Request) -> AgentAccess | None:
        authorization = request.headers.get("authorization")
        if authorization is not None:
            scheme, _, value = authorization.partition(" ")
            if (
                self.agent is None or scheme.lower() != "bearer" or OWNER_COOKIE in request.cookies
                or not hmac.compare_digest(hashlib.sha256(value.encode("utf-8")).digest(), self.agent.digest)
            ):
                raise HTTPException(401, "Invalid dashboard credentials.")
            return self.agent
        with self._guard:
            session = self._session_locked(request)
            if session is None:
                raise HTTPException(401, "Unlock the workspace first.")
            with self.storage.locked():
                self._check_key(session)
            session.idle_until = self.clock() + IDLE_SECONDS
            return None

    def _check_key(self, session: OwnerSession) -> None:
        try:
            assert_owner_key(self.storage, session.key)
        except ApprovalRequiredError as exc:
            self._sessions.clear()
            raise HTTPException(401, "The workspace owner key changed. Unlock again.") from exc

    @contextmanager
    def owner_mutation(self, request: Request) -> Iterator[OwnerSession]:
        if request.headers.get("authorization") is not None:
            raise HTTPException(403, "This operation requires a browser owner session.")
        with self._guard:
            session = self._session_locked(request)
            if session is None:
                raise HTTPException(401, "Unlock the workspace first.")
            if not _same(request.headers.get("x-csrf-token", ""), session.csrf):
                raise HTTPException(403, "Missing or invalid session confirmation token.")
            with self.storage.locked():
                self._check_key(session)
                session.idle_until = self.clock() + IDLE_SECONDS
                yield session

    def lock(self, request: Request, response: Response) -> None:
        # Locking a session needs no workspace I/O, even when local files are unavailable.
        if request.headers.get("authorization") is not None:
            raise HTTPException(403, "This operation requires a browser owner session.")
        with self._guard:
            session = self._session_locked(request)
            if session is None:
                raise HTTPException(401, "Unlock the workspace first.")
            if not _same(request.headers.get("x-csrf-token", ""), session.csrf):
                raise HTTPException(403, "Missing or invalid session confirmation token.")
            self._sessions.pop(request.cookies.get(OWNER_COOKIE, ""), None)
            self._cookie(response, OWNER_COOKIE, "", 0)
