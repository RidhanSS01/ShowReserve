from django.contrib import admin

from showreserve.admin_mixins import ReadOnlyAdminMixin

from . import embeddings
from .models import Genre, Language, Movie, Screen, Show


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ("title", "language", "duration_minutes", "is_active")
    list_filter = ("is_active", "language", "genres")
    search_fields = ("title",)
    readonly_fields = ("is_active",)  # archiving is refused while shows are upcoming; see services.archive_movie

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        embeddings.index([form.instance])  # after the genres are saved, since they are part of the text


@admin.register(Show)
class ShowAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("movie", "screen", "starts_at", "ends_at", "base_price", "is_cancelled")
    list_filter = ("is_cancelled", "screen")
    date_hierarchy = "starts_at"


@admin.register(Screen)
class ScreenAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("number", "is_active", "created_at")


admin.site.register(Genre)
admin.site.register(Language)
