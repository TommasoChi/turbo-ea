import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { matchPath, useLocation } from "react-router";

const PASSWORD_ROUTES = ["/auth/set-password", "/auth/reset-password"];

// Clean the browser entry before the auth check or lazy page load completes.
// replaceState preserves router state and leaves the current location snapshot
// in memory, so a StrictMode replay can still read the fragment.
export function useScrubPasswordLink() {
  const location = useLocation();
  useLayoutEffect(() => {
    const { pathname, search, hash } = location;
    if (!PASSWORD_ROUTES.some((path) => matchPath(path, pathname))) return;
    const url = new URL(window.location.href);
    if (url.pathname + url.search + url.hash !== pathname + search + hash) return;
    const fragment = new URLSearchParams(hash.slice(1));
    if (fragment.has("token")) {
      fragment.delete("token");
      url.hash = fragment.toString();
    }
    if (url.searchParams.has("token")) url.searchParams.delete("token");
    if (url.href !== window.location.href)
      window.history.replaceState(window.history.state, "", url);
  }, [location]);
}

export function usePasswordToken() {
  const { hash } = useLocation();
  return new URLSearchParams(hash.slice(1)).get("token") ?? "";
}

// The form is keyed by token: each link gets fresh fields and its own validation.
export function usePasswordValidation<T extends { email: string }>(
  token: string,
  validate: (token: string) => Promise<T>,
) {
  const started = useRef(false);
  const [user, setUser] = useState<T | null | undefined>(token ? undefined : null);
  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    validate(token)
      .then(setUser)
      .catch(() => setUser(null));
  }, [token, validate]);
  return user;
}
