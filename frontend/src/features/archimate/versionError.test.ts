import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import i18n from "@/i18n";
import { versionError } from "./versionError";

describe("versionError", () => {
  it.each([409, 422])("localizes the exact version details for HTTP %s", (status) => {
    const t = i18n.getFixedT("en", "archimate");
    expect(versionError(new ApiError("raw", status, "archimate_version_unavailable"), t)).toBe(
      "This ArchiMate version is not available yet.",
    );
    expect(versionError(new ApiError("raw", status, "archimate_version_invalid"), t)).toBe(
      "The ArchiMate version is invalid.",
    );
    expect(versionError(new ApiError("raw", status, "archimate_version_immutable"), t)).toBe(
      "The ArchiMate version cannot be changed after creation.",
    );
  });
  it("leaves unrelated errors to the existing handler", () => {
    const t = i18n.getFixedT("en", "archimate");
    for (const error of [
      new Error("archimate_version_invalid"),
      new ApiError("raw", 422, "other"),
      new ApiError("raw", 409, { code: "archimate_version_invalid" }),
      null,
    ])
      expect(versionError(error, t)).toBeUndefined();
  });
});
