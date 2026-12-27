from email.mime.image import MIMEImage
from io import BytesIO

import qrcode
from django.conf import settings
from django.utils import timezone
from django.utils.html import escape

from accounts import emails

from .models import Booking


def ticket_url(booking: Booking) -> str:
    return f"{settings.FRONTEND_URL}/tickets/{booking.pk}"


def send_ticket(booking: Booking) -> None:
    url = ticket_url(booking)
    buffer = BytesIO()
    qrcode.make(url).save(buffer, format="PNG")
    qr = MIMEImage(buffer.getvalue(), _subtype="png")
    qr.add_header("Content-ID", "<qr_code>")
    qr.add_header("Content-Disposition", "inline", filename="ticket-qr.png")

    when = timezone.localtime(booking.show_time)
    user = booking.user
    details = {
        "Movie": booking.movie_title,
        "Date": f"{when:%a, %d %b %Y}",
        "Time": f"{when:%I:%M %p}",
        "Seats": booking.seat_labels,
        "Paid": f"{booking.total_amount} coins",
        "Booking ID": booking.pk,
    }
    rows = "".join(f"<p><strong>{escape(k)}:</strong> {escape(str(v))}</p>" for k, v in details.items())
    emails.send(
        user.email,
        f"Your ShowReserve ticket: {booking.movie_title}",
        f"Hi {user.full_name}, your ticket: {url}",
        f"""<p>Hi {escape(user.full_name)}, enjoy the show!</p>
            <div style="text-align:center"><img src="cid:qr_code" alt="Ticket QR code" width="200" height="200"></div>
            {rows}
            <p><a href="{escape(url)}">View your ticket online</a></p>""",
        attachments=(qr,),
    )
