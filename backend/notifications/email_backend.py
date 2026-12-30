import sys
from typing import TextIO

from django.core.mail.backends.base import BaseEmailBackend


class RedactedConsoleEmailBackend(BaseEmailBackend):
    """A development console backend that never prints email contents or addresses."""

    def __init__(self, fail_silently: bool = False, stream: TextIO | None = None):
        super().__init__(fail_silently=fail_silently)
        self.stream = stream or sys.stdout

    def send_messages(self, email_messages) -> int:
        messages = list(email_messages)
        if not messages:
            return 0
        self.stream.write(
            f"HRIS development email: {len(messages)} message(s); content redacted.\n"
        )
        self.stream.flush()
        return len(messages)
