import { useEffect, useRef } from "react";

export const Spinner = () => (
  <div role="status" aria-label="Loading" className="grid gap-4 py-8">
    <div className="skeleton h-10 w-2/3 max-w-md" /><div className="skeleton h-48" /><div className="skeleton h-24" />
  </div>
);

export function Empty({ title, children }) {
  return (
    <div className="rounded-xl border-2 border-dashed border-line px-6 py-14 text-center">
      <p className="text-xl font-semibold">{title}</p>
      {children && <div className="soft mx-auto mt-2 max-w-md">{children}</div>}
    </div>
  );
}

/** Shared loading/error handling for anything returned by useLoad. */
export function Loaded({ state, children, fallback = <Spinner /> }) {
  if (state.error) {
    return (
      <Empty title={state.error.message}>
        <button className="btn btn-quiet mt-3" onClick={state.reload}>Try again</button>
      </Empty>
    );
  }
  if (!state.data) return fallback;
  return children(state.data);
}

export const PageTitle = ({ children, aside }) => (
  <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
    <h1 className="title text-4xl sm:text-5xl">{children}</h1>
    {aside}
  </div>
);

export const Field = ({ label, hint, ...props }) => (
  <label className="block">
    <span className="mb-1 block font-semibold">{label}</span>
    <input className="input" {...props} />
    {hint && <span className="soft mt-1 block text-sm">{hint}</span>}
  </label>
);

export const Coin = ({ className = "size-4" }) => (
  <svg viewBox="0 0 20 20" aria-hidden="true" className={`inline-block shrink-0 ${className}`}>
    <circle cx="10" cy="10" r="10" fill="#f7b500" /><circle cx="10" cy="10" r="7" fill="none" stroke="#a87400" strokeWidth="1.500" />
    <path d="M10 6.500v7" stroke="#a87400" strokeWidth="2" strokeLinecap="round" />
  </svg>
);

/** `ask` is null (closed) or { title, text, action, onYes }. */
export function Confirm({ ask, onClose }) {
  const dialog = useRef(null);
  useEffect(() => {
    if (ask) dialog.current.showModal();
    else dialog.current.close();
  }, [ask]);
  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="confirm-title"
      className="m-auto w-[min(26rem,calc(100vw-2rem))] rounded-xl bg-panel p-6 text-ink backdrop:bg-night/70">
      <h2 id="confirm-title" className="text-xl font-bold">{ask?.title}</h2>
      <p className="soft mt-2">{ask?.text}</p>
      <div className="mt-6 flex justify-end gap-2">
        <button className="btn btn-quiet" onClick={onClose}>Go back</button>
        <button className="btn btn-danger" onClick={() => { onClose(); ask.onYes(); }}>{ask?.action}</button>
      </div>
    </dialog>
  );
}
