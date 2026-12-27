"""Seat inventory generation and pricing."""

from decimal import ROUND_HALF_UP, Decimal

from .models import Seat

PRICE_MULTIPLIER = {
    Seat.Type.STANDARD: Decimal("1"),
    Seat.Type.PREMIUM: Decimal("1.5"),
    Seat.Type.VIP: Decimal("2"),
    Seat.Type.DISABLED: Decimal("0"),
}


def seat_price(base_price: int, seat_type: str) -> int:
    """Integer coins. Money is never a float (0.1 + 0.2 != 0.3)."""
    value = Decimal(base_price) * PRICE_MULTIPLIER[seat_type]
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def create_seats_for_show(show, layout) -> int:
    """One INSERT for the whole auditorium instead of one query per seat."""
    seats = [
        Seat(show=show, label=label, row=row, col=col, type=seat_type,
             price=seat_price(show.base_price, seat_type))
        for label, row, col, seat_type in layout.iter_seats()
    ]
    Seat.objects.bulk_create(seats, batch_size=500)
    return len(seats)
