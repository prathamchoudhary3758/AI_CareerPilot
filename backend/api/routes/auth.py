import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from backend.core.config import get_settings
from backend.core.database import UserModel, get_db_session, is_postgres_active
from backend.models.schemas import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    AuthUserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer(auto_error=False)

_USERS_STORE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
    "data",
    "users_store.json",
)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class UserStore:
    """Thread-safe user store backed by JSON persistence for live sessions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _is_test_env(self) -> bool:
        return bool(os.environ.get("PYTEST_CURRENT_TEST"))

    def _load(self) -> None:
        if self._is_test_env():
            return
        try:
            if os.path.exists(_USERS_STORE_PATH):
                with open(_USERS_STORE_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    self._users.update(raw)
        except Exception:
            pass

    def _persist(self) -> None:
        if self._is_test_env():
            return
        try:
            os.makedirs(os.path.dirname(_USERS_STORE_PATH), exist_ok=True)
            with open(_USERS_STORE_PATH, "w", encoding="utf-8") as f:
                json.dump(self._users, f, indent=2)
        except Exception:
            pass

    def get_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        key = email.strip().lower()
        with self._lock:
            return self._users.get(key)

    def create_user(self, username: str, email: str, password_hash: str, salt: str) -> Dict[str, Any]:
        key = email.strip().lower()
        with self._lock:
            if key in self._users:
                raise ValueError("An account with this email already exists.")
            user_record = {
                "id": str(uuid.uuid4()),
                "username": username.strip(),
                "email": key,
                "password_hash": password_hash,
                "salt": salt,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self._users[key] = user_record
            self._persist()
            return dict(user_record)


user_store = UserStore()


def _hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    actual_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        actual_salt.encode("utf-8"),
        120_000,
    ).hex()
    return digest, actual_salt


def _verify_password(password: str, expected_hash: str, salt: str) -> bool:
    computed, _ = _hash_password(password, salt=salt)
    return hmac.compare_digest(computed, expected_hash)


def create_access_token(user: Dict[str, Any]) -> tuple[str, int]:
    settings = get_settings()
    expires_delta = timedelta(minutes=settings.jwt_expire_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user["id"],
        "email": user["email"],
        "username": user["username"],
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )


def _to_user_response(record: Dict[str, Any]) -> AuthUserResponse:
    return AuthUserResponse(
        id=record["id"],
        username=record["username"],
        email=record["email"],
        created_at=record["created_at"],
    )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> AuthUserResponse:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_access_token(credentials.credentials)
    email = payload.get("email")
    if not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )
    if is_postgres_active():
        async with get_db_session() as db:
            res = await db.execute(select(UserModel).where(UserModel.email == email.strip().lower()))
            db_user = res.scalar_one_or_none()
            if db_user is not None:
                return AuthUserResponse(
                    id=db_user.id,
                    username=db_user.username,
                    email=db_user.email,
                    created_at=db_user.created_at,
                )
    user = user_store.get_by_email(email)
    if user:
        return _to_user_response(user)
    # Fallback to stateless token claims if user store was cleared
    return AuthUserResponse(
        id=str(payload.get("sub") or ""),
        username=str(payload.get("username") or "User"),
        email=str(email),
        created_at=datetime.now(timezone.utc).isoformat(),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(request: AuthRegisterRequest):
    """Create a new user account and return a signed JWT access token."""
    username = request.username.strip()
    email = request.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(username) < 2:
        raise HTTPException(status_code=400, detail="Username must be at least 2 characters.")

    pwd_hash, salt = _hash_password(request.password)
    if is_postgres_active():
        async with get_db_session() as db:
            existing = await db.execute(select(UserModel).where(UserModel.email == email))
            if existing.scalar_one_or_none() is not None:
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            user_obj = UserModel(
                id=str(uuid.uuid4()),
                username=username,
                email=email,
                password_hash=pwd_hash,
                salt=salt,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            db.add(user_obj)
            user = {
                "id": user_obj.id,
                "username": user_obj.username,
                "email": user_obj.email,
                "created_at": user_obj.created_at,
            }
    else:
        try:
            user = user_store.create_user(
                username=username,
                email=email,
                password_hash=pwd_hash,
                salt=salt,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    token, expires_in = create_access_token(user)
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_user_response(user),
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(request: AuthLoginRequest):
    """Authenticate an existing user with email, optional username check, and password."""
    email = request.email.strip().lower()
    user: Optional[Dict[str, Any]] = None
    if is_postgres_active():
        async with get_db_session() as db:
            res = await db.execute(select(UserModel).where(UserModel.email == email))
            db_user = res.scalar_one_or_none()
            if db_user is not None:
                user = {
                    "id": db_user.id,
                    "username": db_user.username,
                    "email": db_user.email,
                    "password_hash": db_user.password_hash,
                    "salt": db_user.salt,
                    "created_at": db_user.created_at,
                }
    else:
        user = user_store.get_by_email(email)

    if not user or not _verify_password(request.password, user["password_hash"], user["salt"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if request.username and request.username.strip():
        if request.username.strip().lower() != user["username"].lower():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Username does not match this account.",
            )

    token, expires_in = create_access_token(user)
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_user_response(user),
    )


@router.get("/me", response_model=AuthUserResponse)
async def me(current_user: AuthUserResponse = Depends(get_current_user)):
    """Verify the active JWT token and return the current user profile."""
    return current_user
