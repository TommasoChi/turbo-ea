import type { CardType, DashboardBranch } from "@/types";
import { locationFields } from "../widgetConfigModel";

/** The field a map reads by default: one keyed `location`, else the type's only text field. */
export function defaultLocationField(type: CardType | undefined): string {
  const fields = locationFields(type);
  return (
    fields.find((f) => f.key === "location")?.key ?? (fields.length === 1 ? fields[0].key : "")
  );
}

// CardPicker keeps only id/name/type. A branch is identified by its canonical path.
export function branchOption({ path, type }: DashboardBranch) {
  return { id: path, name: path, type };
}
