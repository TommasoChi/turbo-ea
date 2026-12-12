import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import type { ArchimateSyncPreviewResponse } from "@/types";
import { archimateSubmissionKey, useArchimateSync } from "./useArchimateSync";

vi.mock("@/api/client", async () => ({
  ...(await vi.importActual("@/api/client")),
  api: { post: vi.fn(), get: vi.fn() },
}));
const preview = (fingerprint = "review"): ArchimateSyncPreviewResponse => ({
  diagram_id: "d1",
  expected_digest: "digest",
  review_fingerprint: fingerprint,
  operations: [
    {
      operation_id: "op",
      subject_id: "r1",
      action: "create_relation",
      before: {},
      proposed: { access_type: fingerprint },
      selected: true,
      blocked_reason: null,
      requires_choice: false,
      eligible_element_types: [],
      relation_candidates: [],
    },
  ],
  issues: [],
  summary: { selected: 1, blocked: 0, creations: 1, links: 0, diagram_changes: 0 },
});
const choice = {
  subject_id: "r1",
  action: "create_relation" as const,
  relation_type_key: "uses",
  attributes: { access_type: "Read" },
};
const options = () => ({
  diagramId: "d1",
  identity: "principal:user:role",
  authorized: true,
  flush: vi.fn().mockResolvedValue(undefined),
  snapshot: () => ({ expected_digest: "digest", snapshot_xml: "saved", choices: [] }),
  applied: vi.fn(),
  revalidate: vi.fn().mockResolvedValue(undefined),
});

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  vi.mocked(api.get).mockResolvedValue({
    id: "d1",
    kind: "archimate",
    native_access: "full",
    native_can_write: true,
    content_digest: "digest",
    data: { xml: "canonical" },
  });
});

