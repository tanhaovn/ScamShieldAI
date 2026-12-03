from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.app.api.dependencies import get_current_user, get_optional_current_user
from backend.app.core.security import (
    auth_response,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from backend.app.db.database import configured_engine_options
from backend.app.db.models import SystemActivityLog


class _FakeQuery:
    def __init__(self, user):
        self.user = user

    def filter(self, *_args, **_kwargs):
        return self

    def first(self):
        return self.user

    def order_by(self, *_args):
        return self


class _FakeDb:
    def __init__(self, user=None):
        self.user = user

    def query(self, _model):
        return _FakeQuery(None if _model is SystemActivityLog else self.user)


def _user(*, active=True):
    return SimpleNamespace(
        id=17,
        email="whitebox@example.test",
        full_name="White Box User",
        role="user",
        is_active=active,
        profile=None,
    )


def test_password_hash_roundtrip_and_corrupt_hashes_are_rejected():
    first = hash_password("StrongPass123!")
    second = hash_password("StrongPass123!")

    assert first != second
    assert verify_password("StrongPass123!", first)
    assert not verify_password("wrong", first)
    assert not verify_password("password", "not-a-password-hash")
    assert not verify_password("password", "sha256$100000$salt$digest")
    assert not verify_password("password", "pbkdf2_sha256$broken$salt$digest")
    assert not verify_password("password", "pbkdf2_sha256$0$salt$digest")


def test_token_and_auth_response_roundtrip():
    user = _user()
    token = create_token(user.id)

    assert decode_token(token) == user.id
    response = auth_response(user)
    assert decode_token(response["token"]) == user.id
    assert response["user"] == {
        "id": 17,
        "email": "whitebox@example.test",
        "full_name": "White Box User",
        "avatar_url": None,
        "role": "user",
        "account_type": "personal",
    }


@pytest.mark.parametrize("authorization", [None, "", "Basic abc"])
def test_required_auth_rejects_missing_or_wrong_scheme(authorization):
    with pytest.raises(HTTPException) as error:
        get_current_user(authorization=authorization, db=_FakeDb())
    assert error.value.status_code == 401


def test_required_auth_rejects_bad_token_and_missing_user():
    with pytest.raises(HTTPException, match="Token không hợp lệ"):
        get_current_user(authorization="Bearer invalid", db=_FakeDb())

    with pytest.raises(HTTPException, match="Người dùng không tồn tại"):
        get_current_user(authorization=f"Bearer {create_token(999)}", db=_FakeDb())


def test_required_auth_returns_matching_user():
    user = _user()
    assert get_current_user(
        authorization=f"Bearer {create_token(user.id)}",
        db=_FakeDb(user),
    ) is user


def test_optional_auth_covers_anonymous_invalid_and_inactive_paths():
    assert get_optional_current_user(authorization=None, db=_FakeDb()) is None

    with pytest.raises(HTTPException, match="Token xác thực không hợp lệ"):
        get_optional_current_user(authorization="Basic abc", db=_FakeDb())

    with pytest.raises(HTTPException, match="Token không hợp lệ hoặc đã hết hạn"):
        get_optional_current_user(authorization="Bearer invalid", db=_FakeDb())

    inactive = _user(active=False)
    with pytest.raises(HTTPException, match="đã bị khóa"):
        get_optional_current_user(
            authorization=f"Bearer {create_token(inactive.id)}",
            db=_FakeDb(inactive),
        )

    active = _user(active=True)
    assert get_optional_current_user(
        authorization=f"Bearer {create_token(active.id)}",
        db=_FakeDb(active),
    ) is active


def test_configured_sqlite_engine_allows_fastapi_worker_threads():
    sqlite_options = configured_engine_options("sqlite:///./test.db")
    sqlite_driver_options = configured_engine_options("sqlite+pysqlite:///./test.db")
    postgres_options = configured_engine_options("postgresql+psycopg://db/test")

    assert sqlite_options["connect_args"] == {"check_same_thread": False}
    assert sqlite_driver_options["connect_args"] == {"check_same_thread": False}
    assert "connect_args" not in postgres_options
