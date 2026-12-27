from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

User = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """Authenticate with a username or a (case-insensitive) email address.

    Keeps the two safety properties of Django's ModelBackend:
    * inactive (banned) users cannot log in, via either identifier;
    * the password hasher runs even for unknown accounts, so response time does
      not reveal which usernames or emails exist.
    """

    def authenticate(self, request, username=None, password=None, email=None, **kwargs):
        if password is None:
            return None
        user = None
        if email:
            user = User._default_manager.filter(email__iexact=email).first()
        elif username:
            user = User._default_manager.filter(username=username).first()
            if user is None and "@" in username:
                user = User._default_manager.filter(email__iexact=username).first()

        if user is None:
            User().set_password(password)  # equalise timing with the found-user path
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
