import { useState } from "react";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Coin, Empty, Loaded } from "../components/ui.jsx";
import { formatDateTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

const KIND = { signup_bonus: "Welcome gift", top_up: "Top-up", booking_payment: "Tickets", refund: "Refund" };

export default function Wallet() {
  const { user, refresh } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const state = useLoad(() => api.get("/wallet/transactions?limit=50"), []);

  const topUp = async () => {
    setBusy(true);
    try {
      await api.postOnce("/wallet/top-up");
      await refresh();
      state.reload();
      toast("Wallet topped up.", "success");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl pt-10">
      <section className="flex flex-wrap items-center gap-5 rounded-2xl bg-curtain p-7 text-white sm:p-9">
        <Coin className="size-16 sm:size-20" />
        <div className="mr-auto">
          <h1 className="font-semibold">{user.full_name}&apos;s wallet</h1>
          <p className="title text-5xl tabular-nums sm:text-6xl">{user.balance.toLocaleString()}</p>
        </div>
        <button className="btn" disabled={busy} onClick={topUp}>Top up to 1,500</button>
      </section>
      <h2 className="mt-10 mb-3 text-xl font-bold">History</h2>
      <Loaded state={state}>
        {({ items }) => items.length === 0 ? <Empty title="Nothing here yet" /> : (
          <table className="w-full">
            <thead className="soft text-left text-sm">
              <tr><th className="py-2 font-medium">What</th><th className="py-2 text-right font-medium">Coins</th><th className="py-2 text-right font-medium">Balance</th></tr>
            </thead>
            <tbody className="divide-y divide-line border-y border-line">
              {items.map((t, i) => (
                <tr key={i}>
                  <td className="py-3"><span className="block font-semibold">{KIND[t.kind] ?? t.kind}</span><span className="soft text-sm">{formatDateTime(t.created_at)}</span></td>
                  <td className={`text-right text-lg font-bold tabular-nums ${t.amount > 0 ? "text-good" : ""}`}>{t.amount > 0 ? "+" : "−"}{Math.abs(t.amount).toLocaleString()}</td>
                  <td className="soft text-right tabular-nums">{t.balance_after.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Loaded>
    </div>
  );
}
