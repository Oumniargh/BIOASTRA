import { useEffect, useState } from "react";

// "day" = light, "night" = dark. First visit follows the device setting; after that the user's choice is remembered.
const KEY = "ba_theme";
const system = () => { try { return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "night" : "day"; } catch { return "day"; } };
const read = () => { try { const v = localStorage.getItem(KEY); if (v === "night" || v === "day") return v; } catch { /* storage blocked */ } return system(); };

export function useTheme() {
  const [theme, setTheme] = useState(read);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(KEY, theme); } catch { /* the theme still works for this visit */ }
  }, [theme]);
  return [theme, () => setTheme((t) => (t === "night" ? "day" : "night"))];
}
