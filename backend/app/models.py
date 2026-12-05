from pydantic import BaseModel, Field, EmailStr
from typing import Literal

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=200)
    otp: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=12, max_length=40)

class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=30, max_length=500)

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    language: Literal["en", "bn"] = "en"

class DocumentIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=100000)

class TransactionIn(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=120)
    amount: float = Field(gt=0, le=1_000_000_000)
    currency: str = Field(pattern="^[A-Z]{3}$")
    country: str = Field(min_length=2, max_length=2)
    channel: str = Field(min_length=2, max_length=40)

class AlertDecision(BaseModel):
    status: Literal["open", "reviewed", "closed"]
    reviewer_note: str = Field(default="", max_length=2000)

class ApprovalCreate(BaseModel):
    action_type: str = Field(min_length=3, max_length=120, pattern=r"^[a-zA-Z0-9_.:-]+$")
    resource_type: str = Field(min_length=2, max_length=80)
    resource_id: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=5, max_length=2000)
    payload: dict = Field(default_factory=dict)

class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    comments: str = Field(default="", max_length=2000)

class MfaConfirmIn(BaseModel):
    otp: str = Field(pattern=r"^\d{6}$")


class RecoveryCodeRegenerateIn(BaseModel):
    password: str = Field(min_length=12, max_length=200)


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetCompleteIn(BaseModel):
    token: str = Field(min_length=32, max_length=500)
    password: str = Field(min_length=12, max_length=200)
