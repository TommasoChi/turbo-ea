import { useEffect, useRef, useState } from "react";
import {
  invalidateEnterpriseObjectRegistry,
  loadEnterpriseObjectRegistry,
  subscribeEnterpriseObjectRegistry,
} from "@/api/enterpriseObjects";
import { authReadScope } from "@/lib/authReadScope";
import type { EnterpriseObject } from "@/types";
import { useAuthContext } from "./AuthContext";
import { useAbortableEffect } from "./useLatestRequest";

export function useEnterpriseObjectRegistry(enabled = true) {
  const { user } = useAuthContext();
  const identity = authReadScope(user);
  const revalidate = useRef<boolean | "reenter">(false);
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{
    identity: string | null;
    objects: EnterpriseObject[];
    loading: boolean;
    error: boolean;
  }>({ identity: null, objects: [], loading: true, error: false });
  useEffect(() => subscribeEnterpriseObjectRegistry(() => setRevision((value) => value + 1)), []);
  useAbortableEffect(
    async ({ isCurrent }) => {
      if (!identity) {
        await loadEnterpriseObjectRegistry(null);
        return;
      }
      if (!enabled) { revalidate.current = "reenter"; return; }
      if (isCurrent())
        setState((previous) => ({
          identity,
          objects: previous.identity === identity ? previous.objects : [],
          loading: true,
          error: false,
        }));
      let objects: EnterpriseObject[] | undefined;
      let error = false;
      try {
        const refresh = revalidate.current;
        revalidate.current = false;
        objects = await loadEnterpriseObjectRegistry(identity, refresh);
      } catch {
        error = true;
      }
      if (isCurrent())
        setState((previous) => ({
          identity,
          objects: objects ?? (previous.identity === identity ? previous.objects : []),
          loading: false,
          error,
        }));
    },
    [enabled, identity, revision],
  );
  const current = enabled && !!identity && identity === state.identity;
  return {
    objects: current ? state.objects : [],
    loading: enabled && !!identity && (!current || state.loading),
    error: current && state.error,
    retry: invalidateEnterpriseObjectRegistry,
  };
}
