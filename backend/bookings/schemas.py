from datetime import datetime
from uuid import UUID

from django.utils import timezone
from ninja import Field, Schema

from catalog.schemas import ShowOut

from .services import effective_status


class SeatOut(Schema):
    id: str
    label: str
    row: str
    col: int
    type: str
    price: int
    status: str = Field(description="available | held | booked")

    @staticmethod
    def resolve_id(obj) -> str:
        return str(obj.uuid)

    @staticmethod
    def resolve_status(obj) -> str:
        return effective_status(obj)


class HoldIn(Schema):
    show_id: int
    seat_ids: list[UUID] = Field(min_length=1, max_length=50)


class HoldOut(Schema):
    id: str
    expires_at: datetime
    seconds_left: float = Field(description="Count down from this, not expires_at: the client's clock may be wrong")
    total_price: int
    show: ShowOut
    seats: list[SeatOut]

    @staticmethod
    def resolve_seats(obj):
        return sorted(obj.seats.all(), key=lambda s: (s.row, s.col))

    @staticmethod
    def resolve_seconds_left(obj) -> float:
        return max(0.0, (obj.expires_at - timezone.now()).total_seconds())

    @staticmethod
    def resolve_total_price(obj) -> int:
        return sum(seat.price for seat in obj.seats.all())


class CurrentHoldOut(Schema):
    hold: HoldOut | None


class BookingOut(Schema):
    id: str
    movie_title: str
    show_time: datetime
    seat_labels: str
    total_amount: int
    refund_amount: int
    status: str
    created_at: datetime
    checked_in_at: datetime | None


class TicketOut(Schema):
    """Public view behind the QR code: no user details."""

    id: str
    movie_title: str
    show_time: datetime
    seat_labels: str
    status: str
    checked_in_at: datetime | None


class AdminBookingOut(BookingOut):
    username: str

    @staticmethod
    def resolve_username(obj) -> str:
        return obj.user.username


class MessageOut(Schema):
    message: str
