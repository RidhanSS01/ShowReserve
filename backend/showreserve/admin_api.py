"""Admin endpoints: /api/v1/admin/... (superusers only, enforced for the whole router)."""

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from ninja import Router, Schema, Status
from ninja.security import SessionAuth

from bookings import services as booking_services
from bookings.models import Booking, Seat
from bookings.schemas import AdminBookingOut, BookingOut, MessageOut
from catalog import services
from catalog.models import Screen
from catalog.schemas import MovieIn, MovieOut, ScreenIn, ScreenOut, ShowIn, ShowOut
from showreserve.errors import Forbidden
from showreserve.schemas import TokenPath


class AdminSession(SessionAuth):
    """401 when signed out, 403 (not 401) when signed in without admin rights."""

    def authenticate(self, request, key):
        user = super().authenticate(request, key)
        if user is not None and not user.is_superuser:
            raise Forbidden("Admins only.")
        return user


router = Router(auth=AdminSession())


class ShowStatsOut(Schema):
    show: ShowOut
    seats_total: int
    seats_sold: int
    revenue: int


@router.post("/movies", response={201: MovieOut})
def add_movie(request, payload: MovieIn):
    movie = services.create_movie(**payload.dict())
    return Status(201, services.get_movie(movie.pk))


@router.delete("/movies/{movie_id}", response={204: None})
def remove_movie(request, movie_id: int):
    """Archives the movie. Refused while it has upcoming shows."""
    services.archive_movie(movie_id)
    return Status(204, None)


@router.get("/screens", response=list[ScreenOut])
def list_screens(request):
    return Screen.objects.filter(is_active=True)


@router.post("/screens", response={201: ScreenOut})
def add_screen(request, payload: ScreenIn):
    return Status(201, services.create_screen(number=payload.number, layout=payload.layout))


@router.delete("/screens/{number}", response={204: None})
def remove_screen(request, number: int):
    services.archive_screen(number)
    return Status(204, None)


@router.get("/shows", response=list[ShowStatsOut])
def show_stats(request):
    """Upcoming shows with occupancy and revenue, aggregated in the database."""
    shows = list(services.upcoming_shows())
    ids = [s.pk for s in shows]
    seats = {
        row["show_id"]: row
        for row in Seat.objects.filter(show_id__in=ids).exclude(type=Seat.Type.DISABLED)
        .values("show_id")
        .annotate(total=Count("pk"), sold=Count("pk", filter=Q(status=Seat.Status.BOOKED)))
        .order_by()
    }
    revenue = dict(
        Booking.objects.filter(show_id__in=ids, status=Booking.Status.CONFIRMED)
        .values("show_id")
        .annotate(total=Coalesce(Sum("total_amount"), 0))
        .order_by()
        .values_list("show_id", "total")
    )
    return [
        {
            "show": show,
            "seats_total": seats.get(show.pk, {}).get("total", 0),
            "seats_sold": seats.get(show.pk, {}).get("sold", 0),
            "revenue": revenue.get(show.pk, 0),
        }
        for show in shows
    ]


@router.post("/shows", response={201: ShowOut})
def add_show(request, payload: ShowIn):
    show = services.create_show(**payload.dict())
    return Status(201, services.upcoming_shows().get(pk=show.pk))


@router.delete("/shows/{show_id}", response=MessageOut)
def cancel_show(request, show_id: int):
    """Cancel a show: every booking is refunded in full and all holds are released."""
    refunded = booking_services.cancel_show(show_id)
    return {"message": f"Show cancelled. {refunded} booking(s) refunded in full."}


@router.get("/shows/{show_id}/bookings", response=list[AdminBookingOut])
def show_bookings(request, show_id: int):
    return Booking.objects.filter(show_id=show_id).select_related("user")


@router.post("/bookings/{booking_id}/cancel", response=BookingOut)
def cancel_booking(request, booking_id: TokenPath):
    return booking_services.cancel_booking(booking_id, refund_percent=100, enforce_cutoff=False)


@router.post("/bookings/{booking_id}/check-in", response=BookingOut)
def check_in(request, booking_id: TokenPath):
    """Admit a ticket holder. A second scan of the same ticket is refused."""
    return booking_services.check_in(booking_id)
