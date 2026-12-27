"""Load demo data: fictional movies, two screens, three days of shows, demo users.

    python manage.py seed_demo

Idempotent: running it again only adds what is missing. Refuses to run with
DEBUG off unless --force is given, because it creates accounts with known passwords.
"""

from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts import wallet
from accounts.models import User, WalletTransaction
from catalog import services
from catalog.layouts import ScreenLayout
from catalog.models import Movie, Screen, Show
from showreserve.errors import Conflict

MOVIES = [
    ("The Last Projectionist", 118, "English", ["Drama"],
     "On the final night of a single-screen cinema, its projectionist has one reel left to play "
     "and one secret left to tell."),
    ("Monsoon Signals", 132, "Hindi", ["Romance", "Drama"],
     "Two radio operators on opposite coasts fall for each other's voices during the worst storm in a century."),
    ("Orbit of Glass", 141, "English", ["Sci-Fi", "Thriller"],
     "A repair crew discovers their space station is orbiting a planet that should not exist."),
    ("Chai & Chaos", 104, "Tamil", ["Comedy"],
     "A tea stall owner accidentally becomes the most trusted stock tipster in Chennai."),
    ("Night Shift at Platform 9", 109, "English", ["Mystery"],
     "A railway clerk notices that the same passenger has boarded the midnight train every night for 40 years."),
    ("Paper Kites", 97, "Telugu", ["Family", "Adventure"],
     "Three siblings build a kite big enough to carry a message to their father across the border."),
]

SLOTS = [time(10, 0), time(13, 30), time(17, 0), time(20, 30)]
PRICES = [150, 180, 200, 250]


def build_layout(rows: int = 10, cols: int = 14) -> ScreenLayout:
    aisles = {5, 10}
    layout = {"rows": []}
    for r in range(rows):
        label = chr(ord("A") + r)
        seat_type = "vip" if r == rows - 1 else "premium" if r >= rows - 4 else "standard"
        layout["rows"].append({
            "row_label": label,
            "seats": [
                {"id": f"{label}{c}", "type": "disabled" if c in aisles else seat_type}
                for c in range(1, cols + 1)
            ],
        })
    return ScreenLayout.model_validate(layout)


class Command(BaseCommand):
    help = "Seed demo movies, screens, shows and users."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=3)
        parser.add_argument("--force", action="store_true", help="Allow running with DEBUG off.")

    def handle(self, *args, days, force, **options):
        if not settings.DEBUG and not force:
            raise CommandError("seed_demo creates accounts with known passwords. Use --force to run without DEBUG.")

        for title, minutes, language, genres, description in MOVIES:
            if not Movie.objects.filter(title=title, is_active=True).exists():
                services.create_movie(
                    title=title, description=description, duration_minutes=minutes,
                    language=language, genres=genres, release_date=date(2026, 1, 1),
                )

        for number in (1, 2):
            if not Screen.objects.filter(number=number, is_active=True).exists():
                services.create_screen(number=number, layout=build_layout())

        created = 0
        now = timezone.now()
        movies = list(Movie.objects.filter(title__in=[m[0] for m in MOVIES], is_active=True).order_by("pk"))
        for day in range(days):
            on = timezone.localdate() + timedelta(days=day)
            for slot_index, slot in enumerate(SLOTS):
                start = timezone.make_aware(datetime.combine(on, slot))
                if start <= now + timedelta(minutes=30):
                    continue
                for number in (1, 2):
                    movie = movies[(day * 4 + slot_index * 2 + number) % len(movies)]
                    if Show.objects.filter(screen__number=number, starts_at=start, is_cancelled=False).exists():
                        continue
                    try:
                        services.create_show(movie_id=movie.pk, screen_number=number,
                                             starts_at=start, base_price=PRICES[slot_index])
                        created += 1
                    except Conflict:
                        pass

        for username, password, is_admin in (("demo", "Demo@12345", False), ("admin", "Admin@12345", True)):
            if User.objects.filter(username=username).exists():
                continue
            factory = User.objects.create_superuser if is_admin else User.objects.create_user
            user = factory(username=username, email=f"{username}@showreserve.local", password=password,
                           full_name=f"{username.title()} User")
            wallet.credit(user.pk, settings.SIGNUP_BONUS_COINS, WalletTransaction.Kind.SIGNUP_BONUS)
            self.stdout.write(f"  user {username!r} / {password!r}{' (admin)' if is_admin else ''}")

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {Movie.objects.filter(is_active=True).count()} movies, "
            f"{Screen.objects.filter(is_active=True).count()} screens, {created} new shows."
        ))
