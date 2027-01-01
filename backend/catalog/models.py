from django.db import models
from django.db.models import Q
from pgvector.django import VectorField


class Genre(models.Model):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Language(models.Model):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Movie(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    duration_minutes = models.PositiveSmallIntegerField()
    release_date = models.DateField(null=True, blank=True)
    poster_url = models.URLField(max_length=500, blank=True)
    language = models.ForeignKey(Language, on_delete=models.PROTECT, related_name="movies")
    genres = models.ManyToManyField(Genre, related_name="movies")
    # Archived instead of deleted: past shows and bookings keep pointing at it.
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]
        constraints = [
            models.UniqueConstraint(
                fields=["title", "language"], condition=Q(is_active=True), name="movie_active_title_unique"
            ),
        ]

    def __str__(self) -> str:
        return self.title


class MovieEmbedding(models.Model):
    """The meaning of a movie's title, genres and description as a vector. See catalog.embeddings."""

    movie = models.OneToOneField(Movie, on_delete=models.CASCADE, primary_key=True, related_name="embedding")
    vector = VectorField(dimensions=768)
    model = models.CharField(max_length=100)
    text_hash = models.CharField(max_length=64)  # tells when the text changed and the vector is stale

    def __str__(self) -> str:
        return f"Embedding of {self.movie_id}"


class Screen(models.Model):
    number = models.PositiveSmallIntegerField()
    layout = models.JSONField(help_text="Validated by catalog.layouts.ScreenLayout")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(
                fields=["number"], condition=Q(is_active=True), name="screen_active_number_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"Screen {self.number}"


class Show(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.PROTECT, related_name="shows")
    screen = models.ForeignKey(Screen, on_delete=models.PROTECT, related_name="shows")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(help_text="Start + runtime + turnaround; used for overlap checks")
    base_price = models.PositiveIntegerField(help_text="Standard seat price in coins")
    # Cancelled instead of deleted: bookings are refunded and kept for history.
    is_cancelled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["screen", "starts_at"], name="show_screen_start_idx"),
            models.Index(fields=["movie", "starts_at"], name="show_movie_start_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(ends_at__gt=models.F("starts_at")), name="show_ends_after_start"),
        ]

    def __str__(self) -> str:
        return f"{self.movie} @ {self.starts_at:%Y-%m-%d %H:%M} (screen {self.screen.number})"
