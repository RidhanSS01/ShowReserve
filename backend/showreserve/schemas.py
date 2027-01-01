"""Input types shared by every app, so bad input gets a 422 instead of a database error."""

from typing import Annotated

from ninja import Field, P, PathEx
from ninja.pagination import LimitOffsetPagination
from pydantic import AfterValidator


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Must not contain null characters.")
    return value


# PostgreSQL text cannot store NUL, so any string that reaches a query must exclude it.
Text = Annotated[str, AfterValidator(_no_nul)]
TokenPath = PathEx[str, P(pattern=r"^[^\x00]*$")]  # a hold or booking id in the URL


class Page(LimitOffsetPagination):
    """?limit=&offset= with an upper bound: past 2^63 PostgreSQL raises an error."""

    class Input(LimitOffsetPagination.Input):
        limit: int = Field(100, ge=1, le=100)
        offset: int = Field(0, ge=0, le=100_000)
