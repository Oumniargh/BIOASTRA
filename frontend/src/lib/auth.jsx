import { createContext, useContext, useState } from "react";
import * as api from "./api.js";

// What each role may do. Pages hide anything the role can't use.
const CAN = { ack:["medical"], apply:["medical"], notes:["medical"], log:["astronaut"], scenario:["admin"], accounts:["admin"] };
const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => { try { return JSON.parse(sessionStorage.getItem("ba_user")); } catch { return null; } });
  const login = async (username, password) => {
    const r = await api.login(username, password);
    sessionStorage.setItem("ba_token", r.token); sessionStorage.setItem("ba_user", JSON.stringify(r.user)); setUser(r.user); return r.user;
  };
  const logout = () => { sessionStorage.removeItem("ba_token"); sessionStorage.removeItem("ba_user"); setUser(null); };
  const can = (action) => !!user && (CAN[action] || []).includes(user.role);
  return <Ctx.Provider value={{ user, login, logout, can }}>{children}</Ctx.Provider>;
}
