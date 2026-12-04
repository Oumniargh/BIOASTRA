import { usePolling } from "./usePolling.js";
/** One-shot load. Same return shape as usePolling. */
export const useAsync = (fn, deps = []) => usePolling(fn, null, deps);
