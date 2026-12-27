import { Link, useParams } from "react-router-dom";

import { api } from "../api.js";
import { Poster, Scene, inksOf } from "../components/art.jsx";
import { Empty, Loaded } from "../components/ui.jsx";
import { byDay, coins, formatRuntime, formatTime } from "../format.js";
import { useLoad } from "../useLoad.js";

export default function Movie() {
  const { movieId } = useParams();
  const state = useLoad(
    () => Promise.all([api.get(`/movies/${movieId}`), api.get(`/movies/${movieId}/shows`)]),
    [movieId],
  );

  return (
    <Loaded state={state}>
      {([film, shows]) => {
        const inks = inksOf(film);
        return (
          <>
            <section className="relative left-1/2 w-screen -translate-x-1/2 overflow-hidden" style={{ background: inks.bg, color: inks.text }}>
              <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)_6.5rem] items-center gap-4 px-4 py-9 sm:grid-cols-[minmax(0,1fr)_20rem] sm:gap-10 sm:px-6 sm:py-12">
                <div className="relative z-10">
                  <h1 className="title text-[clamp(2.1rem,7vw,4.6rem)]">{film.title}</h1>
                  <p className="mt-4 text-lg font-semibold">
                    {film.genres.join(", ")} in {film.language}, {formatRuntime(film.duration_minutes)}
                  </p>
                  <p className="mt-3 max-w-2xl text-lg">{film.description}</p>
                </div>
                {film.poster_url
                  ? <Poster film={film} className="rounded-xl sm:mx-auto sm:max-w-60" />
                  : <Scene film={film} box="0 112 200 186" className="w-full" />}
              </div>
            </section>
            <section className="pt-9">
              <h2 className="mb-5 text-2xl font-bold">Pick a time</h2>
              {shows.length === 0 ? <Empty title="No shows planned yet" /> : (
                <dl className="divide-y divide-line border-y border-line">
                  {byDay(shows).map(([day, list]) => (
                    <div key={day} className="grid gap-3 py-5 sm:grid-cols-[10rem_1fr]">
                      <dt className="pt-1 text-lg font-semibold">{day}</dt>
                      <dd className="flex flex-wrap gap-2.5">
                        {list.map((show) => (
                          <Link key={show.id} to={`/shows/${show.id}`}
                            className="rounded-lg bg-panel px-4 pt-2.5 pb-2 ring-1 ring-line hover:bg-marigold hover:text-[#1d1700]">
                            <span className="block text-xl leading-tight font-bold">{formatTime(show.starts_at)}</span>
                            <span className="block text-sm">Screen {show.screen_number}, from {coins(show.base_price)}</span>
                          </Link>
                        ))}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
            </section>
          </>
        );
      }}
    </Loaded>
  );
}
