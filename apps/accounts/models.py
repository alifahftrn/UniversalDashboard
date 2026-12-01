from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.crypto import salted_hmac


class User(AbstractUser):

    session_version = models.PositiveBigIntegerField(
        default=0,
        editable=False,
    )

    class Meta:
        db_table = "users"
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        return self.username

    def get_session_auth_hash(self):
        if self.session_version == 0:
            return super().get_session_auth_hash()

        return self._versioned_session_auth_hash()

    def get_session_auth_fallback_hash(self):
        if self.session_version == 0:
            yield from super().get_session_auth_fallback_hash()
            return

        for secret in settings.SECRET_KEY_FALLBACKS:
            yield self._versioned_session_auth_hash(
                secret=secret
            )

    def _versioned_session_auth_hash(self, secret=None):
        return salted_hmac(
            "uds.accounts.User.session_auth_hash",
            f"{self.password}:{self.session_version}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()