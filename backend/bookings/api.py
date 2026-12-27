"""Customer booking endpoints: /api/v1/holds, /bookings and /tickets.

All state changes are POST or DELETE, so CSRF protection covers every one.
Ownership is part of each lookup: another user's id behaves like a missing id.
"""

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from ninja import Router, Status
from ninja.pagination import paginate
from ninja.security import django_auth

from showreserve import idempotency
from showreserve.errors import NotFound
from showreserve.schemas import Page, TokenPath
from showreserve.throttles import per_ip, per_user

from . import services, tickets
from .models import Booking
from .schemas import BookingOut, CurrentHoldOut, HoldIn, HoldOut, MessageOut, TicketOut

router = Router(auth=django_auth)


def own_booking(request, booking_id: str) -> Booking:
    booking = Booking.objects.select_related("user").filter(pk=booking_id, user=request.user).first()
    if booking is None:
        raise NotFound("Booking not found.")
    return booking


def _with_time_left(hold: dict) -> dict:
    left = parse_datetime(hold["expires_at"]) - timezone.now()
    return hold | {"seconds_left": max(0.0, left.total_seconds())}


@router.post("/holds", response={201: HoldOut}, throttle=per_user("hold", "10/m", "60/h"))
def create_hold(request, payload: HoldIn, key: idempotency.KeyHeader = None):
    """Reserve seats for a few minutes while you pay."""
    return idempotency.run(
        request, key, HoldOut, lambda: services.hold_seats(request.user, payload.show_id, payload.seat_ids),
        status=201, refresh=_with_time_left,
    )


@router.get("/holds/current", response=CurrentHoldOut)
def current_hold(request):
    return {"hold": services.active_hold_for(request.user)}


@router.delete("/holds/{hold_id}", response={204: None})
def release_hold(request, hold_id: TokenPath):
    services.release_hold(request.user, hold_id)
    return Status(204, None)


@router.post("/holds/{hold_id}/confirm", response=BookingOut, throttle=per_user("confirm", "20/m"))
def confirm_hold(request, hold_id: TokenPath, key: idempotency.KeyHeader = None):
    """Pay for a hold. Repeating the call returns the same booking, even without a key."""
    return idempotency.run(request, key, BookingOut, lambda: services.confirm_hold(request.user, hold_id))


@router.get("/bookings", response=list[BookingOut])
@paginate(Page)
def my_bookings(request):
    return Booking.objects.filter(user=request.user).order_by("-created_at")


@router.get("/bookings/{booking_id}", response=BookingOut)
def booking_detail(request, booking_id: TokenPath):
    return own_booking(request, booking_id)


@router.post("/bookings/{booking_id}/cancel", response=BookingOut, throttle=per_user("cancel", "10/m"))
def cancel_booking(request, booking_id: TokenPath):
    return services.cancel_booking(booking_id, user=request.user)


@router.post("/bookings/{booking_id}/email", response=MessageOut, throttle=per_user("ticket_mail", "3/m", "15/h"))
def email_ticket(request, booking_id: TokenPath):
    booking = own_booking(request, booking_id)
    if booking.status != Booking.Status.CONFIRMED:
        raise NotFound("Booking not found.")
    tickets.send_ticket(booking)
    return {"message": "Ticket sent to your email."}


@router.get("/tickets/{booking_id}", response=TicketOut, auth=None, throttle=per_ip("ticket", "30/m"))
def public_ticket(request, booking_id: TokenPath):
    """What a QR scan shows. The random 16-character id is the access token."""
    booking = Booking.objects.filter(pk=booking_id).first()
    if booking is None:
        raise NotFound("Ticket not found.")
    return booking
