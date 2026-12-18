import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import { problemsOf } from "./api";

describe("problemsOf", () => {
  it("reads a single refusal code as one problem", () => {
    expect(problemsOf(new ApiError("x", 422, { code: "fallback_user_invalid" }))).toEqual([
      { code: "fallback_user_invalid", path: "", params: {} },
    ]);
  });

  it("returns a problem list as it is, and nothing for any other failure", () => {
    const listed = { problems: [{ code: "name_required", path: "name", params: {} }] };
    expect(problemsOf(new ApiError("x", 422, listed))).toEqual(listed.problems);
    expect(problemsOf(new ApiError("x", 500, "boom"))).toEqual([]);
    expect(problemsOf(new Error("x"))).toEqual([]);
  });
});
