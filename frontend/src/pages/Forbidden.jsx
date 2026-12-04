import { Link } from "react-router-dom";
export default function Forbidden() { return <section className="panel"><h2>Your role can't do this</h2><p className="muted">Ask an admin if you need access to this page.</p><Link to="/">Back to crew</Link></section>; }
