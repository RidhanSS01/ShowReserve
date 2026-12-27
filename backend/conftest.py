from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts import wallet
from accounts.models import User, WalletTransaction
from catalog import services as catalog
from catalog.layouts import ScreenLayout


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@pytest.fixture
def make_user(db):
    def make(username="alice", coins=1500, **extra):
        user = User.objects.create_user(
            username=username, email=f"{username}@example.com", password="Str0ng!pass",
            full_name=username.title(), **extra,
        )
        if coins:
            wallet.credit(user.pk, coins, WalletTransaction.Kind.SIGNUP_BONUS)
        user.refresh_from_db()
        return user

    return make


@pytest.fixture
def movie(db):
    return catalog.create_movie(
        title="Orbit of Glass", description="A space station repair crew.", duration_minutes=120,
        language="English", genres=["Sci-Fi"],
    )


@pytest.fixture
def screen(db):
    layout = {"rows": [
        {"row_label": "A", "seats": [{"id": f"A{i}", "type": "standard"} for i in range(1, 5)]},
        {"row_label": "B", "seats": [{"id": "B1", "type": "vip"}, {"id": "B2", "type": "disabled"}]},
    ]}
    return catalog.create_screen(number=1, layout=ScreenLayout.model_validate(layout))


@pytest.fixture
def show(movie, screen):
    return catalog.create_show(
        movie_id=movie.pk, screen_number=1, starts_at=timezone.now() + timedelta(days=1), base_price=100
    )


@pytest.fixture
def seat(show):
    """seat("A1") -> that seat's id as a string."""
    def get(label):
        return str(show.seats.get(label=label).uuid)

    return get
