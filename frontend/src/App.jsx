import { Navigate, NavLink, Route, Routes, useLocation, Link } from "react-router-dom";
import * as api from "./lib/api.js";
import { useAuth } from "./lib/auth.jsx";
import { usePolling } from "./hooks/usePolling.js";
import { LinkChip } from "./components/Cards.jsx";
import { Icon, Logo } from "./components/Icons.jsx";
import { SpaceChip, useSpaceWeather } from "./components/SpaceWeather.jsx";
import { useTheme } from "./lib/theme.js";
import Login from "./pages/Login.jsx"; import Crew from "./pages/Crew.jsx"; import Astronaut from "./pages/Astronaut.jsx";
import Supplies from "./pages/Supplies.jsx"; import MyHealth from "./pages/MyHealth.jsx"; import SupplyLog from "./pages/SupplyLog.jsx"; import Comms from "./pages/Comms.jsx"; import Scenario from "./pages/Scenario.jsx";
import Accounts from "./pages/Accounts.jsx"; import Forbidden from "./pages/Forbidden.jsx"; import NotFound from "./pages/NotFound.jsx";

function Guard({ roles, children }) {
  const { user } = useAuth(), loc = useLocation();
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (roles && !roles.includes(user.role)) return <Forbidden />;
  return children;
}
const initials = (n) => n.replace(/\b(Dr|Cmdr|Eng|Spec|Bio|Mr|Ms)\.?\s/gi, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const Nav = ({ to, icon, end, children }) => <NavLink to={to} end={end}><Icon name={icon} />{children}</NavLink>;
function Shell({ children, theme, toggleTheme }) {
  const { user, logout, can } = useAuth(), astro = user.role === "astronaut";
  const sw = useSpaceWeather(), link = usePolling(api.getLink, 5000), crew = usePolling(() => (astro ? Promise.resolve([]) : api.getCrew()), 10000, [astro]);
  const alerts = (crew.data || []).reduce((n, c) => n + c.unacked_critical, 0);
  return (
    <div className="app">
      <aside className="side">
        <Link to="/" className="brand"><Logo /><span><b>BioAstra</b><small>Crew health and comms</small></span></Link>
        <nav className="main" aria-label="Main">
          {astro ? <><Nav to="/me" icon="me">My day</Nav><Nav to="/supplies" icon="supplies">Supplies</Nav></> :
            <><Nav to="/" icon="crew" end>Dashboard</Nav><Nav to="/comms" icon="comms">Communications</Nav><Nav to="/supplies" icon="supplies">Supplies</Nav>
              {can("scenario") && <Nav to="/scenario" icon="scenario">Simulation</Nav>}{can("accounts") && <Nav to="/admin/accounts" icon="accounts">Accounts</Nav>}</>}
        </nav>
        <div className="side-foot">
          <button className="themeBtn" aria-pressed={theme === "night"} onClick={toggleTheme} title="Switch between the light and dark look"><Icon name="moon" /><span>Night mode</span></button>
          <div className="me-box"><span className="avatar" aria-hidden="true">{initials(user.name)}</span><b>{user.name}</b><span className="role">{user.role}</span><button className="ghost" onClick={logout}>Sign out</button></div>
        </div>
      </aside>
      <div className="content">
        <div className="topbar"><LinkChip link={link.data} /><SpaceChip sw={sw.data} />
          {!astro && <span className={`chip ${alerts ? "blackout" : ""}`} aria-live="polite">{alerts ? `■ ${alerts} critical alert${alerts > 1 ? "s" : ""} to acknowledge` : "No open critical alerts"}</span>}</div>
        <main>{children}</main>
        <footer>Simulated mission decision support. Not a clinical prescription.</footer>
      </div>
    </div>
  );
}
export default function App() {
  const { user } = useAuth(), [theme, toggleTheme] = useTheme();
  const staff = ["medical", "admin"], routes = (
    <Routes>
      <Route path="/" element={user?.role === "astronaut" ? <Navigate to="/me" replace /> : <Guard roles={staff}><Crew /></Guard>} />
      <Route path="/crew/:id" element={<Guard roles={staff}><Astronaut /></Guard>} />
      <Route path="/comms" element={<Guard roles={staff}><Comms /></Guard>} />
      <Route path="/me" element={<Guard roles={["astronaut"]}><MyHealth /></Guard>} />
      <Route path="/supplies" element={<Guard><Supplies /></Guard>} />
      <Route path="/supplies/log" element={<Guard roles={["astronaut"]}><SupplyLog /></Guard>} />
      <Route path="/scenario" element={<Guard roles={["admin"]}><Scenario /></Guard>} />
      <Route path="/admin/accounts" element={<Guard roles={["admin"]}><Accounts /></Guard>} />
      <Route path="*" element={<NotFound />} />
    </Routes>);
  if (!user) return <Routes><Route path="/login" element={<Login />} /><Route path="*" element={<Guard><span /></Guard>} /></Routes>;
  return <Shell theme={theme} toggleTheme={toggleTheme}>{routes}</Shell>;
}
