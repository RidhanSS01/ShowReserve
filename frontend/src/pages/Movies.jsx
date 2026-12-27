import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api.js";
import { Empty, Loaded, Poster } from "../components/ui.jsx";
import { formatRuntime } from "../format.js";
import { useLoad } from "../useLoad.js";

export default function Movies() {
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const state = useLoad(() => api.get(`/movies?q=${encodeURIComponent(query)}`), [query]);

  return (
    <>
      <h1 className="mb-2 text-3xl font-bold">Now showing</h1>
      <form className="mb-8 flex gap-2" role="search"
        onSubmit={(e) => { e.preventDefault(); setQuery(text.trim()); }}>
        <input className="input" type="search" value={text} maxLength={200}
          onChange={(e) => { setText(e.target.value); if (!e.target.value) setQuery(""); }}
          aria-label="Search movies"
          placeholder="Try “funny tamil movie under 2 hours” or “tonight under 200 coins”" />
        <button className="btn">Search</button>
      </form>
      <Loaded state={state}>
        {(movies) => movies.length === 0 ? <Empty>Nothing matches that. Try fewer words.</Empty> : (
          <ul className="grid grid-cols-2 gap-5 md:grid-cols-4">
            {movies.map((movie) => (
              <li key={movie.id}>
                <Link to={`/movies/${movie.id}`} className="card block overflow-hidden !p-0 hover:border-indigo-500">
                  <Poster movie={movie} />
                  <div className="p-3">
                    <p className="truncate font-semibold">{movie.title}</p>
                    <p className="muted">{movie.language} · {formatRuntime(movie.duration_minutes)}</p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Loaded>
    </>
  );
}
