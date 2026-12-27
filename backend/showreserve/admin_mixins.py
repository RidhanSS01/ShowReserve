"""Django admin building blocks."""


class ReadOnlyAdminMixin:
    """View only. For models whose changes must go through the service layer.

    A direct edit here would skip refunds, seat generation and overlap checks. Use
    the app's admin page or /api/v1/admin/... instead. Works on inlines too.
    """

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
