import { useEffect, useRef, useState } from "react";
import {
  invalidateArchimateLdvScopes,
  loadArchimateLdvScopes,
  subscribeArchimateLdvScopes,
} from "@/api/enterpriseObjects";
import { authReadScope } from "@/lib/authReadScope";
import type { ArchimateLdvScope } from "@/types";
import { useAuthContext } from "./AuthContext";
import { useAbortableEffect } from "./useLatestRequest";

export { invalidateArchimateLdvScopes } from "@/api/enterpriseObjects";

export function useArchimateLdvScopes(enabled = true) {
  const { user } = useAuthContext();
  const readScope = authReadScope(user);
  const revalidate = useRef<boolean | "reenter">(true);
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{
    readScope: string | null;
    scopes: ArchimateLdvScope[];
    loading: boolean;
    error: boolean;
  }>({
    readScope,
    scopes: [],
    loading: enabled && !!readScope,
    error: false,
  });
  useEffect(() => subscribeArchimateLdvScopes(() => setRevision((value) => value + 1)), []);
  useAbortableEffect(
    async ({ isCurrent }) => {
      if (!readScope) {
        await loadArchimateLdvScopes(null);
        return;
      }
      if (!enabled) { revalidate.current = "reenter"; return; }
      if (isCurrent()) setState({ readScope, scopes: [], loading: true, error: false });
      let scopes: ArchimateLdvScope[] = [];
      let error = false;
      try {
        const refresh = revalidate.current;
        revalidate.current = false;
        scopes = await loadArchimateLdvScopes(readScope, refresh);
      } catch {
        error = true;
      }
      if (isCurrent()) setState({ readScope, scopes, loading: false, error });
    },
    [enabled, readScope, revision],
  );
  const current = enabled && readScope === state.readScope;
  return {
    scopes: current ? state.scopes : [],
    loading: enabled && !!readScope && (!current || state.loading),
    error: current && state.error,
    retry: invalidateArchimateLdvScopes,
  };
}
