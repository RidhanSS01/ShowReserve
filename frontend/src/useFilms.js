import { useCallback } from "react";

import { api } from "./api.js";
import { useLoad } from "./useLoad.js";

/** Bookings only store the film's title. This finds the film itself, for its poster art. */
export function useFilms() {
  const { data } = useLoad(() => api.get("/movies").catch(() => []), []);
  return useCallback((title) => data?.find((film) => film.title === title) ?? { title, genres: [] }, [data]);
}
