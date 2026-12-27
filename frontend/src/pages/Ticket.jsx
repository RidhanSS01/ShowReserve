import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { useParams } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Loaded } from "../components/ui.jsx";
import { formatDateTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

export default function Ticket() {
  const { bookingId } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const [sending, setSending] = useState(false);
  const state = useLoad(() => api.get(`/tickets/${encodeURIComponent(bookingId)}`), [bookingId]);

  const email = async () => {
    setSending(true);
    try {
      toast((await api.post(`/bookings/${bookingId}/email`)).message, "success");
    } catch (e) {
      toast(e.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <Loaded state={state}>
      {(ticket) => (
        <div className="card mx-auto max-w-md text-center">
          <h1 className="text-2xl font-bold">{ticket.movie_title}</h1>
          <p className="muted mb-4">{formatDateTime(ticket.show_time)}</p>
          <p className="mb-4 text-lg">Seats <b>{ticket.seat_labels}</b></p>
          {ticket.status === "confirmed" ? (
            <>
              <div className="mx-auto mb-4 w-max rounded-lg bg-white p-3">
                <QRCodeSVG value={window.location.href} size={180} />
              </div>
              <p className="muted mb-4">Booking {ticket.id}</p>
              {user && (
                <button className="btn" disabled={sending} onClick={email}>
                  {sending ? "Sending..." : "Email me this ticket"}
                </button>
              )}
            </>
          ) : (
            <p className="font-semibold text-rose-600">This booking was cancelled.</p>
          )}
        </div>
      )}
    </Loaded>
  );
}
