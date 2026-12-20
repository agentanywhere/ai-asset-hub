"""Auth request/response schemas."""
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.user import Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str | None = None
    role: Role = Role.VIEWER
    organization_id: str | None = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=256)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=24, max_length=512)
    new_password: str = Field(min_length=8, max_length=256)


class UserRead(BaseModel):
    id: str
    email: str
    role: Role
    full_name: str | None
    is_active: bool
    organization_id: str | None = None

    class Config:
        from_attributes = True


class ApiKeyCreate(BaseModel):
    name: str | None = None


class ApiKeyCreated(BaseModel):
    """Returned once: plain key is never stored or shown again."""
    id: str
    name: str | None
    key: str  # e.g. ahub_xxxx - client must store this
    key_prefix: str


class ApiKeyRead(BaseModel):
    """Stored key (no secret) — for list UI."""
    id: str
    name: str | None
    key_prefix: str
    created_at: datetime
    revoked: bool = False
