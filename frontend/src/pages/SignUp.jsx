import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api.js";
import { Field } from "../components/ui.jsx";
import { useToast } from "../toast.jsx";

export default function SignUp() {
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState({ full_name: "", username: "", email: "", password: "", code: "" });
  const [codeSent, setCodeSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (!codeSent) {
        toast((await api.post("/auth/signup/code", { email: form.email })).message, "success");
        setCodeSent(true);
      } else {
        toast((await api.post("/auth/signup", form)).message, "success");
        navigate("/signin");
      }
    } catch (error) {
      toast(error.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-bold">Create your account</h1>
      <Field label="Full name" required maxLength={100} autoComplete="name" value={form.full_name} onChange={set("full_name")} />
      <Field label="Username (3-20 letters, numbers or _)" required pattern="[A-Za-z0-9_]{3,20}" autoComplete="username" value={form.username} onChange={set("username")} />
      <Field label="Email" type="email" required autoComplete="email" value={form.email}
        onChange={(e) => { setForm({ ...form, email: e.target.value, code: "" }); setCodeSent(false); }} />
      <Field label="Password (8+ characters)" type="password" required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} />
      {codeSent && (
        <Field label="6-digit code from your email" required inputMode="numeric" pattern="\d{6}" maxLength={6} autoComplete="one-time-code" value={form.code} onChange={set("code")} />
      )}
      <button className="btn w-full" disabled={busy}>{codeSent ? "Create account" : "Email me a code"}</button>
      <p className="muted text-center">Have an account? <Link className="underline" to="/signin">Sign in</Link></p>
    </form>
  );
}
