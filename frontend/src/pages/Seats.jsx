import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Scene, inksOf } from "../components/art.jsx";
import { Loaded } from "../components/ui.jsx";
import { coins, formatDay, formatTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

const TYPE_STYLE = {
  standard: "bg-[#d8efe5] text-[#0b3b2c] ring-1 ring-inset ring-[#5f9c86]",
  premium: "bg-[#dbebfd] text-[#0a2c4d] ring-1 ring-inset ring-[#5a93c9]",
  vip: "bg-[#ffe2dc] text-[#5a1a0e] ring-1 ring-inset ring-[#dd7560]",
};
const TYPE_NAME = { standard: "Standard", premium: "Premium", vip: "VIP" };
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

/** The film glows on the screen and lights the first rows. */
function Screen({ film }) {
  const { bg } = inksOf(film);
  return (
    <div aria-hidden="true" className="relative mx-auto mb-10 w-[min(36rem,88%)]">
      <div className="lights-down relative h-24 overflow-hidden rounded-t-lg sm:h-32" style={{ background: bg, transform: "perspective(420px) rotateX(-24deg)", boxShadow: `0 12px 50px 4px ${bg}` }}>
        {!film.poster_url && <Scene film={film} box="0 112 200 186" className="absolute inset-0 size-full" />}
      </div>
      <div className="lights-down pointer-events-none absolute inset-x-[-9%] top-full h-40 opacity-30"
        style={{ background: `linear-gradient(${bg}, transparent)`, clipPath: "polygon(9% 0, 91% 0, 100% 100%, 0 100%)" }} />
    </div>
  );
}

function SeatMap({ film, seats, selected, onToggle }) {
  const rows = Object.entries(Object.groupBy(seats, (s) => s.row))
    .sort(([a], [b]) => a.length - b.length || a.localeCompare(b));
  const columns = Math.max(...seats.map((s) => s.col));
  // A column with no seats at all is an aisle: drawn at half width, which leaves phones bigger seats.
  const aisles = new Set(Array.from({ length: columns }, (_, i) => i + 1)
    .filter((col) => seats.every((s) => s.col !== col || s.type === "disabled")));
  const units = columns + 1 - aisles.size / 2;
  const typeOf = (rowSeats) => rowSeats.find((s) => s.type !== "disabled")?.type;
  return (
    <div className="overflow-hidden rounded-2xl bg-panel pt-6 pb-6 ring-1 ring-line">
      <Screen film={film} />
      <div className="relative overflow-x-auto px-1.5 pt-1">
        <div className="mx-auto flex w-max flex-col gap-1.5"
          style={{ "--seat": `clamp(1.25rem, calc((100vw - 2.75rem - ${columns * 4}px) / ${units}), 2.1rem)` }}>
          {rows.map(([row, rowSeats], n) => {
            const type = typeOf(rowSeats), isNewType = n === 0 || type !== typeOf(rows[n - 1][1]);
            return (
              <div key={row}>
                {isNewType && type && (
                  <p className={`mb-1.5 pl-[calc(var(--seat)+4px)] text-sm font-semibold ${n ? "mt-3" : ""}`}>
                    {TYPE_NAME[type]}, {coins(rowSeats.find((s) => s.type === type).price)}
                  </p>
                )}
                <div className="flex items-center gap-1">
                  <span className="soft grid place-items-center text-sm" style={{ width: "var(--seat)" }}>{row}</span>
                  {rowSeats.map((seat) => {
                    if (seat.type === "disabled") return <span key={seat.id} style={{ width: `calc(var(--seat) * ${aisles.has(seat.col) ? 0.5 : 1})` }} />;
                    const taken = seat.status !== "available", picked = selected.includes(seat.id);
                    return (
                      <button key={seat.id} disabled={taken} onClick={() => onToggle(seat.id)} aria-pressed={picked}
                        aria-label={`${seat.label}, ${TYPE_NAME[seat.type]}, ${taken ? "taken" : coins(seat.price)}`}
                        title={taken ? `${seat.label}, taken` : `${seat.label}, ${coins(seat.price)}`}
                        className={`seat ${taken ? "bg-[#cfd6d3] text-transparent"
                          : picked ? "-translate-y-0.5 bg-marigold text-[#1d1700] ring-2 ring-[#7a5200]" : TYPE_STYLE[seat.type]}`}>
                        {seat.col}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <ul className="mt-6 flex justify-center gap-6 text-sm">
        {[["bg-marigold", "Your pick"], ["bg-[#cfd6d3]", "Taken"]].map(([color, text]) => (
          <li key={text} className="flex items-center gap-2"><span className={`seat ${color} [--seat:1rem]`} />{text}</li>
        ))}
      </ul>
    </div>
  );
}

const Line = ({ label, children }) => (
  <p className="flex items-baseline justify-between gap-4"><span className="soft">{label}</span><b className="text-right">{children}</b></p>
);

/** The order, as the ticket it will become. */
function Stub({ show, children }) {
  const inks = inksOf(show.movie);
  return (
    <div className="ticket-tall overflow-hidden rounded-2xl bg-panel [--cut:7.75rem]">
      <div className="flex h-[7.75rem] flex-col justify-center px-6" style={{ background: inks.bg, color: inks.text }}>
        <h1 className="title text-2xl">{show.movie.title}</h1>
        <p className="mt-1.5 font-semibold">{formatDay(show.starts_at)}, {formatTime(show.starts_at)}, Screen {show.screen_number}</p>
      </div>
      <div className="space-y-2 px-6 pt-6 pb-6">{children}</div>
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
    toast("Your seat hold ran out. Please pick again.");
    setHold(null);
    setSelected([]);
    reload();
  }, [reload, toast]);
  const countdown = useCountdown(hold?.deadline, expired);

  const toggle = (id) => {
    if (selected.includes(id)) setSelected(selected.filter((x) => x !== id));
    else if (selected.length < MAX_SEATS) setSelected([...selected, id]);
    else toast(`You can pick up to ${MAX_SEATS} seats.`);
  };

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
    toast("Booked. Enjoy the film!", "success");
    navigate(`/tickets/${booking.id}`);
  });

  return (
    <Loaded state={state}>
      {({ show, seats, pending: other }) => {
        const mine = hold ? hold.seats : seats.filter((s) => selected.includes(s.id));
        const total = hold ? hold.total_price : mine.reduce((sum, s) => sum + s.price, 0);
        const heldIds = hold?.seats.map((s) => s.id) ?? [];
        // Seats on hold are "taken" for everyone else, but here they are the user's own pick.
        const map = hold ? seats.map((s) => ({ ...s, status: heldIds.includes(s.id) ? "available" : s.status })) : seats;
        const short = hold && user.balance < total;
        return (
          <div className="pt-6 pb-24 lg:pb-0">
            {!hold && other && other.show.id !== show.id && (
              <div className="panel mb-5 flex flex-wrap items-center gap-3">
                <span className="mr-auto font-medium">You&apos;re still holding seats for {other.show.movie.title}.</span>
                <Link className="btn btn-small" to={`/shows/${other.show.id}`}>Finish that booking</Link>
                <button className="btn btn-quiet btn-small" disabled={busy} onClick={() => release(other.id)}>Let them go</button>
              </div>
            )}
            <div className="grid items-start gap-6 lg:grid-cols-[1fr_21rem]">
              <SeatMap film={show.movie} seats={map} selected={hold ? heldIds : selected} onToggle={hold ? () => toast("Let these seats go first to pick others.") : toggle} />
              <div className="lg:sticky lg:top-6">
                <Stub show={show}>
                  <Line label={mine.length === 1 ? "Seat" : "Seats"}>{mine.length ? mine.map((s) => s.label).join(", ") : "None yet"}</Line>
                  <Line label="Total">{coins(total)}</Line>
                  {hold ? (
                    <>
                      <Line label="Your balance">{coins(user.balance)}</Line>
                      <p className="pt-3 text-center">
                        <span className="block text-5xl font-extrabold tabular-nums">{countdown}</span>
                        <span className="soft">left to pay</span>
                      </p>
                      {short && <p className="text-danger">You&apos;re {coins(total - user.balance)} short. <Link className="link" to="/wallet">Top up</Link></p>}
                      <button className="btn mt-2 w-full" disabled={busy || short} onClick={pay}>Pay {coins(total)}</button>
                      <button className="btn btn-quiet w-full" disabled={busy} onClick={() => release(hold.id)}>Let seats go</button>
                    </>
                  ) : (
                    <>
                      <button className="btn mt-3 hidden w-full lg:flex" disabled={busy || selected.length === 0} onClick={reserve}>Hold seats</button>
                      <p className="soft pt-1 text-sm">We&apos;ll keep them for 5 minutes while you pay.</p>
                    </>
                  )}
                </Stub>
              </div>
            </div>
            {!hold && selected.length > 0 && (
              <div className="fixed inset-x-0 bottom-0 z-20 flex items-center gap-3 border-t border-line bg-panel px-4 py-3 lg:hidden">
                <p className="mr-auto leading-tight"><b>{mine.map((s) => s.label).join(", ")}</b><br />{coins(total)}</p>
                <button className="btn" disabled={busy} onClick={reserve}>Hold seats</button>
              </div>
            )}
          </div>
        );
      }}
    </Loaded>
  );
}
