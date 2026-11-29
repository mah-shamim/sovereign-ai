from pydantic import BaseModel, Field, EmailStr
from typing import Literal

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=200)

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
