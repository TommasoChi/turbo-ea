import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import { problemsOf } from "./api";

describe("problemsOf", () => {
  it("returns a problem list as it is", () => {
    const listed = { problems: [{ code: "fallback_user_invalid", path: "fallback_user_id", params: {} }] };
    expect(problemsOf(new ApiError("x", 422, listed))).toEqual(listed.problems);
  });

  it("reads a bare code in the detail as no problem, since the server never sends that shape", () => {
    expect(problemsOf(new ApiError("x", 422, { code: "fallback_user_invalid" }))).toEqual([]);
  });

  it("returns nothing for any other failure", () => {
    expect(problemsOf(new ApiError("x", 500, "boom"))).toEqual([]);
    expect(problemsOf(new Error("x"))).toEqual([]);
  });
});
