import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Stamp } from "../components/art.jsx";
import { Confirm, Empty, Loaded, PageTitle } from "../components/ui.jsx";
import { coins, formatDay, formatTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useFilms } from "../useFilms.js";
import { useLoad } from "../useLoad.js";

const CANCEL_CUTOFF_MS = 20 * 60 * 1000;

function Booking({ booking: b, film, onCancel }) {
  const cancelled = b.status === "cancelled", starts = new Date(b.show_time);
  const note = cancelled ? `Cancelled, ${coins(b.refund_amount)} refunded` : b.checked_in_at ? "Checked in" : null;
  return (
    <li className={`ticket flex overflow-hidden rounded-xl bg-panel [--cut:7rem] sm:[--cut:9rem]`}>
      <Stamp film={film} className={`w-28 shrink-0 sm:w-36 ${cancelled ? "opacity-60 grayscale" : ""}`} />
      <div className="flex min-h-32 flex-1 flex-wrap items-center gap-x-6 gap-y-3 py-4 pr-5 pl-6">
        <div className="mr-auto">
          <h3 className="text-xl leading-tight font-bold">{b.movie_title}</h3>
          <p className="mt-1">{formatDay(b.show_time)}, {formatTime(b.show_time)}</p>
          <p className="soft">{b.seat_labels.includes(" ") ? "Seats" : "Seat"} {b.seat_labels.split(" ").join(", ")}, {coins(b.total_amount)}</p>
          {note && <p className="mt-1 font-semibold">{note}</p>}
        </div>
        {!cancelled && (
          <div className="flex gap-2">
            <Link className="btn btn-small" to={`/tickets/${b.id}`}>Ticket</Link>
            {!b.checked_in_at && starts - Date.now() > CANCEL_CUTOFF_MS && (
              <button className="btn btn-quiet btn-small" onClick={onCancel}>Cancel</button>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

export default function Bookings() {
  const { refresh } = useAuth();
  const toast = useToast();
  const filmFor = useFilms();
  const [ask, setAsk] = useState(null);
  const state = useLoad(() => api.get("/bookings?limit=50"), []);

  const cancel = async (booking) => {
    try {
      const result = await api.post(`/bookings/${booking.id}/cancel`);
      toast(`Cancelled. ${coins(result.refund_amount)} refunded.`, "success");
      await refresh();
      state.reload();
    } catch (e) {
      toast(e.message);
    }
  };
  const askCancel = (b) => setAsk({
    title: `Cancel ${b.movie_title}?`,
    text: `You'll get ${coins(Math.floor(b.total_amount * 0.8))} back, 80% of what you paid.`,
    action: "Cancel booking",
    onYes: () => cancel(b),
  });

  return (
    <div className="pt-10">
      <PageTitle>Your bookings</PageTitle>
      <Loaded state={state}>
        {({ items }) => {
          const isOver = (b) => b.status === "cancelled" || new Date(b.show_time) < Date.now();
          const groups = [["Coming up", items.filter((b) => !isOver(b)).reverse()], ["Past and cancelled", items.filter(isOver)]];
          return items.length === 0 ? (
            <Empty title="No tickets yet"><Link className="link" to="/">See what&apos;s on</Link></Empty>
          ) : groups.map(([name, list]) => list.length > 0 && (
            <section key={name} className="mb-10">
              <h2 className="mb-4 text-xl font-bold">{name}</h2>
              <ul className="space-y-4">
                {list.map((b) => <Booking key={b.id} booking={b} film={filmFor(b.movie_title)} onCancel={() => askCancel(b)} />)}
              </ul>
            </section>
          ));
        }}
      </Loaded>
      <Confirm ask={ask} onClose={() => setAsk(null)} />
    </div>
  );
}
