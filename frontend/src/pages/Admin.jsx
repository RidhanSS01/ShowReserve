import { useState } from "react";

import { api } from "../api.js";
import { Empty, Field, Loaded } from "../components/ui.jsx";
import { coins, formatDateTime } from "../format.js";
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

function Row({ title, detail, onRemove, removeLabel = "Remove" }) {
  return (
    <li className="card flex items-center gap-3">
      <div className="mr-auto">
        <p className="font-semibold">{title}</p>
        <p className="muted">{detail}</p>
      </div>
      <button className="btn btn-danger" onClick={() => window.confirm(`${removeLabel} “${title}”?`) && onRemove()}>
        {removeLabel}
      </button>
    </li>
  );
}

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
      <form onSubmit={add} className="card mb-4 grid gap-3 sm:grid-cols-5">
        <select className="input" required value={form.movie_id} onChange={set("movie_id")} aria-label="Movie">
          <option value="">Movie</option>
          {movies.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
        </select>
        <select className="input" required value={form.screen_number} onChange={set("screen_number")} aria-label="Screen">
          <option value="">Screen</option>
          {screens.map((s) => <option key={s.number} value={s.number}>Screen {s.number}</option>)}
        </select>
        <input className="input" type="datetime-local" required value={form.starts_at} onChange={set("starts_at")} aria-label="Start time" />
        <input className="input" type="number" min="1" required value={form.base_price} onChange={set("base_price")} aria-label="Base price in coins" />
        <button className="btn">Schedule</button>
      </form>
      <ul className="space-y-2">
        {shows.map(({ show, seats_sold, seats_total, revenue }) => (
          <Row key={show.id} title={`${show.movie.title} · ${formatDateTime(show.starts_at)}`}
            detail={`Screen ${show.screen_number} · ${seats_sold}/${seats_total} sold · ${coins(revenue)}`}
            removeLabel="Cancel show"
            onRemove={() => act(() => api.del(`/admin/shows/${show.id}`))} />
        ))}
      </ul>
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
    if (await act(() => api.post("/admin/movies", body), "Movie added.")) setForm(empty);
  };

  return (
    <>
      <form onSubmit={add} className="card mb-4 grid gap-3 sm:grid-cols-2">
        <Field label="Title" required value={form.title} onChange={set("title")} />
        <Field label="Language" required value={form.language} onChange={set("language")} />
        <Field label="Genres (comma separated)" required value={form.genres} onChange={set("genres")} />
        <Field label="Runtime (minutes)" type="number" min="1" max="600" required value={form.duration_minutes} onChange={set("duration_minutes")} />
        <Field label="Poster URL (optional)" type="url" value={form.poster_url} onChange={set("poster_url")} />
        <Field label="Description" required value={form.description} onChange={set("description")} />
        <button className="btn sm:col-span-2">Add movie</button>
      </form>
      <ul className="space-y-2">
        {movies.map((m) => (
          <Row key={m.id} title={m.title} detail={`${m.language} · ${m.genres.join(", ")}`}
            onRemove={() => act(() => api.del(`/admin/movies/${m.id}`), "Movie removed.")} />
        ))}
      </ul>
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
      <form onSubmit={add} className="card mb-4 grid gap-3 sm:grid-cols-3">
        {inputs.map(([key, label, min, max]) => (
          <Field key={key} label={label} type="number" min={min} max={max} required value={form[key]} onChange={set(key)} />
        ))}
        <button className="btn sm:col-span-3">Add screen</button>
      </form>
      <ul className="space-y-2">
        {screens.map((s) => (
          <Row key={s.number} title={`Screen ${s.number}`}
            detail={`${s.layout.rows.length} rows, ${s.layout.rows.flatMap((r) => r.seats).filter((x) => x.type !== "disabled").length} seats`}
            onRemove={() => act(() => api.del(`/admin/screens/${s.number}`), "Screen removed.")} />
        ))}
      </ul>
    </>
  );
}

const TABS = ["shows", "movies", "screens"];

export default function Admin() {
  const [tab, setTab] = useState("shows");
  const state = useLoad(
    () => Promise.all([api.get("/admin/shows"), api.get("/movies"), api.get("/admin/screens")]),
    [],
  );
  const act = useAction(state.reload);

  return (
    <>
      <h1 className="mb-4 text-3xl font-bold">Admin</h1>
      <div className="mb-6 flex gap-2">
        {TABS.map((name) => (
          <button key={name} className={`btn capitalize ${tab === name ? "" : "btn-ghost"}`} onClick={() => setTab(name)}>
            {name}
          </button>
        ))}
      </div>
      <Loaded state={state}>
        {([shows, movies, screens]) => (
          <>
            {tab === "shows" && <Shows shows={shows} movies={movies} screens={screens} act={act} />}
            {tab === "movies" && <Movies movies={movies} act={act} />}
            {tab === "screens" && <Screens screens={screens} act={act} />}
            {tab === "shows" && shows.length === 0 && <Empty>No upcoming shows.</Empty>}
          </>
        )}
      </Loaded>
    </>
  );
}
