import type { TFunction } from "i18next";
import { ApiError } from "@/api/client";

export function versionError(error: unknown, t: TFunction): string | undefined {
  if (!(error instanceof ApiError)) return undefined;
  switch (error.detail) {
    case "archimate_version_unavailable":
      return t("archimate:version.errors.unavailable");
    case "archimate_version_invalid":
      return t("archimate:version.errors.invalid");
    case "archimate_version_immutable":
      return t("archimate:version.errors.immutable");
    default:
      return undefined;
  }
}
