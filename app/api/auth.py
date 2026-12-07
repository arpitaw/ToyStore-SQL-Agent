import os
import secrets
import time

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel

router = APIRouter(prefix="/auth", tags=["auth"])

SESSION_COOKIE = "admin_session"
SESSION_TTL = 60 * 60 * 8  # 8 hours
_sessions: dict[str, float] = {}  # token -> expiry time (in memory)


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginRequest, response: Response):
    expected_user = os.getenv("ADMIN_USERNAME", "admin")
    expected_pass = os.getenv("ADMIN_PASSWORD")
    if not expected_pass:
        raise HTTPException(status_code=503, detail="Admin password not configured")

    ok_user = secrets.compare_digest(body.username.encode(), expected_user.encode())
    ok_pass = secrets.compare_digest(body.password.encode(), expected_pass.encode())
    if not (ok_user and ok_pass):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = secrets.token_urlsafe(32)
    _sessions[token] = time.time() + SESSION_TTL
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,       # JavaScript cannot read the cookie
        samesite="lax",
        max_age=SESSION_TTL,
        # secure=True,       # turn on when serving over HTTPS
    )
    return {"ok": True}


@router.post("/logout")
def logout(response: Response, admin_session: str | None = Cookie(default=None)):
    _sessions.pop(admin_session or "", None)
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


def require_admin(admin_session: str | None = Cookie(default=None)):
    expires = _sessions.get(admin_session or "")
    if expires is None or expires < time.time():
        _sessions.pop(admin_session or "", None)
        raise HTTPException(status_code=401, detail="Login required")


@router.get("/me", dependencies=[Depends(require_admin)])
def me():
    return {"ok": True}
