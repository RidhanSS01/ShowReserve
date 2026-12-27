from django.contrib import admin

from .models import Booking, BookingSeat, Seat, SeatHold


class BookingSeatInline(admin.TabularInline):
    model = BookingSeat
    extra = 0
    readonly_fields = ("seat", "price", "is_active")
    can_delete = False


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "movie_title", "show_time", "user", "status", "total_amount", "refund_amount", "created_at")
    list_filter = ("status",)
    search_fields = ("id", "user__username", "movie_title")
    readonly_fields = [f.name for f in Booking._meta.fields]
    inlines = [BookingSeatInline]

    def has_add_permission(self, request):
        return False  # bookings are created through the API so the wallet stays consistent


@admin.register(SeatHold)
class SeatHoldAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "show", "created_at", "expires_at")


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ("label", "show", "type", "price", "status", "held_until")
    list_filter = ("status", "type")
    search_fields = ("label",)
