import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from backend.app.core.config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET
from backend.app.db.models import SystemActivityLog, User


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    )
    return f"pbkdf2_sha256$100000${salt}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations, salt, expected = password_hash.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False

    try:
        iteration_count = int(iterations)
        if iteration_count <= 0:
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iteration_count,
        )
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(derived.hex(), expected)


def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now.timestamp(),
        "exp": now + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str, db=None) -> int:
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    user_id = int(payload["sub"])
    if db is not None:
        # SQLite can reuse a deleted row's ID. Earlier sessions must never
        # authenticate as a replacement account with that ID.
        deletion = db.query(SystemActivityLog).filter(
            SystemActivityLog.action_type == "account_deleted",
            SystemActivityLog.description.contains(f'"user_id": {user_id},'),
        ).order_by(SystemActivityLog.id.desc()).first()
        if deletion is not None:
            deleted_at = deletion.created_at
            if deleted_at.tzinfo is None:
                deleted_at = deleted_at.replace(tzinfo=timezone.utc)
            if payload.get("iat", 0) <= deleted_at.timestamp():
                raise jwt.InvalidTokenError("Account session was deleted")
    return user_id


def resolve_account_type(user: User) -> str:
    if user.role == "admin":
        return "sme"
    raw = user.profile.account_type if user.profile else None
    return raw if raw in {"personal", "sme"} else "personal"


def auth_response(user: User) -> dict:
    return {
        "token": create_token(user.id),
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "avatar_url": user.profile.avatar_url if user.profile else None,
            "role": user.role,
            "account_type": resolve_account_type(user),
        },
    }
