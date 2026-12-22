import type { ArchimateVersion, RelationType } from "@/types";

export function guardedFields<T extends object>(original: T, changed: Partial<T>) {
  const keys = Object.keys(changed) as (keyof T)[];
  return {
    ...changed,
    expected_fields: Object.fromEntries(keys.map((key) => [key, original[key] ?? null])),
  };
}

export function isConflict(error: unknown): error is { status: 409; detail?: unknown } {
  return !!error && typeof error === "object" && "status" in error && error.status === 409;
}

export function isLayoutConflict(error: unknown) {
  return isConflict(error) && (
    error.detail === "field_changed: section_config" || error.detail === "field_changed: fields_schema"
  );
}

export function focusMapping(
  error: unknown,
  field: { current: HTMLDivElement | null },
  select: (profile: ArchimateVersion) => void,
  native = false,
  scheduleFocus: (focus: () => void) => void = requestAnimationFrame,
) {
  const detail = error && typeof error === "object" && "detail" in error ? error.detail : error;
  const message = typeof detail === "string" ? detail : (JSON.stringify(detail) ?? "");
  const profile =
    native ||
    message === "Choose an eligible ArchiMate shape" ||
    /3\.2|archimate_(?:shape_choice|type|reversed|access\b)/.test(message)
      ? "3.2"
      : /4\.0|archimate_(?:element|relationship|inverse|access_mode)/.test(message)
        ? "4.0"
        : null;
  if (!profile) return false;
  select(profile);
  scheduleFocus(() => {
    const inputs = field.current?.querySelectorAll<HTMLElement>('[role="combobox"]');
    const target = /inverse|reversed/.test(message)
      ? field.current?.querySelector<HTMLElement>("input[aria-describedby][type=checkbox]")
      : undefined;
    (target ?? inputs?.[/access/.test(message) && inputs.length > 1 ? 1 : 0])?.focus();
  });
  return true;
}

export function relationDraft(row?: RelationType) {
  return {
    "3.2": {
      relationship: row?.archimate_type ?? null,
      access: row?.archimate_access ?? null,
      inverse: row?.archimate_reversed ?? false,
    },
    "4.0": {
      relationship: row?.archimate_relationship ?? null,
      access: row?.archimate_access_mode ?? null,
      inverse: row?.archimate_inverse ?? false,
    },
  };
}

const relationKeys = {
  "3.2": {
    rel: "archimate_type",
    mode: "archimate_access",
    inverse: "archimate_reversed",
    access: "Access",
  },
  "4.0": {
    rel: "archimate_relationship",
    mode: "archimate_access_mode",
    inverse: "archimate_inverse",
    access: "access",
  },
} as const;
type RelationDraft = ReturnType<typeof relationDraft>;

function changedMapping(
  profile: ArchimateVersion,
  old: RelationDraft["3.2"],
  next: RelationDraft["3.2"],
) {
  const { rel, mode, inverse, access } = relationKeys[profile];
  const changes: Record<string, unknown> = {};
  if (next.relationship !== old.relationship) changes[rel] = next.relationship;
  // The server resets a dormant native Access inversion on transition.
  const effectiveInverse = old.relationship !== "Access" && old.inverse;
  if (next.relationship !== "Access" && next.inverse !== effectiveInverse)
    changes[inverse] = next.inverse;
  if (next.relationship === access && next.access !== old.access) changes[mode] = next.access;
  return changes;
}

export function relationFields(draft: RelationDraft, original?: RelationType) {
  const before = relationDraft(original);
  const fields: Record<string, unknown> = {};
  const expected: Record<string, unknown> = {};
  for (const profile of ["3.2", "4.0"] as const) {
    const { rel, mode, inverse } = relationKeys[profile];
    const old = before[profile];
    const changes = changedMapping(profile, old, draft[profile]);
    if (!Object.keys(changes).length) continue;
    Object.assign(fields, changes);
    expected[profile] = {
      relation: { [rel]: old.relationship, [mode]: old.access, [inverse]: old.inverse },
    };
  }
  return original && Object.keys(expected).length
    ? { ...fields, expected_mappings: expected }
    : fields;
}
