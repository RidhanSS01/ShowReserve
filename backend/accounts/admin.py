from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import EmailOTP, User, WalletTransaction


@admin.register(User)
class ShowReserveUserAdmin(UserAdmin):
    list_display = ("username", "email", "full_name", "balance", "is_staff", "is_active", "date_joined")
    search_fields = ("username", "email", "full_name")
    ordering = ("-date_joined",)
    readonly_fields = ("balance", "last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Profile", {"fields": ("full_name", "email", "balance")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "email", "full_name", "password1", "password2")}),
    )


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    """Read-only: the ledger is append-only and written by accounts.wallet."""

    list_display = ("created_at", "user", "kind", "amount", "balance_after", "reference")
    list_filter = ("kind",)
    search_fields = ("user__username", "reference")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ("email", "created_at", "expires_at", "attempts", "consumed_at")
    exclude = ("code_hash",)
    readonly_fields = ("email", "created_at", "expires_at", "attempts", "consumed_at")
