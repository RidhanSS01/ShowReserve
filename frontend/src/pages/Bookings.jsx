import { Link } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Empty, Loaded } from "../components/ui.jsx";
import { coins, formatDateTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

export default function Bookings() {
  const { refresh } = useAuth();
  const toast = useToast();
  const state = useLoad(() => api.get("/bookings?limit=50"), []);

  const cancel = async (booking) => {
    if (!window.confirm(`Cancel your booking for ${booking.movie_title}? You'll get 80% back.`)) return;
    try {
      const result = await api.post(`/bookings/${booking.id}/cancel`);
      toast(`Cancelled. ${coins(result.refund_amount)} refunded.`, "success");
      await refresh();
      state.reload();
    } catch (e) {
      toast(e.message);
    }
  };

  return (
    <>
      <h1 className="mb-6 text-3xl font-bold">My bookings</h1>
      <Loaded state={state}>
        {({ items }) => items.length === 0 ? <Empty>No bookings yet.</Empty> : (
          <ul className="space-y-3">
            {items.map((b) => (
              <li key={b.id} className="card flex flex-wrap items-center gap-3">
                <div className="mr-auto">
                  <p className="font-semibold">{b.movie_title}</p>
                  <p className="muted">
                    {formatDateTime(b.show_time)} · seats {b.seat_labels} · {coins(b.total_amount)}
                    {b.checked_in_at && " · checked in"}
                    {b.status === "cancelled" && ` · cancelled, ${coins(b.refund_amount)} refunded`}
                  </p>
                </div>
                {b.status === "confirmed" && (
                  <>
                    <Link className="btn btn-ghost" to={`/tickets/${b.id}`}>Ticket</Link>
                    {!b.checked_in_at && new Date(b.show_time) - Date.now() > 20 * 60 * 1000 && (
                      <button className="btn btn-danger" onClick={() => cancel(b)}>Cancel</button>
                    )}
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
    </>
  );
}
