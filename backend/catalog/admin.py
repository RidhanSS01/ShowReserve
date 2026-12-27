from django.contrib import admin

from .models import Genre, Language, Movie, Screen, Show


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ("title", "language", "duration_minutes", "is_active")
    list_filter = ("is_active", "language", "genres")
    search_fields = ("title",)


@admin.register(Show)
class ShowAdmin(admin.ModelAdmin):
    list_display = ("movie", "screen", "starts_at", "ends_at", "base_price", "is_cancelled")
    list_filter = ("is_cancelled", "screen")
    date_hierarchy = "starts_at"


@admin.register(Screen)
class ScreenAdmin(admin.ModelAdmin):
    list_display = ("number", "is_active", "created_at")


admin.site.register(Genre)
admin.site.register(Language)
