import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { useParams } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Scene, inksOf } from "../components/art.jsx";
import { Loaded } from "../components/ui.jsx";
import { formatDateTime, formatDay, formatTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useFilms } from "../useFilms.js";
import { useLoad } from "../useLoad.js";

const Fact = ({ label, children }) => (
  <div><dt className="text-sm opacity-80">{label}</dt><dd className="text-xl leading-tight font-bold">{children}</dd></div>
);

export default function Ticket() {
  const { bookingId } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const filmFor = useFilms();
  const [sending, setSending] = useState(false);
  const [checking, setChecking] = useState(false);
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

  const checkIn = async () => {
    setChecking(true);
    try {
      await api.post(`/admin/bookings/${encodeURIComponent(bookingId)}/check-in`);
      toast("Checked in. Let them through.", "success");
    } catch (e) {
      toast(e.message);
    } finally {
      state.reload();
      setChecking(false);
    }
  };

  return (
    <Loaded state={state}>
      {(ticket) => {
        const film = filmFor(ticket.movie_title), inks = inksOf(film);
        const cancelled = ticket.status !== "confirmed", used = Boolean(ticket.checked_in_at);
        return (
          <div className="mx-auto max-w-4xl pt-10">
            {/* Side by side with the stub on the right; on a phone the stub is below. */}
            <article className={`ticket-tall ticket-turns grid overflow-hidden rounded-2xl [--cut:21rem] md:grid-cols-[1fr_17rem] md:[--cut:calc(100%-17rem)] ${cancelled ? "grayscale" : ""}`}>
              <div className="relative h-[21rem] overflow-hidden md:h-auto md:min-h-[21rem] p-7 sm:p-9" style={{ background: inks.bg, color: inks.text }}>
                <Scene film={film} box="0 112 200 186" className="absolute right-0 bottom-0 h-36 opacity-90 sm:h-64" />
                <h1 className="title relative max-w-[90%] text-4xl sm:text-5xl">{ticket.movie_title}</h1>
                <dl className="relative mt-7 grid w-max gap-4">
                  <Fact label="When">{formatDay(ticket.show_time)}, {formatTime(ticket.show_time)}</Fact>
                  <Fact label="Seats">{ticket.seat_labels.split(" ").join(", ")}</Fact>
                </dl>
              </div>
              <div className="flex flex-col items-center justify-center gap-3 border-t-2 border-dashed border-line bg-panel p-7 text-center md:border-t-0 md:border-l-2">
                {cancelled ? <p className="text-xl font-bold">This booking was cancelled.</p> : (
                  <>
                    <div className={`rounded-lg bg-white p-3 ${used ? "opacity-30" : ""}`}><QRCodeSVG value={window.location.href} size={168} /></div>
                    <p className="soft text-sm">{!used && <>Show this at the door<br /></>}No. {ticket.id}</p>
                    {used && <p className="font-bold text-danger">Already used: checked in {formatDateTime(ticket.checked_in_at)}.</p>}
                  </>
                )}
              </div>
            </article>
            {!cancelled && (
              <div className="mt-6 flex flex-wrap justify-center gap-3">
                {user?.is_admin && !used && <button className="btn" disabled={checking} onClick={checkIn}>Check in</button>}
                {user && <button className="btn btn-quiet" disabled={sending} onClick={email}>{sending ? "Sending…" : "Email me this ticket"}</button>}
              </div>
            )}
          </div>
        );
      }}
    </Loaded>
  );
}
