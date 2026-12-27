from django.contrib import admin

from showreserve.admin_mixins import ReadOnlyAdminMixin

from .models import Booking, BookingSeat, Seat, SeatHold


class BookingSeatInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = BookingSeat
    extra = 0


@admin.register(Booking)
class BookingAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id", "movie_title", "show_time", "user", "status", "total_amount", "refund_amount",
        "checked_in_at", "created_at",
    )
    list_filter = ("status",)
    search_fields = ("id", "user__username", "movie_title")
    inlines = [BookingSeatInline]


@admin.register(SeatHold)
class SeatHoldAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "show", "created_at", "expires_at")

    def has_delete_permission(self, request, obj=None):
        # Safe: a pre_delete signal frees the seats.
        return admin.ModelAdmin.has_delete_permission(self, request, obj)


@admin.register(Seat)
class SeatAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("label", "show", "type", "price", "status", "held_until")
    list_filter = ("status", "type")
    search_fields = ("label",)
