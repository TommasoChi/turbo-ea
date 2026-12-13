import { useRef } from "react";

/** One drain owns the revision until every still-current draft has been saved. */
export function useNativeSaveQueue<S, R>(options: {
  scope?: string;
  capture: () => S | null;
  current: (snapshot: S) => boolean;
  thumbnail: () => Promise<string | undefined>;
  write: (snapshot: S, thumbnail: string | undefined) => Promise<R>;
  committed: (snapshot: S, response: R) => void;
}) {
  const latest = useRef(options);
  latest.current = options;
  const pending = useRef<{ scope: string | undefined; promise: Promise<void> } | null>(null);
  const saveSnapshot = async (owner: typeof options, snapshot: S) => {
    const thumbnail = await owner.thumbnail();
    if (!latest.current.current(snapshot)) return;
    const response = await owner.write(snapshot, thumbnail);
    owner.committed(snapshot, response);
  };
  const flush = (): Promise<void> => {
    const scope = latest.current.scope;
    if (pending.current?.scope === scope && pending.current) return pending.current.promise;
    const drain = async () => {
      while (scope === latest.current.scope) {
        const owner = latest.current;
        const snapshot = owner.capture();
        if (!snapshot) return;
        await saveSnapshot(owner, snapshot);
      }
    };
    const promise = drain().finally(() => {
      if (pending.current?.promise === promise) pending.current = null;
    });
    pending.current = { scope, promise };
    return promise;
  };
  return { flush };
}
