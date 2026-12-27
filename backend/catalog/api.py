"""Public catalog: /api/v1/movies and /api/v1/shows. Admin writes live in showreserve.admin_api."""

from datetime import timedelta

from django.utils import timezone
from ninja import Router

from bookings.models import Seat
from bookings.schemas import SeatOut
from showreserve.errors import NotFound
from showreserve.throttles import per_ip

from . import services
from .schemas import MovieOut, ShowOut

router = Router()


@router.get("/movies", response=list[MovieOut], throttle=per_ip("search", "60/m"))
def list_movies(request, q: str = ""):
    """All movies, or a natural-language search: `?q=funny tamil movie under 2 hours`."""
    return services.search_movies(q[:200])


@router.get("/movies/{movie_id}", response=MovieOut)
def movie_detail(request, movie_id: int):
    return services.get_movie(movie_id)


@router.get("/movies/{movie_id}/shows", response=list[ShowOut])
def movie_shows(request, movie_id: int):
    return services.upcoming_shows().filter(movie=services.get_movie(movie_id))


@router.get("/shows", response=list[ShowOut])
def coming_shows(request):
    """Every show in the next 7 days, soonest first."""
    return services.upcoming_shows().filter(starts_at__lt=timezone.now() + timedelta(days=7))


@router.get("/shows/{show_id}", response=ShowOut)
def show_detail(request, show_id: int):
    show = services.upcoming_shows().filter(pk=show_id).first()
    if show is None:
        raise NotFound("Show not found or no longer open for booking.")
    return show


@router.get("/shows/{show_id}/seats", response=list[SeatOut])
def show_seats(request, show_id: int):
    """Seat map. Seats whose hold has expired are reported as available."""
    if not services.upcoming_shows().filter(pk=show_id).exists():
        raise NotFound("Show not found or no longer open for booking.")
    return Seat.objects.filter(show_id=show_id).order_by("row", "col")
