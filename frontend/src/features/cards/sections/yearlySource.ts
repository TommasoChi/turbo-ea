import { useState } from "react";
import { api } from "@/api/client";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { CardCostsResponse, CardLicensesResponse } from "@/types";

/** Where the Costs widgets read and write: the card API by default, a survey answer elsewhere. */
export interface CostsSource {
  data: CardCostsResponse | undefined;
  error: unknown;
  /** false: the dialog shows no provider picker and never asks for candidates. */
  providers: boolean;
  /** true while a write is in flight: the section disables its add / edit / confirm controls. */
  busy?: boolean;
  reload(): void;
  setItem(
    fiscalYear: number,
    key: string,
    body: { amount: number; renewal_date: string | null; provider_id?: string | null },
  ): Promise<void>;
  removeItem(fiscalYear: number, key: string): Promise<void>;
  confirmYear(fiscalYear: number): Promise<void>;
  copyToForecast(fiscalYear: number, key: string): Promise<void>;
}

/** Where the Licensing widgets read and write. */
export interface LicensesSource {
  data: CardLicensesResponse | undefined;
  error: unknown;
  busy?: boolean;
  reload(): void;
  setCell(
    fiscalYear: number,
    metric: string,
    key: string,
    body: { licensed: number; actual: number | null },
  ): Promise<void>;
  removeCell(fiscalYear: number, metric: string, key: string): Promise<void>;
  confirmYear(fiscalYear: number): Promise<void>;
  copyToForecast(fiscalYear: number, metric: string, key: string): Promise<void>;
}

interface Options {
  /** false: expose the writers only, issue no GET (a dialog mounted on its own). */
  read?: boolean;
}

const need = (cardId: string | null): string => {
  if (cardId === null) throw new Error("no card");
  return cardId;
};

/** The card API as a costs source; `cardId = null` stays idle. */
export function useCardCostsSource(
  cardId: string | null,
  refreshKey = 0,
  { read = true }: Options = {},
): CostsSource {
  const [version, setVersion] = useState(0);
  const { data, error } = useApiQuery<CardCostsResponse>(
    read && cardId ? `/cards/${cardId}/costs` : null,
    { refetchKey: version + refreshKey },
  );
  const base = (fy: number) => `/cards/${need(cardId)}/costs/${fy}`;
  return {
    data,
    error,
    providers: true,
    reload: () => setVersion((v) => v + 1),
    setItem: async (fy, key, body) => {
      await api.put(`${base(fy)}/items/${key}`, body);
    },
    removeItem: async (fy, key) => {
      await api.delete(`${base(fy)}/items/${key}`);
    },
    confirmYear: async (fy) => {
      await api.post(`${base(fy)}/confirm`);
    },
    copyToForecast: async (fy, key) => {
      await api.post(`${base(fy)}/items/${key}/copy-to-forecast`);
    },
  };
}

/** The card API as a licenses source; `cardId = null` stays idle. */
export function useCardLicensesSource(
  cardId: string | null,
  refreshKey = 0,
  { read = true }: Options = {},
): LicensesSource {
  const [version, setVersion] = useState(0);
  const { data, error } = useApiQuery<CardLicensesResponse>(
    read && cardId ? `/cards/${cardId}/licenses` : null,
    { refetchKey: version + refreshKey },
  );
  const base = (fy: number) => `/cards/${need(cardId)}/licenses/${fy}`;
  return {
    data,
    error,
    reload: () => setVersion((v) => v + 1),
    setCell: async (fy, metric, key, body) => {
      await api.put(`${base(fy)}/items/${metric}/${key}`, body);
    },
    removeCell: async (fy, metric, key) => {
      await api.delete(`${base(fy)}/items/${metric}/${key}`);
    },
    confirmYear: async (fy) => {
      await api.post(`${base(fy)}/confirm`);
    },
    copyToForecast: async (fy, metric, key) => {
      await api.post(`${base(fy)}/items/${metric}/${key}/copy-to-forecast`);
    },
  };
}
