export const Spinner = () => (
  <div className="flex justify-center py-16" role="status" aria-label="Loading">
    <div className="size-8 animate-spin rounded-full border-4 border-zinc-300 border-t-indigo-600" />
  </div>
);

export const Empty = ({ children }) => <p className="muted py-12 text-center">{children}</p>;

/** Shared loading/error handling for anything returned by useLoad. */
export function Loaded({ state, children }) {
  if (state.error) {
    return (
      <div className="py-12 text-center">
        <p className="mb-3">{state.error.message}</p>
        <button className="btn btn-ghost" onClick={state.reload}>Try again</button>
      </div>
    );
  }
  if (!state.data) return <Spinner />;
  return children(state.data);
}

export const Field = ({ label, ...props }) => (
  <label className="block">
    <span className="mb-1 block text-sm font-medium">{label}</span>
    <input className="input" {...props} />
  </label>
);

// Generated locally so the app needs no image host.
export function Poster({ movie, className = "" }) {
  if (movie.poster_url) {
    return <img src={movie.poster_url} alt="" loading="lazy" className={`aspect-[2/3] w-full object-cover ${className}`} />;
  }
  const hue = [...movie.title].reduce((sum, c) => sum + c.charCodeAt(0), 0) % 360;
  return (
    <div aria-hidden="true" className={`flex aspect-[2/3] w-full items-end p-4 ${className}`}
      style={{ background: `linear-gradient(160deg, hsl(${hue} 65% 45%), hsl(${(hue + 60) % 360} 60% 18%))` }}>
      <span className="text-xl font-bold text-white">{movie.title}</span>
    </div>
  );
}
