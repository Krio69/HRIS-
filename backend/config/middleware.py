from django.conf import settings


class HostingMiddleware:
    """Adapt requests and responses to the proxy that serves the application."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # The trusted proxy overwrites X-Real-IP, so a visitor cannot choose their own
        # address to escape rate limits. X-Forwarded-For can contain visitor input.
        real_ip = request.META.get("HTTP_X_REAL_IP", "").strip()
        if settings.TRUST_PROXY_HEADERS and real_ip:
            request.META["REMOTE_ADDR"] = real_ip

        response = self.get_response(request)
        # Employee data must never be kept by a CDN or a shared browser.
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "private, no-store"
        return response
