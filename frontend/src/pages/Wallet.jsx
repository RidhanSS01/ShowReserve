import { useState } from "react";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Empty, Loaded } from "../components/ui.jsx";
import { coins, formatDateTime } from "../format.js";
import { useToast } from "../toast.jsx";
import { useLoad } from "../useLoad.js";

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
    <div className="mx-auto max-w-2xl">
      <div className="card mb-6 flex items-center justify-between">
        <div>
          <p className="muted">{user.full_name} · {user.email}</p>
          <p className="text-3xl font-bold">{coins(user.balance)}</p>
        </div>
        <button className="btn" disabled={busy} onClick={topUp}>Top up</button>
      </div>
      <h1 className="mb-3 text-xl font-semibold">Transactions</h1>
      <Loaded state={state}>
        {({ items }) => items.length === 0 ? <Empty>No transactions yet.</Empty> : (
          <ul className="card divide-y divide-zinc-200 dark:divide-zinc-800">
            {items.map((t, i) => (
              <li key={i} className="flex justify-between py-2">
                <div>
                  <p className="capitalize">{t.kind.replaceAll("_", " ")}</p>
                  <p className="muted">{formatDateTime(t.created_at)}</p>
                </div>
                <div className="text-right">
                  <p className={t.amount > 0 ? "text-emerald-600" : "text-rose-600"}>
                    {t.amount > 0 ? "+" : ""}{t.amount}
                  </p>
                  <p className="muted">balance {t.balance_after}</p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Loaded>
    </div>
  );
}
