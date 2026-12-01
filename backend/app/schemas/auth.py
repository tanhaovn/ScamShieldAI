from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
EmailInput = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)]
AccountType = Literal["personal", "sme"]


class RegisterRequest(BaseModel):
    email: EmailInput
    password: str = Field(min_length=8, max_length=128)
    full_name: DisplayName
    account_type: AccountType = "personal"


class LoginRequest(BaseModel):
    email: EmailInput
    password: str = Field(min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(min_length=20, max_length=16384)


class ProfileUpdateRequest(BaseModel):
    full_name: DisplayName
    avatar_url: str | None = Field(default=None, max_length=70000)
    account_type: AccountType | None = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
