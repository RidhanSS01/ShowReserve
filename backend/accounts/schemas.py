from datetime import datetime

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from ninja import Field, Schema
from pydantic import field_validator

from showreserve.schemas import Text

USERNAME_PATTERN = r"^[A-Za-z0-9_]{3,20}$"


def normalize_email(value: str) -> str:
    value = value.strip().lower()
    try:
        validate_email(value)
    except DjangoValidationError as exc:
        raise ValueError("Enter a valid email address.") from exc
    return value


class MessageOut(Schema):
    message: str


class LoginIn(Schema):
    identifier: Text = Field(min_length=1, max_length=254, description="Username or email")
    password: str = Field(min_length=1, max_length=128)


class CodeRequestIn(Schema):
    email: str

    _normalize = field_validator("email")(normalize_email)


class SignupIn(Schema):
    full_name: Text = Field(min_length=1, max_length=100)
    username: str = Field(pattern=USERNAME_PATTERN)
    email: str
    password: str = Field(min_length=8, max_length=128)
    code: str = Field(pattern=r"^\d{6}$")

    _normalize = field_validator("email")(normalize_email)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name is required.")
        return value


class UserOut(Schema):
    username: str
    full_name: str
    email: str
    balance: int
    is_admin: bool
    has_assistant: bool = Field(description="Whether the booking assistant is switched on")

    @staticmethod
    def resolve_has_assistant(obj) -> bool:
        return bool(settings.ASSISTANT_PROVIDER)

    @staticmethod
    def resolve_is_admin(obj) -> bool:
        return obj.is_superuser


class BalanceOut(Schema):
    balance: int


class WalletTransactionOut(Schema):
    kind: str
    amount: int
    balance_after: int
    reference: str
    created_at: datetime
