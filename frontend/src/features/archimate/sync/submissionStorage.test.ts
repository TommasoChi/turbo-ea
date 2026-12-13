import { beforeEach, describe, expect, it, vi } from "vitest";
import { archimateSubmissionKey, clearArchimateSubmissions } from "./submissionStorage";

beforeEach(() => sessionStorage.clear());
describe("native submission storage", () => {
  it("keeps actor/role and diagram boundaries collision-free", () => {
    expect(archimateSubmissionKey("principal:user:admin", "a:b")).not.toBe(
      archimateSubmissionKey("principal:user:admin:a", "b"),
    );
    expect(archimateSubmissionKey("principal:user:admin", "d1")).not.toBe(
      archimateSubmissionKey("principal:user:viewer", "d1"),
    );
    expect(archimateSubmissionKey("principal:user:admin", "d1")).not.toBe(
      archimateSubmissionKey("principal:user:admin", "d2"),
    );
  });
  it("clears only native pending submissions on logout, including other diagrams", () => {
    sessionStorage.setItem(archimateSubmissionKey("actor", "d1"), "first");
    sessionStorage.setItem(archimateSubmissionKey("actor", "d2"), "second");
    sessionStorage.setItem("sso_config", "keep");
    clearArchimateSubmissions();
    expect(sessionStorage.length).toBe(1);
    expect(sessionStorage.getItem("sso_config")).toBe("keep");
  });
  it("lets logout finish when storage is unavailable", () => {
    const key = vi.spyOn(Object.getPrototypeOf(sessionStorage), "key").mockImplementation(() => {
      throw new Error("unavailable");
    });
    sessionStorage.setItem("anything", "value");
    expect(() => clearArchimateSubmissions()).not.toThrow();
    key.mockRestore();
  });
});
