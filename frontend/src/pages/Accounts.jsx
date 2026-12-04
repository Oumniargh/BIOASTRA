import { useState } from "react";
import * as api from "../lib/api.js";
import { useAsync } from "../hooks/useAsync.js";
import { ErrorState, Spinner } from "../components/ui.jsx";

export default function Accounts() {
  const u = useAsync(api.getUsers, []);
  const [f, setF] = useState({ username: "", name: "", role: "medical", password: "" }), [err, setErr] = useState("");
  if (u.loading && !u.data) return <Spinner />;
  if (u.error && !u.data) return <ErrorState message={u.error} onRetry={u.reload} />;
  const add = async (e) => { e.preventDefault(); setErr(""); try { await api.createUser(f); setF({ username: "", name: "", role: "medical", password: "" }); u.reload(); } catch (x) { setErr(x.message); } };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <section><h2>Accounts</h2>
      <div className="panel"><ul className="plain">{u.data.map((x) => (
        <li key={x.username} className="row"><span><b>{x.name}</b> <span className="muted">{x.username}, {x.role}{x.active ? "" : ", deactivated"}</span></span>
          <button onClick={async () => { await api.toggleUser(x.username); u.reload(); }}>{x.active ? "Deactivate" : "Reactivate"}</button></li>))}</ul></div>
      <form className="panel" onSubmit={add}><h3>Create account</h3>
        <label>Username<input required value={f.username} onChange={set("username")} /></label>
        <label>Full name<input required value={f.name} onChange={set("name")} /></label>
        <label>Password<input required type="password" value={f.password} onChange={set("password")} /></label>
        <label>Role<select value={f.role} onChange={set("role")}><option value="medical">Medical</option><option value="admin">Admin</option></select></label>
        {err && <p className="errText" role="alert">{err}</p>}<button className="primary">Create account</button></form>
    </section>
  );
}
