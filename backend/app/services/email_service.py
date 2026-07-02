"""
Email delivery via Resend (https://resend.com — generous free tier, simple
REST API, no SMTP setup). Swap the send_email() internals for any other
provider (Brevo, SendGrid) without touching callers.
"""
import httpx

from app.config import settings
from app.services.qr_service import generate_qr_base64

RESEND_API_URL = "https://api.resend.com/emails"


async def send_email(to: str, subject: str, html: str, attachments: list[dict] | None = None) -> None:
    if not settings.RESEND_API_KEY:
        # Dev fallback: log instead of failing hard when no API key is configured.
        print(f"[email:dev-mode] to={to} subject={subject}")
        return

    payload = {
        "from": settings.EMAIL_FROM,
        "to": [to],
        "subject": subject,
        "html": html,
    }
    if attachments:
        payload["attachments"] = attachments

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            RESEND_API_URL,
            json=payload,
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            timeout=10,
        )
        resp.raise_for_status()


async def send_booking_confirmation_email(booking, customer_email: str) -> None:
    qr_b64 = generate_qr_base64(booking.booking_reference)
    html = f"""
    <h2>Booking Confirmed</h2>
    <p>Your booking reference is <strong>{booking.booking_reference}</strong>.</p>
    <p>Total: ${booking.total_amount}</p>
    <p>Show your QR code ticket at entry:</p>
    <img src="cid:qr-ticket" alt="QR Ticket" />
    """
    attachments = [{
        "filename": "ticket-qr.png",
        "content": qr_b64,
    }]
    await send_email(customer_email, "Your Tickit Booking Confirmation", html, attachments)


async def send_waitlist_offer_email(entry, seat) -> None:
    from app.database import AsyncSessionLocal
    from app.models.user import User
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.id == entry.customer_id))
        customer = result.scalar_one_or_none()
        if not customer:
            return

    offer_url = f"{settings.FRONTEND_URL}/waitlist-offer.html?entryId={entry.id}&token={entry.offer_token}"
    html = f"""
    <h2>A Seat Just Opened Up</h2>
    <p>A seat in your waitlisted category is available. Complete your booking within
    {settings.WAITLIST_OFFER_TTL_SECONDS // 60} minutes or it will be offered to the next person in line.</p>
    <p><a href="{offer_url}">Complete your booking</a></p>
    """
    await send_email(customer.email, "Seat Available — Complete Your Booking", html)
