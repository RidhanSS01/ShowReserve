import { useState } from "react";

import { api } from "../api.js";
import { Stamp } from "../components/art.jsx";
import { Confirm, Empty, Field, Loaded, PageTitle } from "../components/ui.jsx";
import { coins, formatDay, formatTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

/** Returns a function that runs an API call, reports the outcome and reloads. */
function useAction(reload) {
  const toast = useToast();
  return async (call, success) => {
    try {
      const result = await call();
      toast(result?.message ?? success, "success");
      reload();
      return true;
    } catch (e) {
      toast(e.message);
      return false;
    }
  };
}

function Row({ film, title, children, removeLabel = "Remove", warning, onRemove }) {
  const [ask, setAsk] = useState(null);
  return (
    <li className="flex items-center gap-4 py-3">
      {film && <Stamp film={film} className="size-14 shrink-0 rounded-lg" />}
      <div className="grid min-w-0 flex-1 items-center gap-x-6 gap-y-1 md:grid-cols-2">
        <p className="text-lg leading-tight font-semibold">{title}</p>
        <div className="soft">{children}</div>
      </div>
      <button className="btn btn-danger btn-small shrink-0"
        onClick={() => setAsk({ title: `${removeLabel}?`, text: `${title}. ${warning}`, action: removeLabel, onYes: onRemove })}>
        {removeLabel}
      </button>
      <Confirm ask={ask} onClose={() => setAsk(null)} />
    </li>
  );
}

const List = ({ children }) => <ul className="mt-8 divide-y divide-line border-y border-line">{children}</ul>;

const Select = ({ label, children, ...props }) => (
  <label className="block">
    <span className="mb-1 block font-semibold">{label}</span>
    <select className="input" {...props}>{children}</select>
  </label>
);

function Shows({ shows, movies, screens, act }) {
  const [form, setForm] = useState({ movie_id: "", screen_number: "", starts_at: "", base_price: "200" });
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const add = (e) => {
    e.preventDefault();
    act(() => api.post("/admin/shows", {
      movie_id: Number(form.movie_id),
      screen_number: Number(form.screen_number),
      starts_at: new Date(form.starts_at).toISOString(),
      base_price: Number(form.base_price),
    }), "Show scheduled.");
  };

  return (
    <>
      <form onSubmit={add} className="panel grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1.4fr_1fr_auto]">
        <Select label="Film" required value={form.movie_id} onChange={set("movie_id")}>
          <option value="">Choose a film</option>
          {movies.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
        </Select>
        <Select label="Screen" required value={form.screen_number} onChange={set("screen_number")}>
          <option value="">Choose</option>
          {screens.map((s) => <option key={s.number} value={s.number}>Screen {s.number}</option>)}
        </Select>
        <Field label="Starts" type="datetime-local" required value={form.starts_at} onChange={set("starts_at")} />
        <Field label="Price (coins)" type="number" min="1" required value={form.base_price} onChange={set("base_price")} />
        <button className="btn">Add show</button>
      </form>
      {shows.length === 0 ? <div className="mt-8"><Empty title="No upcoming shows" /></div> : (
        <List>
          {shows.map(({ show, seats_sold, seats_total, revenue }) => (
            <Row key={show.id} film={show.movie} title={show.movie.title}
              removeLabel="Cancel show" warning="Everyone who booked gets a full refund. You can't undo this."
              onRemove={() => act(() => api.del(`/admin/shows/${show.id}`))}>
              <p>{formatDay(show.starts_at)}, {formatTime(show.starts_at)}, Screen {show.screen_number}</p>
              <p className="flex flex-wrap items-center gap-x-3">
                <span aria-hidden="true" className="h-2 w-24 overflow-hidden rounded-full bg-line">
                  <span className="block h-full bg-marigold" style={{ width: `${(100 * seats_sold) / Math.max(seats_total, 1)}%` }} />
                </span>
                {seats_sold} of {seats_total} sold, {coins(revenue)}
              </p>
            </Row>
          ))}
        </List>
      )}
    </>
  );
}

function Movies({ movies, act }) {
  const empty = { title: "", description: "", duration_minutes: "", language: "", genres: "", poster_url: "" };
  const [form, setForm] = useState(empty);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const add = async (e) => {
    e.preventDefault();
    const body = { ...form, duration_minutes: Number(form.duration_minutes), genres: form.genres.split(",") };
    if (await act(() => api.post("/admin/movies", body), "Film added.")) setForm(empty);
  };

  return (
    <>
      <form onSubmit={add} className="panel grid gap-4 sm:grid-cols-2">
        <Field label="Title" required value={form.title} onChange={set("title")} />
        <Field label="Language" required value={form.language} onChange={set("language")} />
        <Field label="Genres" hint="Separate with commas" required value={form.genres} onChange={set("genres")} />
        <Field label="Runtime (minutes)" type="number" min="1" max="600" required value={form.duration_minutes} onChange={set("duration_minutes")} />
        <Field label="Poster link (optional)" hint="Without one, we draw a poster" type="url" value={form.poster_url} onChange={set("poster_url")} />
        <Field label="Description" required value={form.description} onChange={set("description")} />
        <button className="btn justify-self-start">Add film</button>
      </form>
      <List>
        {movies.map((m) => (
          <Row key={m.id} film={m} title={m.title} warning="It will no longer be listed."
            onRemove={() => act(() => api.del(`/admin/movies/${m.id}`), "Film removed.")}>
            {m.language}, {m.genres.join(", ")}
          </Row>
        ))}
      </List>
    </>
  );
}

const rowName = (index) => String.fromCharCode(65 + index);

function Screens({ screens, act }) {
  const [form, setForm] = useState({ number: "", rows: 8, cols: 12, premium: 3, vip: 1, aisle: 6 });
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const add = (e) => {
    e.preventDefault();
    const [rows, cols, premium, vip, aisle] = ["rows", "cols", "premium", "vip", "aisle"].map((k) => Number(form[k]));
    const layout = {
      rows: Array.from({ length: rows }, (_, r) => {
        const fromBack = rows - 1 - r;
        const type = fromBack < vip ? "vip" : fromBack < vip + premium ? "premium" : "standard";
        return {
          row_label: rowName(r),
          seats: Array.from({ length: cols }, (_, c) => ({
            id: `${rowName(r)}${c + 1}`,
            type: c + 1 === aisle ? "disabled" : type,
          })),
        };
      }),
    };
    act(() => api.post("/admin/screens", { number: Number(form.number), layout }), "Screen added.");
  };

  const inputs = [["number", "Screen no.", 1, 999], ["rows", "Rows", 1, 26], ["cols", "Seats per row", 1, 30],
    ["premium", "Premium rows", 0, 26], ["vip", "VIP rows", 0, 26], ["aisle", "Aisle column (0 = none)", 0, 30]];

  return (
    <>
      <form onSubmit={add} className="panel grid gap-4 sm:grid-cols-3">
        {inputs.map(([key, label, min, max]) => (
          <Field key={key} label={label} type="number" min={min} max={max} required value={form[key]} onChange={set(key)} />
        ))}
        <button className="btn justify-self-start">Add screen</button>
      </form>
      <List>
        {screens.map((s) => (
          <Row key={s.number} title={`Screen ${s.number}`} warning="You can't schedule shows on it any more."
            onRemove={() => act(() => api.del(`/admin/screens/${s.number}`), "Screen removed.")}>
            {s.layout.rows.length} rows, {s.layout.rows.flatMap((r) => r.seats).filter((x) => x.type !== "disabled").length} seats
          </Row>
        ))}
      </List>
    </>
  );
}

const TABS = [["shows", "Shows"], ["movies", "Films"], ["screens", "Screens"]];

export default function Admin() {
  const [tab, setTab] = useState("shows");
  const state = useLoad(
    () => Promise.all([api.get("/admin/shows"), api.get("/movies"), api.get("/admin/screens")]),
    [],
  );
  const act = useAction(state.reload);

  return (
    <div className="pt-10">
      <PageTitle aside={(
        <div className="flex gap-2">
          {TABS.map(([key, name]) => (
            <button key={key} aria-pressed={tab === key} onClick={() => setTab(key)}
              className={`btn btn-small ${tab === key ? "!bg-ink !text-ground" : "btn-quiet"}`}>{name}</button>
          ))}
        </div>
      )}>Admin</PageTitle>
      <Loaded state={state}>
        {([shows, movies, screens]) => (
          <>
            {tab === "shows" && <Shows shows={shows} movies={movies} screens={screens} act={act} />}
            {tab === "movies" && <Movies movies={movies} act={act} />}
            {tab === "screens" && <Screens screens={screens} act={act} />}
          </>
        )}
      </Loaded>
    </div>
  );
}
