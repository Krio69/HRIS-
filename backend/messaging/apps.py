from django.apps import AppConfig


class MessagingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "messaging"

    def ready(self):
        from django.conf import settings
        from django.contrib.auth.signals import user_logged_out
        from django.db.models.signals import post_save

        from messaging.room_services import enroll_new_account
        from messaging.services import go_offline

        user_logged_out.connect(go_offline, dispatch_uid="messaging.go_offline")
        post_save.connect(
            enroll_new_account,
            sender=settings.AUTH_USER_MODEL,
            dispatch_uid="messaging.enroll_new_account",
        )