describe("native sync review and recovery", () => {
  it("a failed Preview keeps confirmation disabled and Cancel sends no Apply", async () => {
    vi.mocked(api.post).mockRejectedValueOnce(new ApiError("preview unavailable", 503, null));
    const opts = options();
    const { result } = renderHook(() => useArchimateSync(opts));
    await act(() => result.current.open());
    expect(opts.flush).toHaveBeenCalledOnce();
    expect(result.current.phase).toBe("review");
    expect(result.current.canConfirm).toBe(false);
    await act(() => result.current.confirm());
    act(() => result.current.cancel());
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(result.current.locked).toBe(false);
  });

  it("blocks the whole confirmation when one selected dependency is blocked", async () => {
    const response = preview();
    response.operations.push({
      ...response.operations[0],
      operation_id: "blocked",
      subject_id: "r2",
      blocked_reason: "dependency_not_selected",
    });
    response.summary.blocked = 1;
    vi.mocked(api.post).mockResolvedValue(response);
    const { result } = renderHook(() => useArchimateSync(options()));
    await act(() => result.current.open());
    await act(() => result.current.choose([choice, { ...choice, subject_id: "r2" }]));
    expect(result.current.canConfirm).toBe(false);
    await act(() => result.current.confirm());
    expect(api.post).toHaveBeenCalledTimes(2);
  });
  it("Cancel during a delayed drain cannot reopen or request a preview", async () => {
    let finish!: () => void;
    const opts = options();
    opts.flush.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const { result } = renderHook(() => useArchimateSync(opts));
    let opening!: Promise<void>;
    act(() => {
      opening = result.current.open();
    });
    act(() => result.current.cancel());
    await act(async () => {
      finish();
      await opening;
    });
    expect(api.post).not.toHaveBeenCalled();
    expect(result.current.locked).toBe(false);
  });

  it("preserves a pending receipt when navigating to another diagram and recovers only on return", async () => {
    const body = {
      expected_digest: "digest",
      snapshot_xml: "saved",
      choices: [choice],
      review_fingerprint: "review",
      selected_operation_ids: ["op"],
      submission_uuid: "submission",
    };
    const key = archimateSubmissionKey("principal:user:role", "d1");
    sessionStorage.setItem(
      key,
      JSON.stringify({ identity: "principal:user:role", diagramId: "d1", body }),
    );
    const opts = options();
    const { result, rerender } = renderHook(
      ({ diagramId }) => useArchimateSync({ ...opts, diagramId }),
      { initialProps: { diagramId: "d1" } },
    );
    rerender({ diagramId: "other" });
    await act(() => result.current.retry());
    expect(api.post).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(key)).not.toBeNull();
    vi.mocked(api.post).mockResolvedValue({
      diagram_id: "d1",
      submission_uuid: "submission",
      replayed: true,
      data: { xml: "canonical" },
      content_digest: "digest",
    });
    rerender({ diagramId: "d1" });
    await act(() => result.current.retry());
    expect(api.post).toHaveBeenCalledWith("/archimate/diagrams/d1/sync/apply", body);
  });

  it("never installs a receipt after the editor unmounts", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.post)
      .mockResolvedValueOnce(preview())
      .mockResolvedValueOnce(preview())
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
    const opts = options();
    const { result, unmount } = renderHook(() => useArchimateSync(opts));
    await act(() => result.current.open());
    await act(() => result.current.choose([choice]));
    let pending!: Promise<void>;
    act(() => {
      pending = result.current.confirm();
    });
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
    unmount();
    await act(async () => {
      finish({ content_digest: "late" });
      await pending;
    });
    expect(opts.applied).not.toHaveBeenCalled();
    expect(sessionStorage.length).toBe(1);
  });
  it("times out without releasing the pending lock or accepting a late receipt", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.post)
      .mockResolvedValueOnce(preview())
      .mockResolvedValueOnce(preview())
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
    const opts = options();
    const { result } = renderHook(() => useArchimateSync(opts));
    await act(() => result.current.open());
    await act(() => result.current.choose([choice]));
    vi.useFakeTimers();
    let pending!: Promise<void>;
    act(() => {
      pending = result.current.confirm();
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
      await pending;
    });
    expect(result.current.phase).toBe("uncertain");
    expect(result.current.locked).toBe(true);
    await act(async () => {
      finish({ content_digest: "late" });
    });
    expect(opts.applied).not.toHaveBeenCalled();
    vi.useRealTimers();
  });
  it("keeps an unresolved Apply recoverable after a same-identity access recheck", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.post)
      .mockResolvedValueOnce(preview())
      .mockResolvedValueOnce(preview())
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
    const opts = options();
    const { result, rerender } = renderHook(
      ({ authorized }) => useArchimateSync({ ...opts, authorized }),
      { initialProps: { authorized: true } },
    );
    await act(() => result.current.open());
    await act(() => result.current.choose([choice]));
    let pending!: Promise<void>;
    act(() => {
      pending = result.current.confirm();
    });
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
    act(() => result.current.pause());
    rerender({ authorized: false });
    await act(async () => {
      finish({ data: { xml: "stale" } });
      await pending;
    });
    rerender({ authorized: true });
    expect(result.current.phase).toBe("uncertain");
    expect(result.current.locked).toBe(true);
    expect(opts.applied).not.toHaveBeenCalled();
    expect(
      sessionStorage.getItem(archimateSubmissionKey("principal:user:role", "d1")),
    ).not.toBeNull();
  });
  it("refuses the first write if session storage cannot persist the exact submission", async () => {
    vi.mocked(api.post).mockResolvedValue(preview());
    const { result } = renderHook(() => useArchimateSync(options()));
    await act(() => result.current.open());
    await act(() => result.current.choose([choice]));
    const store = vi
      .spyOn(Object.getPrototypeOf(sessionStorage), "setItem")
      .mockImplementation(() => {
        throw new Error("quota");
      });
    await act(() => result.current.confirm());
    expect(api.post).toHaveBeenCalledTimes(2);
    expect(result.current.error).toBeTruthy();
    store.mockRestore();
  });

  it.each([403, 404, 409, 422])(
    "resolves definitive %s with access revalidation and no retry",
    async (status) => {
      vi.mocked(api.post)
        .mockResolvedValueOnce(preview())
        .mockResolvedValueOnce(preview())
        .mockRejectedValueOnce(new ApiError("denied", status, null));
      const opts = options();
      const { result } = renderHook(() => useArchimateSync(opts));
      await act(() => result.current.open());
      await act(() => result.current.choose([choice]));
      await act(() => result.current.confirm());
      expect(opts.revalidate).toHaveBeenCalledOnce();
      expect(result.current.locked).toBe(false);
      expect(
        sessionStorage.getItem(archimateSubmissionKey("principal:user:role", "d1")),
      ).toBeNull();
      await act(() => result.current.retry());
      expect(api.post).toHaveBeenCalledTimes(3);
    },
  );

  it("recovers a stored same-identity body after checking access, without flushing autosave", async () => {
    const body = {
      expected_digest: "digest",
      snapshot_xml: "saved",
      choices: [choice],
      review_fingerprint: "review",
      selected_operation_ids: ["op"],
      submission_uuid: "submission",
    };
    sessionStorage.setItem(
      archimateSubmissionKey("principal:user:role", "d1"),
      JSON.stringify({ identity: "principal:user:role", diagramId: "d1", body }),
    );
    const order: string[] = [];
    vi.mocked(api.get).mockImplementation(async () => {
      order.push("access");
      return { native_access: "full", native_can_write: true, content_digest: "digest" };
    });
    vi.mocked(api.post).mockImplementation(async () => {
      order.push("apply");
      return {
        diagram_id: "d1",
        submission_uuid: "submission",
        replayed: true,
        data: { xml: "canonical" },
        content_digest: "digest",
      };
    });
    const opts = options();
    const { result } = renderHook(() => useArchimateSync(opts));
    await act(() => result.current.retry());
    expect(order).toEqual(["access", "apply", "access"]);
    expect(opts.flush).not.toHaveBeenCalled();
    expect(opts.applied).toHaveBeenCalledOnce();
    expect(api.post).toHaveBeenCalledWith("/archimate/diagrams/d1/sync/apply", body);
  });
  it("only the latest CRUD choice can enable confirmation", async () => {
    let finish!: (value: ArchimateSyncPreviewResponse) => void;
    vi.mocked(api.post)
      .mockResolvedValueOnce(preview("initial"))
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      )
      .mockResolvedValueOnce({ ...preview("Write"), operations: preview("Write").operations.map(operation => ({ ...operation, operation_id: "write-operation", subject_id: "r2" })) });
    const { result } = renderHook(() => useArchimateSync(options()));
    await act(() => result.current.open());
    let older!: Promise<void>;
    act(() => {
      older = result.current.choose([choice]);
    });
    expect(result.current.canConfirm).toBe(false);
    await act(() => result.current.choose([{ ...choice, subject_id: "r2", attributes: { access_type: "Write" } }]));
    await act(async () => {
      finish({ ...preview("Read"), operations: preview("Read").operations.map(operation => ({ ...operation, operation_id: "read-operation" })) });
      await older;
    });
    expect(result.current.review?.review_fingerprint).toBe("Write");
    expect(result.current.canConfirm).toBe(true);
    expect(result.current.choices[0].attributes).toEqual({ access_type: "Write" });
    vi.mocked(api.post).mockImplementationOnce(async (_path, body) => ({ diagram_id: "d1", submission_uuid: (body as { submission_uuid: string }).submission_uuid, replayed: false, data: { xml: "canonical" }, content_digest: "digest", operations: [], summary: preview().summary }));
    await act(() => result.current.confirm());
    expect(vi.mocked(api.post).mock.calls[3][1]).toMatchObject({ review_fingerprint: "Write", selected_operation_ids: ["write-operation"], choices: [{ ...choice, subject_id: "r2", attributes: { access_type: "Write" } }] });
  });

  it("stores before writing, locks uncertain completion and retries 503 with the identical body", async () => {
    vi.mocked(api.post)
      .mockResolvedValueOnce(preview())
      .mockResolvedValueOnce(preview())
      .mockRejectedValueOnce(new ApiError("retry", 503, null))
      .mockImplementationOnce(async (_path, body) => {
        expect(
          sessionStorage.getItem(archimateSubmissionKey("principal:user:role", "d1")),
        ).toContain("submission_uuid");
        return {
          diagram_id: "d1",
          submission_uuid: (body as { submission_uuid: string }).submission_uuid,
          replayed: true,
          data: { xml: "canonical" },
          content_digest: "new",
          operations: [],
          summary: preview().summary,
        };
      });
    const opts = options();
    const { result } = renderHook(() => useArchimateSync(opts));
    await act(() => result.current.open());
    await act(() => result.current.choose([choice]));
    await act(async () => {
      const first = result.current.confirm();
      await result.current.confirm();
      await first;
    });
    expect(api.post).toHaveBeenCalledTimes(3);
    const body = vi.mocked(api.post).mock.calls[2][1];
    expect(result.current.locked).toBe(true);
    act(() => result.current.cancel());
    expect(result.current.locked).toBe(true);
    vi.mocked(api.get).mockResolvedValue({
      id: "d1",
      native_access: "full",
      native_can_write: true,
      content_digest: "new",
    });
    await act(() => result.current.retry());
    expect(vi.mocked(api.post).mock.calls[3][1]).toEqual(body);
    expect(opts.applied).toHaveBeenCalledOnce();
    expect(result.current.locked).toBe(false);
    expect(sessionStorage.getItem(archimateSubmissionKey("principal:user:role", "d1"))).toBeNull();
  });

  it("a failed drain prevents preview and Cancel never submits", async () => {
    const opts = options();
    opts.flush.mockRejectedValue(new Error("save failed"));
    const { result } = renderHook(() => useArchimateSync(opts));
    await act(() => result.current.open());
    expect(api.post).not.toHaveBeenCalled();
    expect(result.current.locked).toBe(false);
    act(() => result.current.cancel());
    expect(api.post).not.toHaveBeenCalled();
  });

  it("identity and impersonated role changes clear a pending body and ignore a late response", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.post)
      .mockResolvedValueOnce(preview())
      .mockResolvedValueOnce(preview())
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
    const opts = options();
    const { result, rerender } = renderHook(
      ({ identity }) => useArchimateSync({ ...opts, identity }),
      { initialProps: { identity: "user:admin" } },
    );
    await act(() => result.current.open());
    await act(() => result.current.choose([choice]));
    let submitted!: Promise<void>;
    act(() => {
      submitted = result.current.confirm();
    });
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
    expect(sessionStorage.getItem(archimateSubmissionKey("user:admin", "d1"))).not.toBeNull();
    rerender({ identity: "user:viewer" });
    await act(async () => {
      finish({ diagram_id: "d1", data: { xml: "private" }, content_digest: "private" });
      await submitted;
    });
    expect(opts.applied).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(archimateSubmissionKey("user:admin", "d1"))).toBeNull();
  });
});
