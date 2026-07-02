import base64
import io

import qrcode


def generate_qr_base64(booking_reference: str) -> str:
    """Generates a QR code encoding the booking reference, returned as a base64 PNG string for embedding in emails."""
    img = qrcode.make(booking_reference)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")
