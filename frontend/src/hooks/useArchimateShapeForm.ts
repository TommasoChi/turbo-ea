import { useEffect, useRef, useState } from "react";
import { invalidateArchimateShapeData } from "@/api/enterpriseObjects";
import { elementLabel } from "@/features/archimate/engine/elementLabel";
import { resolveLdvShape } from "@/features/archimate/mapping/resolveLdvShape";
import { ELEMENT_INFO, isElementType } from "@/features/archimate/taxonomy/elements";
import { authReadScope } from "@/lib/authReadScope";
import type {
  ArchimateElementOption,
  ArchimateLdvScope,
  ArchimateShapeChoice,
  EnterpriseObject,
} from "@/types";
import { useAuthContext } from "./AuthContext";
import { useArchimateEnabled } from "./useArchimateEnabled";
import { useArchimateLdvScopes } from "./useArchimateLdvScopes";
import { useEnterpriseObjectRegistry } from "./useEnterpriseObjectRegistry";
import { usePermissions } from "./usePermissions";

type Draft = { session: string; element: string | null; expected: string | null; stale: boolean };

function readShape(typeKey: string, subtypeKey: string | null, scopes: ArchimateLdvScope[]) {
  const exact = scopes.find(
    (scope) => scope.card_type_key === typeKey && scope.card_subtype_key === subtypeKey,
  );
  const effective = resolveLdvShape(typeKey, subtypeKey, scopes);
  const explicit = exact?.candidates.find(
    (candidate) => candidate.mapping_id === exact.default_mapping_id,
  );
  const unavailable = !!exact?.default_mapping_id && !explicit;
  let status: string = effective.reason ?? "automatic";
  if (unavailable) status = "unavailable";
  else if (!exact && subtypeKey !== null && effective.element_type) status = "inherited";
  else if (explicit) status = "explicit";
  const storedValue = unavailable ? null : (explicit?.element_type ?? effective.element_type);
  return { exact, effective, explicit, status, storedValue };
}

function shapeOption(object: EnterpriseObject): ArchimateElementOption | null {
  if (!isElementType(object.key)) return null;
  const info = ELEMENT_INFO[object.key];
  return {
    key: object.key,
    name: object.name || elementLabel(object.key),
    layer: info.layer,
    color: object.color,
    eligible:
      !object.is_hidden && !object.is_locked && object.is_standard && info.aspect !== "connector",
  };
}

function draftChoice(
  draft: Draft | null,
  subtypeKey: string | null,
  ready: boolean,
  currentDefault: string | null,
): ArchimateShapeChoice | undefined {
  if (!draft || !ready) return undefined;
  return {
    archimate_version: "3.2",
    subtype_key: subtypeKey,
    element_key: draft.element,
    expected_default_mapping_id: draft.stale ? currentDefault : draft.expected,
  };
}

function mappingFields(
  key: string | null,
  choice: ArchimateShapeChoice | undefined,
  drawDraft: { original: string | null } | null,
) {
  if (!(choice || drawDraft)) return {};
  const scope = key === null ? "type" : "subtype:" + key;
  const expected_mappings: Record<string, unknown> = {};
  if (choice)
    expected_mappings["3.2"] = {
      [scope]: { default_mapping_id: choice.expected_default_mapping_id },
    };
  if (drawDraft) expected_mappings["4.0"] = { [scope]: { archimate_element: drawDraft.original } };
  return choice
    ? { archimate_shape_choice: { ...choice, subtype_key: key }, expected_mappings }
    : { expected_mappings };
}

export function useArchimateShapeForm(
  typeKey: string,
  subtypeKey: string | null,
  active: boolean,
  storedElement: string | null = null,
) {
  const { user } = useAuthContext();
  const { can } = usePermissions(user);
  const { archimateLoaded, archimateEnabled } = useArchimateEnabled();
  const drawVisible = archimateLoaded && can("admin.metamodel");
  const drawEnabled = drawVisible && active;
  const visible = drawVisible && archimateEnabled;
  const enabled = visible && active;
  const registry = useEnterpriseObjectRegistry(enabled);
  const mapping = useArchimateLdvScopes(enabled);
  const identity = authReadScope(user);
  const session = JSON.stringify([identity, typeKey, subtypeKey, enabled, drawEnabled]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [draw, setDraw] = useState<{
    session: string;
    original: string | null;
    value: string | null;
  } | null>(null);
  const drawDraft = draw?.session === session ? draw : null;
  const field = useRef<HTMLDivElement>(null);
  useEffect(() => {
    setDraft((current) => (current?.session === session ? current : null));
    setDraw((current) => (current?.session === session ? current : null));
  }, [session]);
  const currentDraft = draft?.session === session ? draft : null;
  const { exact, effective, explicit, status, storedValue } = readShape(
    typeKey,
    subtypeKey,
    mapping.scopes,
  );
  const ready =
    enabled && !registry.loading && !registry.error && !mapping.loading && !mapping.error;
  const options = registry.objects.map(shapeOption).filter((option) => option !== null);
  const value = currentDraft ? currentDraft.element : storedValue;
  const choice = draftChoice(currentDraft, subtypeKey, ready, exact?.default_mapping_id ?? null);
  return {
    field,
    subtype: subtypeKey !== null,
    drawValue: drawDraft ? drawDraft.value : storedElement,
    drawChange: (value: string | null) => {
      if (!drawEnabled) return;
      const original = drawDraft ? drawDraft.original : storedElement;
      setDraw(value === original ? null : { session, original, value });
    },
    drawFields: drawDraft ? { archimate_element: drawDraft.value } : {},
    mappingFields: (key = subtypeKey) => mappingFields(key, choice, drawDraft),
    visible,
    drawVisible,
    ready,
    options,
    value,
    status,
    choice,
    dirty: !!currentDraft || !!drawDraft,
    blocked: !!currentDraft && !ready,
    effectiveElement: effective.element_type,
    identity,
    canEdit: can("admin.metamodel"),
    error: registry.error || mapping.error,
    loading: registry.loading || mapping.loading,
    stale: currentDraft?.stale ?? false,
    onChange: (element: string | null) => {
      if (!ready) return;
      if (element === explicit?.element_type) {
        setDraft(null);
        return;
      }
      if (element === null || options.some((option) => option.key === element && option.eligible))
        setDraft({ session, element, expected: exact?.default_mapping_id ?? null, stale: false });
    },
    retry: invalidateArchimateShapeData,
    conflict: () => {
      setDraft((current) => (current?.session === session ? { ...current, stale: true } : null));
      invalidateArchimateShapeData();
    },
    reset: () => {
      setDraft(null);
      setDraw(null);
    },
  };
}
