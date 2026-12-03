"""Outgoing account emails (password reset). Class version: there is no email provider yet.

To add one later, implement `Mailer.send_password_reset` (SMTP, SendGrid, ...) and return it from `get_mailer()`.
Until then:
- development / staging: the reset link is returned to the app and shown on screen (and logged), so the flow can be
  demonstrated. Anyone who knows an email can reset that account there - acceptable only for demo data.
- production: the link is NEVER shown or logged (that would let anyone take over any account); the request is logged
  without the token, and the user is told to contact support."""
import logging

from .config import get_settings
from .models import User

log = logging.getLogger("maganty.mail")


class Mailer:
    async def send_password_reset(self, user: User, link: str) -> str | None:
        """Deliver the link. Returns the link only when it may be shown on screen (never in production)."""
        if get_settings().show_reset_link:
            log.info("password reset link for user %s: %s", user.user_id, link)
            return link
        log.warning("password reset requested for user %s, but no email provider is configured", user.user_id)
        return None


def get_mailer() -> Mailer:
    return Mailer()
