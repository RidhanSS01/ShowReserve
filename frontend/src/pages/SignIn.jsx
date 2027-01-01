import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../auth.jsx";
import AuthPage from "../components/AuthPage.jsx";
import { Field } from "../components/ui.jsx";
import { useToast } from "../toast.jsx";

export default function SignIn() {
  const { user, signIn } = useAuth();
  const toast = useToast();
  const from = useLocation().state?.from ?? "/";
  const [form, setForm] = useState({ identifier: "", password: "" });
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  if (user) return <Navigate to={from} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await signIn(form.identifier, form.password);
    } catch (error) {
      toast(error.message);
      setBusy(false);
    }
  };

  return (
    <AuthPage title="Welcome back" intro="Sign in to pick your seats." onSubmit={submit}>
      <Field label="Username or email" required autoComplete="username" value={form.identifier} onChange={set("identifier")} />
      <Field label="Password" type="password" required autoComplete="current-password" value={form.password} onChange={set("password")} />
      <button className="btn w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      <p className="soft">New here? <Link className="link text-ink" to="/signup">Create an account</Link></p>
    </AuthPage>
  );
}
