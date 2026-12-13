import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useNativeSaveQueue } from "./useNativeSaveQueue";

describe("native save queue", () => {
  it("does not hold the next diagram behind an old diagram's network write", async () => {
    let active = "d1";
    let finish!: () => void;
    let dirty = true;
    const write = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<undefined>((resolve) => {
            finish = () => resolve(undefined);
          }),
      )
      .mockResolvedValue(undefined);
    const { result, rerender } = renderHook(
      ({ scope }) =>
        useNativeSaveQueue({
          scope,
          capture: () => (dirty ? { id: active } : null),
          current: (snapshot) => snapshot.id === active,
          thumbnail: async () => undefined,
          write,
          committed: (snapshot) => {
            if (snapshot.id === active) dirty = false;
          },
        }),
      { initialProps: { scope: "d1" } },
    );
    let first!: Promise<void>;
    act(() => {
      first = result.current.flush();
    });
    await act(async () => {
      await Promise.resolve();
    });
    expect(write).toHaveBeenCalledTimes(1);
    active = "d2";
    rerender({ scope: "d2" });
    await act(() => result.current.flush());
    expect(write).toHaveBeenCalledTimes(2);
    await act(async () => {
      finish();
      await first;
    });
    expect(write).toHaveBeenCalledTimes(2);
  });
  it("drops a superseded thumbnail and drains the latest metadata and XML together", async () => {
    let generation = 1;
    let dirty = true;
    let finish!: (value: string) => void;
    const thumbnail = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<string>((resolve) => {
            finish = resolve;
          }),
      )
      .mockResolvedValue("latest");
    const write = vi.fn().mockResolvedValue("digest-two");
    const { result } = renderHook(() =>
      useNativeSaveQueue({
        capture: () =>
          dirty
            ? {
                generation,
                body: {
                  name: `name-${generation}`,
                  description: "draft",
                  xml: `xml-${generation}`,
                },
              }
            : null,
        current: (snapshot) => snapshot.generation === generation,
        thumbnail,
        write,
        committed: () => {
          dirty = false;
        },
      }),
    );
    let saving!: Promise<void>;
    act(() => {
      saving = result.current.flush();
    });
    generation = 2;
    await act(async () => {
      finish("obsolete");
      await saving;
    });
    expect(write).toHaveBeenCalledExactlyOnceWith(
      { generation: 2, body: { name: "name-2", description: "draft", xml: "xml-2" } },
      "latest",
    );
  });

  it("never writes a previous diagram after SVG rendering or overlaps writes", async () => {
    let active = true;
    let finish!: () => void;
    const write = vi.fn();
    const { result } = renderHook(() =>
      useNativeSaveQueue({
        capture: () => (active ? { id: "old" } : null),
        current: () => active,
        thumbnail: () =>
          new Promise<undefined>((resolve) => {
            finish = () => resolve(undefined);
          }),
        write,
        committed: vi.fn(),
      }),
    );
    const first = result.current.flush();
    expect(result.current.flush()).toBe(first);
    active = false;
    finish();
    await first;
    expect(write).not.toHaveBeenCalled();
  });

  it("rejects a failed save without clearing the draft", async () => {
    const committed = vi.fn();
    const { result } = renderHook(() =>
      useNativeSaveQueue({
        capture: () => ({ xml: "draft" }),
        current: () => true,
        thumbnail: async () => undefined,
        write: async () => {
          throw new Error("offline");
        },
        committed,
      }),
    );
    await expect(result.current.flush()).rejects.toThrow("offline");
    expect(committed).not.toHaveBeenCalled();
  });
});
