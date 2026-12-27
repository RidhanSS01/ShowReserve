import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Loaded } from "../components/ui.jsx";
import { coins, formatDateTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

const TYPE_STYLE = {
  standard: "border-sky-500 text-sky-700 dark:text-sky-300",
  premium: "border-amber-500 text-amber-700 dark:text-amber-300",
  vip: "border-fuchsia-500 text-fuchsia-700 dark:text-fuchsia-300",
};
const MAX_SEATS = 10;

/** Turn the server's remaining time into a local deadline, so a wrong device clock doesn't matter. */
const withDeadline = (hold) => hold && { ...hold, deadline: Date.now() + hold.seconds_left * 1000 };

function useCountdown(deadline, onExpire) {
  const [left, setLeft] = useState(null);
  useEffect(() => {
    if (!deadline) return undefined;
    const tick = () => {
      // Round up: reaching 0 early would reload a hold the server still considers active.
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setLeft(seconds);
      if (seconds === 0) {
        clearInterval(timer);
        onExpire();
      }
    };
    const timer = setInterval(tick, 1000);
    tick();
    return () => clearInterval(timer);
  }, [deadline, onExpire]);
  return left === null ? "" : `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
}

function SeatMap({ seats, selected, onToggle }) {
  const rows = Object.entries(Object.groupBy(seats, (s) => s.row))
    .sort(([a], [b]) => a.length - b.length || a.localeCompare(b));
  return (
    <div className="card overflow-x-auto">
      <p className="muted mx-auto mb-6 w-2/3 border-t-4 border-indigo-500 pt-1 text-center">Screen</p>
      <div className="mx-auto flex w-max flex-col gap-2">
        {rows.map(([row, rowSeats]) => (
          <div key={row} className="flex items-center gap-1.5">
            <span className="muted w-6">{row}</span>
            {rowSeats.map((seat) => {
              if (seat.type === "disabled") return <span key={seat.id} className="size-8" />;
              const taken = seat.status !== "available";
              const picked = selected.includes(seat.id);
              return (
                <button key={seat.id} disabled={taken} onClick={() => onToggle(seat.id)} aria-pressed={picked}
                  aria-label={`${seat.label}, ${seat.type}, ${taken ? "unavailable" : coins(seat.price)}`}
                  title={`${seat.label} · ${coins(seat.price)}`}
                  className={`size-8 rounded-md border text-[10px] ${
                    taken ? "cursor-not-allowed border-transparent bg-zinc-200 text-zinc-400 dark:bg-zinc-800"
                      : picked ? "cursor-pointer border-indigo-600 bg-indigo-600 text-white"
                        : `cursor-pointer ${TYPE_STYLE[seat.type]}`}`}>
                  {seat.col}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <div className="muted mt-5 flex flex-wrap justify-center gap-4">
        {Object.entries(TYPE_STYLE).map(([type, style]) => (
          <span key={type} className={`rounded border px-2 capitalize ${style}`}>{type}</span>
        ))}
      </div>
    </div>
  );
}

export default function Seats() {
  const { showId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { user, refresh } = useAuth();
  const [selected, setSelected] = useState([]);
  const [hold, setHold] = useState(null);
  const [busy, setBusy] = useState(false);

  const state = useLoad(
    () => Promise.all([
      api.get(`/shows/${showId}`),
      api.get(`/shows/${showId}/seats`),
      api.get("/holds/current"),
    ]).then(([show, seats, current]) => ({ show, seats, pending: withDeadline(current.hold) })),
    [showId],
  );
  const { reload } = state;
  const pending = state.data?.pending;

  // Resume a hold for this show after a refresh or when coming back.
  useEffect(() => {
    setHold(pending && pending.show.id === Number(showId) ? pending : null);
  }, [pending, showId]);

  const expired = useCallback(() => {
    toast("Your seat hold expired. Please pick again.");
    setHold(null);
    setSelected([]);
    reload();
  }, [reload, toast]);
  const countdown = useCountdown(hold?.deadline, expired);

  const toggle = (id) =>
    setSelected((list) => {
      if (list.includes(id)) return list.filter((x) => x !== id);
      if (list.length >= MAX_SEATS) {
        toast(`You can pick up to ${MAX_SEATS} seats.`);
        return list;
      }
      return [...list, id];
    });

  const run = async (action) => {
    setBusy(true);
    try {
      await action();
    } catch (e) {
      toast(e.message);
      if (e.status === 409 || e.status === 410) {
        setSelected([]);
        reload();
      }
    } finally {
      setBusy(false);
    }
  };

  const reserve = () => run(async () => {
    setHold(withDeadline(await api.postOnce("/holds", { show_id: Number(showId), seat_ids: selected })));
  });
  const release = (id) => run(async () => {
    await api.del(`/holds/${id}`);
    setHold(null);
    setSelected([]);
    reload();
  });
  const pay = () => run(async () => {
    const booking = await api.postOnce(`/holds/${hold.id}/confirm`);
    await refresh();
    toast("Booking confirmed!", "success");
    navigate(`/tickets/${booking.id}`);
  });

  return (
    <Loaded state={state}>
      {({ show, seats, pending: other }) => {
        const total = seats.filter((s) => selected.includes(s.id)).reduce((sum, s) => sum + s.price, 0);
        return (
          <>
            <h1 className="text-2xl font-bold">{show.movie.title}</h1>
            <p className="muted mb-6">{formatDateTime(show.starts_at)} · Screen {show.screen_number}</p>

            {!hold && other && other.show.id !== show.id && (
              <div className="card mb-4 flex flex-wrap items-center gap-3 border-amber-500">
                <span className="mr-auto">You have seats on hold for {other.show.movie.title}.</span>
                <Link className="btn" to={`/shows/${other.show.id}`}>Finish it</Link>
                <button className="btn btn-ghost" disabled={busy} onClick={() => release(other.id)}>Release</button>
              </div>
            )}

            {hold ? (
              <div className="card mx-auto max-w-md">
                <h2 className="mb-1 text-xl font-semibold">Confirm and pay</h2>
                <p className="muted mb-4">Seats held for <b className="tabular-nums">{countdown}</b></p>
                <p className="flex justify-between"><span>Seats</span><b>{hold.seats.map((s) => s.label).join(", ")}</b></p>
                <p className="flex justify-between"><span>Total</span><b>{coins(hold.total_price)}</b></p>
                <p className="muted flex justify-between"><span>Your balance</span><span>{coins(user.balance)}</span></p>
                {user.balance < hold.total_price && (
                  <p className="mt-2 text-sm text-rose-600">Not enough coins. <Link className="underline" to="/wallet">Top up</Link></p>
                )}
                <div className="mt-5 flex justify-end gap-2">
                  <button className="btn btn-ghost" disabled={busy} onClick={() => release(hold.id)}>Cancel</button>
                  <button className="btn" disabled={busy || user.balance < hold.total_price} onClick={pay}>
                    Pay {coins(hold.total_price)}
                  </button>
                </div>
              </div>
            ) : (
              <>
                <SeatMap seats={seats} selected={selected} onToggle={toggle} />
                <div className="mt-4 flex items-center justify-end gap-4">
                  <span>{selected.length} selected · {coins(total)}</span>
                  <button className="btn" disabled={busy || selected.length === 0} onClick={reserve}>Hold seats</button>
                </div>
              </>
            )}
          </>
        );
      }}
    </Loaded>
  );
}
