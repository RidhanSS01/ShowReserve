import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from bookings.inventory import create_seats_for_show
from showreserve.errors import Conflict, DomainError, NotFound

from . import search
from .layouts import ScreenLayout
from .models import Genre, Language, Movie, Screen, Show

logger = logging.getLogger(__name__)


def movies():
    """Active movies with relations preloaded (3 queries however many rows)."""
    return Movie.objects.filter(is_active=True).select_related("language").prefetch_related("genres")


def upcoming_shows():
    return (
        Show.objects.filter(is_cancelled=False, starts_at__gt=timezone.now())
        .select_related("screen", "movie__language")
        .prefetch_related("movie__genres")
        .order_by("starts_at")
    )


def get_movie(movie_id: int) -> Movie:
    movie = movies().filter(pk=movie_id).first()
    if movie is None:
        raise NotFound("Movie not found.")
    return movie


def search_movies(raw: str) -> list[Movie]:
    """Apply the filters found in the query, then rank what's left by text similarity."""
    catalog = list(movies())
    if not raw.strip():
        return catalog
    q = search.parse(
        raw,
        languages=sorted({m.language.name for m in catalog}),
        genres=sorted({g.name for m in catalog for g in m.genres.all()}),
    )
    results = catalog
    if q.language:
        results = [m for m in results if m.language.name == q.language]
    if q.genres:
        results = [m for m in results if q.genres & {g.name for g in m.genres.all()}]
    if q.max_minutes:
        results = [m for m in results if m.duration_minutes <= q.max_minutes]
    if q.max_price is not None or q.day_offset is not None:
        shows = upcoming_shows()
        if q.max_price is not None:
            shows = shows.filter(base_price__lte=q.max_price)
        if q.day_offset is not None:
            shows = shows.filter(starts_at__date=timezone.localdate() + timedelta(days=q.day_offset))
        playing = set(shows.values_list("movie_id", flat=True))
        results = [m for m in results if m.pk in playing]
    if q.text:
        documents = {
            m.pk: f"{m.title} {m.title} {m.description} {' '.join(g.name for g in m.genres.all())}"
            for m in results
        }
        scores = search.rank(q.text, documents)
        results = sorted((m for m in results if m.pk in scores), key=lambda m: -scores[m.pk])
    return results


@transaction.atomic
def create_movie(*, title, description, duration_minutes, language: str, genres: list[str],
                 release_date=None, poster_url="") -> Movie:
    lang = Language.objects.filter(name__iexact=language).first() or Language.objects.create(name=language)
    try:
        with transaction.atomic():
            movie = Movie.objects.create(
                title=title, description=description, duration_minutes=duration_minutes,
                release_date=release_date, poster_url=poster_url, language=lang,
            )
    except IntegrityError as exc:
        raise Conflict("That movie already exists in this language.", code="movie_exists") from exc
    movie.genres.set(
        [Genre.objects.filter(name__iexact=g).first() or Genre.objects.create(name=g) for g in genres]
    )
    logger.info("catalog.movie_created id=%s", movie.pk)
    return movie


def archive_movie(movie_id: int) -> None:
    movie = get_movie(movie_id)
    if upcoming_shows().filter(movie=movie).exists():
        raise Conflict("This movie has upcoming shows. Cancel them first.", code="movie_has_shows")
    movie.is_active = False
    movie.save(update_fields=["is_active"])


def create_screen(*, number: int, layout: ScreenLayout) -> Screen:
    try:
        with transaction.atomic():
            return Screen.objects.create(number=number, layout=layout.as_json())
    except IntegrityError as exc:
        raise Conflict(f"Screen {number} already exists.", code="screen_exists") from exc


def archive_screen(number: int) -> None:
    screen = Screen.objects.filter(number=number, is_active=True).first()
    if screen is None:
        raise NotFound("Screen not found.")
    if upcoming_shows().filter(screen=screen).exists():
        raise Conflict(f"Screen {number} has upcoming shows. Cancel them first.", code="screen_has_shows")
    screen.is_active = False
    screen.save(update_fields=["is_active"])


def create_show(*, movie_id: int, screen_number: int, starts_at: datetime, base_price: int) -> Show:
    if timezone.is_naive(starts_at):
        starts_at = timezone.make_aware(starts_at)
    if starts_at <= timezone.now():
        raise DomainError("Show time must be in the future.", code="show_in_past", status=422)
    movie = get_movie(movie_id)
    ends_at = starts_at + timedelta(minutes=movie.duration_minutes + settings.SHOW_TURNAROUND_MINUTES)

    with transaction.atomic():
        # Locking the screen row serialises show creation per screen, so two admins
        # can't create overlapping shows at the same moment.
        screen = Screen.objects.select_for_update().filter(number=screen_number, is_active=True).first()
        if screen is None:
            raise NotFound("Screen not found.")
        # [a1, a2) and [b1, b2) overlap iff a1 < b2 and b1 < a2.
        clash = Show.objects.filter(
            screen=screen, is_cancelled=False, starts_at__lt=ends_at, ends_at__gt=starts_at
        ).select_related("movie").first()
        if clash:
            raise Conflict(
                f"Overlaps with '{clash.movie.title}' on screen {screen_number} "
                f"({timezone.localtime(clash.starts_at):%d %b %H:%M}-{timezone.localtime(clash.ends_at):%H:%M}).",
                code="show_overlap",
            )
        show = Show.objects.create(
            movie=movie, screen=screen, starts_at=starts_at, ends_at=ends_at, base_price=base_price
        )
        created = create_seats_for_show(show, ScreenLayout.model_validate(screen.layout))
    logger.info("catalog.show_created show=%s seats=%d", show.pk, created)
    return show
