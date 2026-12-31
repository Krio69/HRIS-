from django.apps import AppConfig


class MessagingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "messaging"

    def ready(self):
        from django.contrib.auth.signals import user_logged_out

        from messaging.services import go_offline

        user_logged_out.connect(go_offline, dispatch_uid="messaging.go_offline")
