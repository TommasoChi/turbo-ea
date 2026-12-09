import { useEffect, useRef, useState } from "react";
import {
  invalidateArchimateLdvScopes,
  loadArchimateLdvScopes,
  subscribeArchimateLdvScopes,
} from "@/api/enterpriseObjects";
import type { ArchimateLdvScope } from "@/types";
import { useAuthContext } from "./AuthContext";
import { useAbortableEffect } from "./useLatestRequest";

export { invalidateArchimateLdvScopes } from "@/api/enterpriseObjects";

export function useArchimateLdvScopes(enabled = true) {
  const { user } = useAuthContext();
  const userId = user?.id ?? null;
  const revalidate = useRef(true);
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{
    userId: string | null;
    scopes: ArchimateLdvScope[];
    loading: boolean;
    error: boolean;
  }>({
    userId,
    scopes: [],
    loading: enabled && !!userId,
    error: false,
  });
  useEffect(() => subscribeArchimateLdvScopes(() => setRevision((value) => value + 1)), []);
  useAbortableEffect(
    async ({ isCurrent }) => {
      if (!userId) {
        await loadArchimateLdvScopes(null);
        return;
      }
      if (!enabled) return;
      if (isCurrent()) setState({ userId, scopes: [], loading: true, error: false });
      let scopes: ArchimateLdvScope[] = [];
      let error = false;
      try {
        const refresh = revalidate.current;
        revalidate.current = false;
        scopes = await loadArchimateLdvScopes(userId, refresh);
      } catch {
        error = true;
      }
      if (isCurrent()) setState({ userId, scopes, loading: false, error });
    },
    [enabled, userId, revision],
  );
  const current = enabled && userId === state.userId;
  return {
    scopes: current ? state.scopes : [],
    loading: enabled && !!userId && (!current || state.loading),
    error: current && state.error,
    retry: invalidateArchimateLdvScopes,
  };
}
