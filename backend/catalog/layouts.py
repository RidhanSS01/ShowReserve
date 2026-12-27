"""Seat layout validation.

A screen layout is JSON written by the admin seat-layout editor (or uploaded as
a file), so it is validated strictly before it is stored and used to generate
seats for every show on that screen.
"""

import re
from collections.abc import Iterator
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

SEAT_ID = re.compile(r"^([A-Z]{1,2})(\d{1,3})$")
SeatType = Literal["standard", "premium", "vip", "disabled"]  # "disabled" = aisle/gap


class LayoutSeat(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    type: SeatType = "standard"


class LayoutRow(BaseModel):
    model_config = ConfigDict(extra="ignore")
    row_label: str | None = Field(default=None, validation_alias=AliasChoices("row_label", "row"))
    seats: list[LayoutSeat] = Field(min_length=1, max_length=60)


class ScreenLayout(BaseModel):
    model_config = ConfigDict(extra="ignore")
    rows: list[LayoutRow] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def check_seats(self) -> "ScreenLayout":
        seen: set[str] = set()
        bookable = 0
        for row in self.rows:
            for seat in row.seats:
                match = SEAT_ID.match(seat.id)
                if not match:
                    raise ValueError(f"Invalid seat id {seat.id!r}: expected a row letter and a number, like 'A12'.")
                if row.row_label and match.group(1) != row.row_label:
                    raise ValueError(f"Seat {seat.id} does not belong to row {row.row_label}.")
                if seat.id in seen:
                    raise ValueError(f"Duplicate seat id {seat.id}.")
                seen.add(seat.id)
                bookable += seat.type != "disabled"
        if bookable == 0:
            raise ValueError("A layout needs at least one bookable seat.")
        return self

    def iter_seats(self) -> Iterator[tuple[str, str, int, str]]:
        """Yield (label, row, column, type) for every seat."""
        for row in self.rows:
            for seat in row.seats:
                match = SEAT_ID.match(seat.id)
                yield seat.id, match.group(1), int(match.group(2)), seat.type

    def as_json(self) -> dict:
        return {
            "rows": [
                {
                    "row_label": row.row_label or SEAT_ID.match(row.seats[0].id).group(1),
                    "seats": [{"id": s.id, "type": s.type} for s in row.seats],
                }
                for row in self.rows
            ]
        }
