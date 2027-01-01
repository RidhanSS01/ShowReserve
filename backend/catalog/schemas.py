from datetime import date, datetime

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from ninja import Field, Schema
from pydantic import field_validator

from showreserve.schemas import Text

from .layouts import ScreenLayout

_url = URLValidator(schemes=["http", "https"])


class MovieOut(Schema):
    id: int
    title: str
    description: str
    duration_minutes: int
    release_date: date | None
    poster_url: str
    language: str
    genres: list[str]

    @staticmethod
    def resolve_language(obj) -> str:
        return obj.language.name

    @staticmethod
    def resolve_genres(obj) -> list[str]:
        return [g.name for g in obj.genres.all()]


class ScreenOut(Schema):
    number: int
    layout: dict


class ShowOut(Schema):
    id: int
    starts_at: datetime
    ends_at: datetime
    base_price: int
    screen_number: int
    movie: MovieOut

    @staticmethod
    def resolve_screen_number(obj) -> int:
        return obj.screen.number


class MovieIn(Schema):
    title: Text = Field(min_length=1, max_length=255)
    description: Text = Field(min_length=1, max_length=5000)
    duration_minutes: int = Field(ge=1, le=600)
    release_date: date | None = None
    poster_url: str = Field(default="", max_length=500)
    language: Text = Field(min_length=1, max_length=50)
    genres: list[Text] = Field(min_length=1, max_length=8)

    @field_validator("title", "language")
    @classmethod
    def clean(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("This field is required.")
        return value

    @field_validator("genres")
    @classmethod
    def clean_genres(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(" ".join(v.split()) for v in values if v.strip()))
        if not cleaned or any(len(v) > 50 for v in cleaned):
            raise ValueError("Give 1-8 genres of up to 50 characters.")
        return cleaned

    @field_validator("poster_url")
    @classmethod
    def check_url(cls, value: str) -> str:
        if value:
            try:
                _url(value)
            except DjangoValidationError as exc:
                raise ValueError("Enter a valid http(s) URL.") from exc
        return value


class ScreenIn(Schema):
    number: int = Field(ge=1, le=999)
    layout: ScreenLayout


class ShowIn(Schema):
    movie_id: int
    screen_number: int
    starts_at: datetime
    base_price: int = Field(ge=1, le=100_000)
