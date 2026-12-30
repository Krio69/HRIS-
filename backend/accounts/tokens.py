from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """Make verification links single-use when the verified flag changes."""

    def _make_hash_value(self, user, timestamp):
        return (
            f"{user.pk}{user.password}{user.last_login}{timestamp}"
            f"{user.email}{user.email_verified}"
        )


email_verification_token = EmailVerificationTokenGenerator()
