import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api.js";
import { Stamp } from "../components/art.jsx";
import { Empty, Loaded, PageTitle } from "../components/ui.jsx";
import { coins, formatDay, formatTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

const EXAMPLES = [
  "2 seats for a sci-fi movie tomorrow evening under 400 coins",
  "What's playing tonight?",
  "Something funny in Tamil this weekend",
];

const Bubble = ({ role, children }) => (
  <li className={`max-w-[85%] rounded-2xl px-4 pt-2.5 pb-2 text-lg leading-snug whitespace-pre-wrap ${
    role === "user" ? "self-end rounded-br-sm bg-curtain text-white" : "self-start rounded-bl-sm bg-panel ring-1 ring-line"}`}>
    <span className="sr-only">{role === "user" ? "You: " : "Assistant: "}</span>
    {children}
  </li>
);

/** Built from the server's own data, not from what the assistant says. Paying stays a human click. */
const HoldCard = ({ hold }) => (
  <div className="ticket mt-5 flex overflow-hidden rounded-xl bg-panel [--cut:7rem]">
    <Stamp film={hold.show.movie} className="w-28 shrink-0" />
    <div className="flex flex-1 flex-wrap items-center gap-x-5 gap-y-3 py-4 pr-5 pl-6">
      <div className="mr-auto">
        <p className="text-xl leading-tight font-bold">{hold.show.movie.title}</p>
        <p>{formatDay(hold.show.starts_at)}, {formatTime(hold.show.starts_at)}</p>
        <p className="soft">Seats {hold.seats.map((s) => s.label).join(", ")}, {coins(hold.total_price)}. On hold, not booked yet.</p>
      </div>
      <Link className="btn" to={`/shows/${hold.show.id}`}>Review and pay</Link>
    </div>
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

  if (!chat.enabled) return <div className="pt-10"><Empty title="The assistant is switched off" /></div>;
  const isNew = chat.messages.length === 0 && !sending;
  return (
    <div className="mx-auto max-w-3xl pt-10">
      <PageTitle aside={!isNew && <button className="btn btn-quiet btn-small" disabled={sending !== null} onClick={restart}>New chat</button>}>
        Booking assistant
      </PageTitle>
      {isNew ? (
        <div className="flex flex-col items-start gap-2">
          <p className="mb-3 max-w-xl text-lg">Say what you&apos;d like to see and how many of you are coming. I&apos;ll find the show and hold the seats. You do the paying.</p>
          {EXAMPLES.map((example) => (
            <button key={example} className="btn btn-quiet bg-panel text-left" onClick={() => send(example)}>{example}</button>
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
