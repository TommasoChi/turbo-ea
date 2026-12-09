import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError, api, isAbortError } from "@/api/client";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import type {
  CardCostsResponse,
  CardLicensesResponse,
  SurveyCostOp,
  SurveyLicenseOp,
} from "@/types";
import type { CostsSource, LicensesSource } from "../cards/sections/yearlySource";

interface Draft<Op, Data> {
  data: Data | undefined;
  error: unknown;
  busy: boolean;
  reload(): void;
  /** Append one operation; resolves once the server accepted the list, rejects (list unchanged) otherwise. */
  apply(op: Op): Promise<void>;
}

/**
 * A survey answer's list of operations as a widget source: every load and every write is a
 * preview of the list against the card, and nothing is written to the card.
 */
function useYearlyDraft<Op, Data>(
  previewPath: string,
  ops: Op[],
  onOps: (ops: Op[]) => void,
): Draft<Op, Data> {
  const { t } = useTranslation("admin");
  const [data, setData] = useState<Data | undefined>();
  const [error, setError] = useState<unknown>(null);
  const [version, setVersion] = useState(0);
  const [pending, setPending] = useState(0);

  // The list the server last accepted; a change from outside (Undo) replaces it.
  const accepted = useRef(ops);
  const reported = useRef(ops);
  useEffect(() => {
    if (ops !== reported.current) accepted.current = ops;
  }, [ops]);
  const onOpsRef = useRef(onOps);
  onOpsRef.current = onOps;

  // One counter for loads and writes: an answer lands only if no later request started since.
  const seq = useRef(0);
  // The list behind the current `data`: a reload for the list already shown asks the server nothing.
  const loadedFor = useRef<Op[] | null>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const chain = useRef<Promise<unknown>>(Promise.resolve());

  useAbortableEffect(
    async ({ isCurrent }) => {
      const sent = accepted.current;
      if (sent === loadedFor.current) return;
      const id = ++seq.current;
      try {
        const res = await api.post<Data>(previewPath, { ops: sent });
        if (!isCurrent() || id !== seq.current) return;
        loadedFor.current = sent;
        setData(res);
        setError(null);
      } catch (e) {
        if (isAbortError(e) || !isCurrent() || id !== seq.current) return;
        loadedFor.current = null;
        setError(e);
      }
    },
    [previewPath, version],
  );

  const write = async (op: Op) => {
    const next = [...accepted.current, op];
    const id = ++seq.current;
    let res: Data;
    try {
      res = await api.post<Data>(previewPath, { ops: next });
    } catch (e) {
      // A refusal carries {code, index}: the card moved under the answer.
      if (e instanceof ApiError && e.status === 422 && (e.detail as { code?: string })?.code) {
        throw new Error(t("surveys.respond.yearly.refused"));
      }
      throw e;
    }
    accepted.current = next;
    reported.current = next;
    if (!mounted.current) return;
    onOpsRef.current(next);
    if (id === seq.current) {
      loadedFor.current = next;
      setData(res);
      setError(null);
    }
  };

  const apply = (op: Op): Promise<void> => {
    setPending((n) => n + 1);
    const result = chain.current.then(() => write(op));
    chain.current = result.catch(() => undefined);
    return result.finally(() => setPending((n) => n - 1));
  };

  return {
    data,
    error,
    busy: pending > 0,
    reload: () => setVersion((v) => v + 1),
    apply,
  };
}

export function useSurveyCostsDraft(
  surveyId: string,
  cardId: string,
  ops: SurveyCostOp[],
  onOps: (ops: SurveyCostOp[]) => void,
): CostsSource & { busy: boolean } {
  const { data, error, busy, reload, apply } = useYearlyDraft<SurveyCostOp, CardCostsResponse>(
    `/surveys/${surveyId}/respond/${cardId}/costs/preview`,
    ops,
    onOps,
  );
  return {
    data,
    error,
    busy,
    // No provider id or name is ever sent or stored from a survey.
    providers: false,
    reload,
    setItem: (year, key, body) =>
      apply({ op: "set", year, key, amount: body.amount, renewal_date: body.renewal_date }),
    removeItem: (year, key) => apply({ op: "remove", year, key }),
    confirmYear: (year) => apply({ op: "confirm", year }),
    copyToForecast: (year, key) => apply({ op: "copy_to_forecast", year, key }),
  };
}

export function useSurveyLicensesDraft(
  surveyId: string,
  cardId: string,
  ops: SurveyLicenseOp[],
  onOps: (ops: SurveyLicenseOp[]) => void,
): LicensesSource & { busy: boolean } {
  const { data, error, busy, reload, apply } = useYearlyDraft<
    SurveyLicenseOp,
    CardLicensesResponse
  >(`/surveys/${surveyId}/respond/${cardId}/licenses/preview`, ops, onOps);
  return {
    data,
    error,
    busy,
    reload,
    setCell: (year, metric, key, body) =>
      apply({ op: "set", year, metric, key, licensed: body.licensed, actual: body.actual }),
    removeCell: (year, metric, key) => apply({ op: "remove", year, metric, key }),
    confirmYear: (year) => apply({ op: "confirm", year }),
    copyToForecast: (year, metric, key) => apply({ op: "copy_to_forecast", year, metric, key }),
  };
}
