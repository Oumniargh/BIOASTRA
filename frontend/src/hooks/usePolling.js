import { useCallback, useEffect, useRef, useState } from "react";

/** Calls fn now and, if ms is set, every ms while the tab is visible. Returns {data,error,loading,reload}. */
export function usePolling(fn, ms = null, deps = []) {
  const [s, set] = useState({ data: null, error: null, loading: true });
  const ref = useRef(fn); ref.current = fn;
  const run = useCallback(async () => {
    try { set({ data: await ref.current(), error: null, loading: false }); }
    catch (e) { set((p) => ({ ...p, error: e.message || "Request failed.", loading: false })); }
  }, []);
  useEffect(() => {
    set((p) => ({ ...p, loading: true })); run();
    if (!ms) return undefined;
    const t = setInterval(() => { if (!document.hidden) run(); }, ms);
    return () => clearInterval(t);
  }, [ms, run, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { ...s, reload: run };
}
