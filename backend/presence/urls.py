from django.urls import path

from presence.views import CheckInView, CheckOutView, MyPresenceView, OrganisationPresenceView

urlpatterns = [
    path("me/", MyPresenceView.as_view(), name="my-presence"),
    path("check-in/", CheckInView.as_view(), name="presence-check-in"),
    path("check-out/", CheckOutView.as_view(), name="presence-check-out"),
    path("sessions/", OrganisationPresenceView.as_view(), name="presence-sessions"),
]
