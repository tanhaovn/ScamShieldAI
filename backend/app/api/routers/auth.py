import base64
import binascii
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.api.dependencies import get_current_user
from backend.app.core.config import GOOGLE_CLIENT_ID
from backend.app.core.security import auth_response, hash_password, resolve_account_type, verify_password
from backend.app.db.database import get_db
from backend.app.db.models import AuthIdentity, User, UserProfile
from backend.app.schemas.auth import (
    GoogleAuthRequest,
    LoginRequest,
    ProfileUpdateRequest,
    PasswordChangeRequest,
    RegisterRequest,
)


router = APIRouter(tags=["Authentication"])


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "avatar_url": user.profile.avatar_url if user.profile else None,
        "role": user.role,
        "account_type": resolve_account_type(user),
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "auth_provider": (
            user.auth_identities[0].provider if user.auth_identities else "password"
        ),
    }


@router.post("/register", status_code=201)
def register_user(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    full_name = " ".join(payload.full_name.strip().split())
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=422, detail="Email không hợp lệ")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email đã được sử dụng")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=full_name,
        role="user",
        is_active=True,
        profile=UserProfile(account_type=payload.account_type),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email đã được sử dụng") from exc
    db.refresh(user)
    return auth_response(user)


@router.post("/login")
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không đúng")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị vô hiệu hóa")
    return auth_response(user)


@router.post("/admin/login")
def login_admin(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không đúng")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị vô hiệu hóa")
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Tài khoản này không có quyền quản trị")
    return auth_response(user)


@router.post("/auth/google")
def authenticate_with_google(
    payload: GoogleAuthRequest,
    db: Session = Depends(get_db),
):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail="Google Sign-In chưa được cấu hình trên máy chủ",
        )

    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Máy chủ chưa cài thư viện google-auth",
        ) from exc

    try:
        identity_data = google_id_token.verify_oauth2_token(
            payload.credential,
            google_requests.Request(),
            GOOGLE_CLIENT_ID,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Google ID token không hợp lệ") from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Không thể xác minh tài khoản Google lúc này",
        ) from exc

    subject = str(identity_data.get("sub") or "").strip()
    email = str(identity_data.get("email") or "").strip().lower()
    email_verified = identity_data.get("email_verified") in {True, "true"}
    if not subject or not email or not email_verified:
        raise HTTPException(
            status_code=401,
            detail="Tài khoản Google chưa xác minh email",
        )

    identity = (
        db.query(AuthIdentity)
        .filter(
            AuthIdentity.provider == "google",
            AuthIdentity.provider_subject == subject,
        )
        .first()
    )
    if not identity or identity.user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Chỉ tài khoản Google đã liên kết với quản trị viên mới được đăng nhập",
        )

    user = identity.user
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị vô hiệu hóa")
    return auth_response(user)


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)


@router.patch("/me")
def update_me(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    full_name = " ".join(payload.full_name.strip().split())
    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="Tên hiển thị phải có ít nhất 2 ký tự")

    current_user.full_name = full_name
    if "avatar_url" in payload.model_fields_set:
        avatar = normalize_avatar(payload.avatar_url)
        if current_user.profile is None:
            current_user.profile = UserProfile()
        current_user.profile.avatar_url = avatar
    if payload.account_type in {"personal", "sme"} and current_user.role != "admin":
        if current_user.profile is None:
            current_user.profile = UserProfile(account_type=payload.account_type)
        else:
            current_user.profile.account_type = payload.account_type
    db.commit()
    db.refresh(current_user)
    return serialize_user(current_user)


def normalize_avatar(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        prefix, encoded = value.split(",", 1)
        if prefix not in {"data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"}:
            raise ValueError("Unsupported image type")
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(BytesIO(raw)) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 16_000_000:
                raise ValueError("Invalid image")
            image = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (256, 256))
            output = BytesIO()
            image.save(output, format="JPEG", quality=80)
        result = "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")
        if len(result) > 60000:
            raise ValueError("Image too large")
        return result
    except (ValueError, binascii.Error, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=422, detail="Ảnh đại diện không hợp lệ. Vui lòng chọn ảnh JPG, PNG hoặc WebP.") from exc


@router.post("/me/password")
def change_password(
    payload: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không đúng")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải khác mật khẩu hiện tại")
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Đổi mật khẩu thành công"}
