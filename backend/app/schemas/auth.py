from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
EmailInput = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)]


class RegisterRequest(BaseModel):
    email: EmailInput
    password: str = Field(min_length=8, max_length=128)
    full_name: DisplayName


class LoginRequest(BaseModel):
    email: EmailInput
    password: str = Field(min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(min_length=20, max_length=16384)


class ProfileUpdateRequest(BaseModel):
    full_name: DisplayName
