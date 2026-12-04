import logging
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import SESSION_COOKIE, get_current_user, hash_token
from ..models import User, UserSession

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

STATE_COOKIE = "oauth_state"
STATE_COOKIE_PATH = "/api/auth"
SESSION_TTL = timedelta(days=30)


def _secure(request: Request) -> bool:
    # 正式環境一律 Secure；本機 http://localhost 時不加，否則部分瀏覽器不存
    return get_settings().is_production or request.url.scheme == "https"


def _redirect_uri(request: Request) -> str:
    # 依賴 uvicorn --proxy-headers 取得正確的 https 與網域
    return str(request.url_for("auth_callback"))


def _fail(reason: str) -> RedirectResponse:
    resp = RedirectResponse(f"/login?error={reason}", status.HTTP_302_FOUND)
    resp.delete_cookie(STATE_COOKIE, path=STATE_COOKIE_PATH)
    return resp


@router.get("/login")
def login(request: Request):
    settings = get_settings()
    state = secrets.token_urlsafe(32)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": _redirect_uri(request),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    resp = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}", status.HTTP_302_FOUND)
    resp.set_cookie(
        STATE_COOKIE, state, max_age=600, path=STATE_COOKIE_PATH,
        httponly=True, secure=_secure(request), samesite="lax",
    )
    return resp


@router.get("/callback", name="auth_callback")
def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    expected = request.cookies.get(STATE_COOKIE)
    if error or not code or not state or not expected or not secrets.compare_digest(state, expected):
        return _fail("oauth")

    try:
        with httpx.Client(timeout=10) as client:
            token_resp = client.post(GOOGLE_TOKEN_URL, data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": _redirect_uri(request),
                "grant_type": "authorization_code",
            })
            token_resp.raise_for_status()
            access_token = token_resp.json()["access_token"]
            info_resp = client.get(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
            info_resp.raise_for_status()
            info = info_resp.json()
    except (httpx.HTTPError, KeyError, ValueError):
        log.exception("Google OAuth 交換 token 失敗")
        return _fail("oauth")

    email = (info.get("email") or "").lower()
    if not info.get("sub") or not email or not info.get("email_verified"):
        return _fail("unverified")
    if settings.allowed_emails and email not in settings.allowed_emails:
        log.info("拒絕不在白名單的登入：%s", email)
        return _fail("forbidden")

    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.google_sub == info["sub"]))
    if user is None:
        user = User(google_sub=info["sub"], email=email)
        db.add(user)
    user.email = email
    user.name = info.get("name") or email
    user.picture = info.get("picture")
    user.last_login_at = now

    token = secrets.token_urlsafe(32)
    db.add(UserSession(id=hash_token(token), user=user, expires_at=now + SESSION_TTL))
    db.commit()

    resp = RedirectResponse("/", status.HTTP_302_FOUND)
    resp.delete_cookie(STATE_COOKIE, path=STATE_COOKIE_PATH)
    resp.set_cookie(
        SESSION_COOKIE, token, max_age=int(SESSION_TTL.total_seconds()), path="/",
        httponly=True, secure=_secure(request), samesite="lax",
    )
    return resp


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        session = db.get(UserSession, hash_token(token))
        if session is not None:
            db.delete(session)
            db.commit()
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=_secure(request), samesite="lax")
    return resp


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email, "name": user.name, "picture": user.picture}
