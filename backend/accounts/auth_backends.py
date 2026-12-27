from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from showreserve import limits

User = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """Authenticate with a username or an email address, both case-insensitive.

    Keeps the two safety properties of Django's ModelBackend:
    * inactive (banned) users cannot log in, via either identifier;
    * the password hasher runs even for unknown accounts, so response time does
      not reveal which usernames or emails exist.

    Also limits attempts per account, whatever IP they come from. It lives here so
    that the API and the Django admin login are both covered.
    """

    def authenticate(self, request, username=None, password=None, email=None, **kwargs):
        if password is None:
            return None
        user = None
        if email:
            user = User._default_manager.filter(email__iexact=email).first()
        elif username:
            user = User._default_manager.filter(username__iexact=username).first()
            if user is None and "@" in username:
                user = User._default_manager.filter(email__iexact=username).first()

        # Username and email share one budget. Unknown identifiers are limited too, so
        # a lockout does not show whether an account exists.
        subject = user.pk if user else (email or username or "").lower()
        window = settings.LOGIN_WINDOW_SECONDS
        # Count before checking the password, so parallel guesses cannot slip past.
        if limits.hit("login", subject, window) > settings.LOGIN_MAX_ATTEMPTS:
            if request is not None:
                request.login_retry_after = limits.retry_after("login", subject, window)
            return None

        if user is None:
            User().set_password(password)  # equalise timing with the found-user path
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            limits.reset("login", subject)
            return user
        return None
