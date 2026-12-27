import { Link, useParams } from "react-router-dom";

import { api } from "../api.js";
import { Empty, Loaded, Poster } from "../components/ui.jsx";
import { coins, formatDateTime, formatRuntime } from "../format.js";
import { useLoad } from "../useLoad.js";

export default function Movie() {
  const { movieId } = useParams();
  const state = useLoad(
    () => Promise.all([api.get(`/movies/${movieId}`), api.get(`/movies/${movieId}/shows`)]),
    [movieId],
  );

  return (
    <Loaded state={state}>
      {([movie, shows]) => (
        <div className="grid gap-8 md:grid-cols-[260px_1fr]">
          <Poster movie={movie} className="max-w-64 rounded-xl" />
          <div>
            <h1 className="text-3xl font-bold">{movie.title}</h1>
            <p className="muted mb-4">
              {movie.language} · {formatRuntime(movie.duration_minutes)} · {movie.genres.join(", ")}
            </p>
            <p className="mb-8 max-w-2xl">{movie.description}</p>
            <h2 className="mb-3 text-xl font-semibold">Showtimes</h2>
            {shows.length === 0 ? <Empty>No upcoming shows.</Empty> : (
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {shows.map((show) => (
                  <li key={show.id}>
                    <Link to={`/shows/${show.id}`} className="card block hover:border-indigo-500">
                      <p className="font-semibold">{formatDateTime(show.starts_at)}</p>
                      <p className="muted">Screen {show.screen_number} · from {coins(show.base_price)}</p>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Loaded>
  );
}
