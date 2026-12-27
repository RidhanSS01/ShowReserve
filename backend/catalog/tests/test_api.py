from datetime import timedelta

import pytest
from django.utils import timezone

from bookings.services import cancel_show
from catalog import services


@pytest.mark.django_db
def test_shows_lists_only_the_next_week_soonest_first(client, movie, screen):
    now = timezone.now()
    shows = [
        services.create_show(movie_id=movie.pk, screen_number=1, starts_at=now + timedelta(days=days), base_price=100)
        for days in (3, 1, 2, 8)
    ]
    cancel_show(shows[2].pk)
    listed = client.get("/api/v1/shows").json()
    assert [s["id"] for s in listed] == [shows[1].pk, shows[0].pk]
    assert listed[0]["movie"]["title"] == movie.title
