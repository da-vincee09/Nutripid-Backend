import logging
import smtplib
from email.message import EmailMessage

from core.config import settings

logger = logging.getLogger(__name__)


def send_new_suggestion_email(
    *, name, contributor_name, description, ingredients_text, steps_text, image_url
) -> None:
    if not (settings.SMTP_USER and settings.SMTP_PASSWORD):
        logger.info("SMTP not configured; skipping suggestion email.")
        return

    message = EmailMessage()
    message["Subject"] = f"[Nutripid] New recipe suggestion: {' '.join(name.split())}"[:200]
    message["From"] = settings.SMTP_USER
    message["To"] = settings.NOTIFY_EMAIL
    message.set_content(
        "\n".join([
            "A user suggested a new recipe for Nutripid.",
            "",
            f"Dish: {name}",
            f"Credit: {contributor_name or 'Anonymous'}",
            f"Description: {description or '-'}",
            f"Photo: {image_url or '-'}",
            "",
            "Ingredients:",
            ingredients_text,
            "",
            "Steps:",
            steps_text,
            "",
            "Review it in the Nutripid admin site (Suggestions page).",
        ])
    )

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(message)
    except Exception:
        logger.exception("Could not send recipe suggestion email.")