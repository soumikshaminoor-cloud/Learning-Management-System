from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    """Authenticate with either the username or the e-mail address (case-insensitive)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if not username or password is None:
            return None
        matches = User.objects.filter(Q(username__iexact=username) | Q(email__iexact=username))
        user = matches.filter(username=username).first() or matches.first()
        if user is None:
            User().set_password(password)  # constant-ish timing for unknown users
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
