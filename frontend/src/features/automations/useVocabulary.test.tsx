import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { api } from "@/api/client";
import { useVocabulary } from "./useVocabulary";
import { vocabularyFixture } from "./vocabularyFixture";

vi.mock("@/api/client", async () => {
  const actual = await vi.importActual<typeof import("@/api/client")>("@/api/client");
  return { ...actual, api: { get: vi.fn() } };
});

beforeEach(() => vi.mocked(api.get).mockReset());

describe("useVocabulary", () => {
  it("fetches the vocabulary of the card type", async () => {
    vi.mocked(api.get).mockResolvedValue(vocabularyFixture);
    const { result } = renderHook(() => useVocabulary("Application"));
    await waitFor(() => expect(result.current.vocabulary).toEqual(vocabularyFixture));
    expect(vi.mocked(api.get).mock.calls[0][0]).toBe("/automations/vocabulary?type=Application");
    expect(result.current.loading).toBe(false);
  });
  it("stays idle without a type", () => {
    const { result } = renderHook(() => useVocabulary(null));
    expect(api.get).not.toHaveBeenCalled();
    expect(result.current).toMatchObject({ vocabulary: undefined, loading: false, error: null });
  });
  it("reports a failed load", async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error("boom")).mockResolvedValue({});
    const { result } = renderHook(() => useVocabulary("Application"));
    await waitFor(() => expect(result.current.error?.message).toBe("boom"));
  });
});
