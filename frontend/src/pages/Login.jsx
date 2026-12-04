import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth.jsx";
import { canOpen, homeFor } from "../lib/access.js";
import { Logo, Orbits } from "../components/Icons.jsx";

export default function Login() {
  const { user, login } = useAuth(), nav = useNavigate(), loc = useLocation();
  const [u, setU] = useState(""), [p, setP] = useState(""), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const to = loc.state?.from || "/";
  const dest = (u) => (canOpen(u.role, to) ? to : homeFor(u.role));
  if (user) return <Navigate to={dest(user)} replace />;
  const submit = async (e) => { e.preventDefault(); setBusy(true); setErr("");
    try { const who = await login(u.trim(), p); nav(dest(who), { replace: true }); } catch (x) { setErr(x.message + " Check your username and password, or ask the admin."); } finally { setBusy(false); } };
  return (
    <div className="login">
      <div className="login-art"><Orbits /><div className="brand"><Logo /><span><b>BioAstra</b><small>Crew health and comms</small></span></div>
        <div><h1>Know how your crew is doing, even when Earth can't hear you.</h1><p>Personal baselines, early warnings and a message queue that keeps working through a blackout.</p></div></div>
      <div className="login-form"><form className="panel" onSubmit={submit}>
      <h2>Sign in</h2><p className="muted">Use your crew account.</p><p className="muted small">Demo accounts: surgeon1, admin, ast02, ast04. Password: bioastra.</p>
      <label>Username<input value={u} onChange={(e) => setU(e.target.value)} autoFocus autoComplete="username" /></label>
      <label>Password<input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" /></label>
      {err && <p className="errText" role="alert">{err}</p>}
      <button className="primary block" type="submit" disabled={busy}>Sign in</button>
    </form></div></div>
  );
}
