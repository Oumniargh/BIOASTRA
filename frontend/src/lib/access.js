// Which pages each role can open. Used after sign-in so nobody lands on a page they can't use.
export const homeFor = (role) => (role === "astronaut" ? "/me" : "/");

export function canOpen(role, path = "/") {
  if (path === "/supplies") return true;
  if (role === "astronaut") return path === "/me" || path.startsWith("/supplies/log");
  if (role === "admin") return !(path === "/me" || path.startsWith("/supplies/log"));
  if (role === "medical") return !(path.startsWith("/scenario") || path.startsWith("/admin") || path === "/me" || path.startsWith("/supplies/log"));
  return false;
}
