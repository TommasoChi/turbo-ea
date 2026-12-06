import { useEffect, useMemo } from "react";
import { api } from "@/api/client";

/** Requests belong to the report context, so switching views can share an unfinished read. */
export function useCostReportCache(context: string): typeof api.get {
  // biome-ignore lint/correctness/useExhaustiveDependencies: A new report context must discard its old responses.
  const cache = useMemo(() => {
    const requests = new Map<string, Promise<unknown>>();
    const controllers = new Set<AbortController>();
    return {
      get<T>(path: string): Promise<T> {
        const url = new URL(path, window.location.origin);
        url.searchParams.sort();
        const key = `${url.pathname}${url.search}`;
        const existing = requests.get(key);
        if (existing) return existing as Promise<T>;
        const controller = new AbortController();
        controllers.add(controller);
        const request = api
          .get<T>(path, { signal: controller.signal })
          .catch((error) => {
            if (requests.get(key) === request) requests.delete(key);
            throw error;
          })
          .finally(() => controllers.delete(controller));
        requests.set(key, request);
        return request;
      },
      clear() {
        for (const controller of controllers) controller.abort();
        controllers.clear();
        requests.clear();
      },
    };
  }, [context]); // eslint-disable-line react-hooks/exhaustive-deps -- context invalidates cached report responses

  useEffect(() => () => cache.clear(), [cache]);
  return cache.get;
}
