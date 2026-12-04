import { Link } from "react-router-dom";
export default function NotFound() { return <section className="panel"><h2>Page not found</h2><p className="muted">Check the address, or go back to the crew list.</p><Link to="/">Back to crew</Link></section>; }
