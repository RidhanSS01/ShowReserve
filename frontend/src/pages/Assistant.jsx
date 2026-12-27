import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api.js";
import { Empty, Loaded } from "../components/ui.jsx";
import { coins, formatDateTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

const EXAMPLES = [
  "2 seats for a sci-fi movie tomorrow evening under 400 coins",
  "What's playing tonight?",
  "Something funny in Tamil this weekend",
];

const Bubble = ({ role, children }) => (
  <li className={`max-w-[85%] rounded-2xl px-4 py-2 whitespace-pre-wrap ${
    role === "user" ? "self-end bg-indigo-600 text-white" : "self-start bg-zinc-100 dark:bg-zinc-800"}`}>
    <span className="sr-only">{role === "user" ? "You: " : "Assistant: "}</span>
    {children}
  </li>
);

/** Built from the server's own data, not from what the assistant says. Paying stays a human click. */
const HoldCard = ({ hold }) => (
  <div className="card mt-4 flex flex-wrap items-center gap-3 border-indigo-500">
    <div className="mr-auto">
      <p className="font-semibold">{hold.show.movie.title}</p>
      <p className="muted">
        {formatDateTime(hold.show.starts_at)} · {hold.seats.map((s) => s.label).join(", ")} · {coins(hold.total_price)}
      </p>
      <p className="muted">On hold, not booked yet.</p>
    </div>
    <Link className="btn" to={`/shows/${hold.show.id}`}>Review and pay</Link>
  </div>
);

function Chat({ initial }) {
  const toast = useToast();
  const [chat, setChat] = useState(initial);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(null);
  const end = useRef(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [chat, sending]);

  const send = async (message) => {
    setSending(message);
    setText("");
    try {
      setChat(await api.post("/assistant", { text: message }));
    } catch (e) {
      toast(e.message);
      setText(message);
    } finally {
      setSending(null);
    }
  };

  const restart = async () => {
    try {
      await api.del("/assistant");
      setChat({ ...chat, messages: [] });
    } catch (e) {
      toast(e.message);
    }
  };

  if (!chat.enabled) return <Empty>The assistant is switched off.</Empty>;
  const isNew = chat.messages.length === 0 && !sending;
  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-2xl font-bold">Booking assistant</h1>
        {!isNew && <button className="btn btn-ghost" disabled={sending !== null} onClick={restart}>New chat</button>}
      </div>
      {isNew ? (
        <div className="flex flex-col items-start gap-2">
          <p className="muted mb-1">Say what you&apos;d like to see. I can find shows and hold seats; you do the paying.</p>
          {EXAMPLES.map((example) => (
            <button key={example} className="btn btn-ghost text-left" onClick={() => send(example)}>{example}</button>
          ))}
        </div>
      ) : (
        <ul className="flex flex-col gap-3" aria-live="polite">
          {chat.messages.map((m, i) => <Bubble key={i} role={m.role}>{m.text}</Bubble>)}
          {sending && <Bubble role="user">{sending}</Bubble>}
          {sending && <Bubble role="assistant"><span className="animate-pulse">Looking…</span></Bubble>}
        </ul>
      )}
      {chat.hold && !sending && <HoldCard hold={chat.hold} />}
      <form className="mt-6 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim() && !sending) send(text.trim()); }}>
        <input className="input" value={text} maxLength={500} aria-label="Message" autoFocus
          onChange={(e) => setText(e.target.value)} placeholder="Type a message" />
        <button className="btn" disabled={sending !== null || !text.trim()}>Send</button>
      </form>
      <div ref={end} />
    </div>
  );
}

export default function Assistant() {
  const state = useLoad(() => api.get("/assistant"), []);
  return <Loaded state={state}>{(chat) => <Chat initial={chat} />}</Loaded>;
}
