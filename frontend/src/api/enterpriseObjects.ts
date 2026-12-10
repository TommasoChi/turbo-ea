import { api } from "@/api/client";
import type { ArchimateLdvDefaultUpdate, ArchimateLdvScope, EnterpriseObject, EnterpriseObjectCardMapping } from "@/types";

let scopeIdentity: string | null = null;
let scopeCache: ArchimateLdvScope[] | null = null;
let scopeInflight: Promise<ArchimateLdvScope[]> | null = null;
let scopeGeneration = 0;
const scopeListeners = new Set<() => void>();

export function invalidateArchimateLdvScopes() {
  scopeGeneration += 1;
  scopeCache = null;
  scopeInflight = null;
  scopeListeners.forEach((listener) => listener());
}

export function subscribeArchimateLdvScopes(listener: () => void) {
  scopeListeners.add(listener);
  return () => { scopeListeners.delete(listener); };
}

export function loadArchimateLdvScopes(readScope: string | null, revalidate = false): Promise<ArchimateLdvScope[]> {
  if (scopeIdentity !== readScope) {
    scopeIdentity = readScope;
    scopeGeneration += 1;
    scopeCache = null;
    scopeInflight = null;
  }
  if (!readScope) return Promise.resolve([]);
  if (scopeInflight) return scopeInflight;
  if (revalidate) scopeCache = null;
  if (scopeCache) return Promise.resolve(scopeCache);
  const generation = scopeGeneration;
  scopeInflight = api.get<ArchimateLdvScope[]>("/metamodel/archimate-ldv/scopes").then((scopes) => {
    if (generation === scopeGeneration) scopeCache = scopes;
    return scopes;
  }).finally(() => {
    if (generation === scopeGeneration) scopeInflight = null;
  });
  return scopeInflight;
}

export async function setArchimateLdvDefault(body: ArchimateLdvDefaultUpdate): Promise<ArchimateLdvScope> {
  const scope = await api.put<ArchimateLdvScope>("/metamodel/archimate-ldv/default", body);
  invalidateArchimateLdvScopes();
  return scope;
}

/** List the ArchiMate Enterprise Object registry. `includeHidden` also
 *  returns rows with `is_hidden` set (default: standard list view omits them). */
export function listEnterpriseObjects(includeHidden?: boolean): Promise<EnterpriseObject[]> {
  return api.get<EnterpriseObject[]>(
    `/metamodel/enterprise-objects${includeHidden ? "?include_hidden=true" : ""}`,
  );
}

/** Create a custom Enterprise Object. Always lands with `is_standard: false`
 *  and `is_locked: false` server-side regardless of what `body` sends. */
export function createEnterpriseObject(body: Partial<EnterpriseObject>): Promise<EnterpriseObject> {
  return api.post<EnterpriseObject>("/metamodel/enterprise-objects", body);
}

/** Update name/description/icon/color/layer/aspect/is_hidden/sort_order. 422s
 *  if the object is locked (standard registry rows), or if `aspect` is set to
 *  something other than "passive"/"behavior"/"active"/null. */
export async function updateEnterpriseObject(
  key: string,
  body: Partial<EnterpriseObject>,
): Promise<EnterpriseObject> {
  const object = await api.patch<EnterpriseObject>(`/metamodel/enterprise-objects/${key}`, body);
  invalidateArchimateLdvScopes();
  return object;
}

/** Add a card-type (optionally subtype-scoped) mapping row. */
export async function addCardMapping(
  key: string,
  cardTypeKey: string,
  cardSubtypeKey?: string | null,
): Promise<EnterpriseObjectCardMapping> {
  const mapping = await api.post<EnterpriseObjectCardMapping>(`/metamodel/enterprise-objects/${key}/card-mappings`, {
    card_type_key: cardTypeKey,
    card_subtype_key: cardSubtypeKey ?? null,
  });
  invalidateArchimateLdvScopes();
  return mapping;
}

/** Remove a card-mapping row. 204 No Content. */
export async function removeCardMapping(key: string, mappingId: string): Promise<void> {
  await api.delete<void>(`/metamodel/enterprise-objects/${key}/card-mappings/${mappingId}`);
  invalidateArchimateLdvScopes();
}
