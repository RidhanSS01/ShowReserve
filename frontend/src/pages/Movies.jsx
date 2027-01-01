import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Poster, Scene, inksOf } from "../components/art.jsx";
import { Empty, Loaded } from "../components/ui.jsx";
import { coins, formatDay, formatRuntime, formatTime, formatWeekday } from "../format.js";
import { useLoad } from "../useLoad.js";

const IDEAS = ["funny tamil movie", "under 2 hours", "stuck in space", "tomorrow under 200 coins"];

const shortDay = (value) => (formatDay(value) === "Today" ? "Today" : formatWeekday(value));

/** The next show to start, across the full width of the page in its poster's colours. */
function NextUp({ show }) {
  const film = show.movie, inks = inksOf(film);
  return (
    <section className="relative left-1/2 w-screen -translate-x-1/2 overflow-hidden" style={{ background: inks.bg, color: inks.text }}>
      <div className="relative mx-auto grid max-w-6xl grid-cols-[1fr_9rem] items-center gap-4 px-4 py-9 sm:grid-cols-[1fr_24rem] sm:px-6 sm:py-14">
        <div className="relative z-10">
          <p className="mb-3 text-lg font-semibold">Next up: {formatDay(show.starts_at).toLowerCase()}, {formatTime(show.starts_at)}</p>
          <h1 className="title mb-4 text-[clamp(2.1rem,8vw,5.2rem)]">{film.title}</h1>
          <p className="mb-6 hidden max-w-lg text-lg sm:block">{film.description}</p>
          <Link to={`/shows/${show.id}`} className="btn text-white hover:opacity-90" style={{ background: inks.text }}>
            <span>Pick seats<span className="hidden sm:inline">, from {coins(show.base_price)}</span></span>
          </Link>
        </div>
        {!film.poster_url && <Scene film={film} box="0 112 200 186" className="w-full" />}
      </div>
    </section>
  );
}

function Film({ film, shows }) {
  return (
    <li className="flex flex-col">
      <Link to={`/movies/${film.id}`} aria-label={film.title}
        className="block overflow-hidden rounded-xl transition-transform duration-200 hover:-translate-y-1">
        <Poster film={film} />
      </Link>
      {film.poster_url && <h3 className="mt-3 text-lg leading-tight font-bold">{film.title}</h3>}
      <p className="mt-3 leading-snug font-semibold">{film.genres.join(", ")}</p>
      <p className="soft text-sm">{film.language}, {formatRuntime(film.duration_minutes)}</p>
      <ul className="mt-2.5 flex flex-wrap gap-1.5">
        {shows.slice(0, 2).map((show) => (
          <li key={show.id}>
            <Link to={`/shows/${show.id}`} className="chip bg-panel hover:bg-marigold hover:text-[#1d1700]">{show.label}</Link>
          </li>
        ))}
        {shows.length === 0 && <li className="soft text-sm">No shows this week</li>}
      </ul>
    </li>
  );
}

export default function Movies() {
  const { user } = useAuth();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [day, setDay] = useState(null);
  const program = useLoad(() => Promise.all([api.get("/shows"), api.get("/movies")]), []);
  const found = useLoad(() => (query ? api.get(`/movies?q=${encodeURIComponent(query)}`) : Promise.resolve(null)), [query]);

  const search = (value) => {
    setText(value);
    setQuery(value.trim());
    setDay(null);
  };

  return (
    <Loaded state={program} fallback={<div className="skeleton my-8 h-96" />}>
      {([shows, all]) => {
        const days = [...new Set(shows.map((s) => formatDay(s.starts_at)))];
        const timesOf = (film) => shows
          .filter((s) => s.movie.id === film.id && (!day || formatDay(s.starts_at) === day))
          .map((s) => ({ ...s, label: day ? formatTime(s.starts_at) : `${shortDay(s.starts_at)} ${formatTime(s.starts_at)}` }));
        const pool = query ? found.data ?? [] : all;
        const films = pool.map((film) => ({ film, shows: timesOf(film) })).filter((f) => !day || f.shows.length);
        return (
          <>
            {shows[0] ? <NextUp show={shows[0]} /> : <h1 className="title pt-10 text-4xl">Films</h1>}

            <form role="search" className="mt-8 flex gap-2" onSubmit={(e) => { e.preventDefault(); search(text); }}>
              <input className="input min-h-14 !text-lg" type="search" value={text} maxLength={200} aria-label="Search films"
                placeholder="Describe what you feel like watching"
                onChange={(e) => (e.target.value ? setText(e.target.value) : search(""))} />
              <button className="btn min-h-14 px-7">Search</button>
            </form>
            <p className="soft mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
              Try
              {IDEAS.map((idea) => <button key={idea} className="link !font-medium text-ink" onClick={() => search(idea)}>{idea}</button>)}
              {user?.has_assistant && <Link className="btn btn-quiet btn-small text-ink sm:ml-auto" to="/assistant">Ask the assistant instead</Link>}
            </p>

            <div className="mt-9 mb-6 flex gap-1 overflow-x-auto border-b border-line" role="group" aria-label="Day">
              {[null, ...days].map((d) => (
                <button key={d ?? "all"} aria-pressed={day === d} onClick={() => setDay(d)}
                  className={`min-h-12 border-b-4 px-3.5 pt-1 text-lg font-semibold whitespace-nowrap ${day === d ? "border-marigold" : "soft border-transparent hover:text-ink"}`}>
                  {d ?? (query ? "Best matches" : "All films")}
                </button>
              ))}
            </div>

            {query && found.error ? <Empty title={found.error.message} />
              : query && !found.data ? <div className="skeleton h-80" />
                : films.length === 0 ? (
                  <Empty title={query ? `Nothing matches “${query}”${day ? " that day" : ""}` : "No films yet"}>
                    {query && <button className="link" onClick={() => search("")}>Show all films</button>}
                  </Empty>
                ) : (
                  <ul className="grid grid-cols-2 gap-x-4 gap-y-9 sm:grid-cols-3 sm:gap-x-6 lg:grid-cols-4">
                    {films.map(({ film, shows: times }) => <Film key={film.id} film={film} shows={times} />)}
                  </ul>
                )}
          </>
        );
      }}
    </Loaded>
  );
}
