import { api, ApiError } from "@/api/client";
import type { ArchimateLdvDefaultUpdate, ArchimateLdvScope, EnterpriseObject, EnterpriseObjectCardMapping } from "@/types";

export function archimateDefaultConflict(error: unknown): ArchimateLdvScope | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null;
  if (!error.detail || typeof error.detail !== "object" || !("candidates" in error.detail)) return null;
  return error.detail as ArchimateLdvScope;
}

let registryIdentity: string | null = null;
let registryCache: EnterpriseObject[] | null = null;
let registryInflight: Promise<EnterpriseObject[]> | null = null;
let registryGeneration = 0;
const registryListeners = new Set<() => void>();

export function invalidateEnterpriseObjectRegistry() {
  registryGeneration += 1;
  registryCache = null;
  registryInflight = null;
  registryListeners.forEach((listener) => listener());
}

export function subscribeEnterpriseObjectRegistry(listener: () => void) {
  registryListeners.add(listener);
  return () => { registryListeners.delete(listener); };
}

export function loadEnterpriseObjectRegistry(readScope: string | null, revalidate: boolean | "reenter" = false): Promise<EnterpriseObject[]> {
  if (registryIdentity !== readScope) {
    registryIdentity = readScope;
    registryGeneration += 1;
    registryCache = null;
    registryInflight = null;
  }
  if (!readScope) return Promise.resolve([]);
  if (revalidate === "reenter") {
    registryGeneration += 1;
    registryCache = null;
    registryInflight = null;
  }
  if (registryInflight) return registryInflight;
  if (revalidate) registryCache = null;
  if (registryCache) return Promise.resolve(registryCache);
  const generation = registryGeneration;
  registryInflight = listEnterpriseObjects(true).then((objects) => {
    if (generation !== registryGeneration) return registryIdentity === readScope ? (registryInflight ?? registryCache ?? []) : [];
    registryCache = objects;
    return objects;
  }).finally(() => {
    if (generation === registryGeneration) registryInflight = null;
  });
  if (revalidate === "reenter") registryListeners.forEach((listener) => listener());
  return registryInflight;
}

export function invalidateArchimateShapeData() {
  invalidateEnterpriseObjectRegistry();
  invalidateArchimateLdvScopes();
}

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

export function loadArchimateLdvScopes(readScope: string | null, revalidate: boolean | "reenter" = false): Promise<ArchimateLdvScope[]> {
  if (scopeIdentity !== readScope) {
    scopeIdentity = readScope;
    scopeGeneration += 1;
    scopeCache = null;
    scopeInflight = null;
  }
  if (!readScope) return Promise.resolve([]);
  if (revalidate === "reenter") {
    scopeGeneration += 1;
    scopeCache = null;
    scopeInflight = null;
  }
  if (scopeInflight) return scopeInflight;
  if (revalidate) scopeCache = null;
  if (scopeCache) return Promise.resolve(scopeCache);
  const generation = scopeGeneration;
  scopeInflight = api.get<ArchimateLdvScope[]>("/metamodel/archimate-ldv/scopes?archimate_version=3.2").then((scopes) => {
    if (generation !== scopeGeneration) return scopeIdentity === readScope ? (scopeInflight ?? scopeCache ?? []) : [];
    scopeCache = scopes;
    return scopes;
  }).finally(() => {
    if (generation === scopeGeneration) scopeInflight = null;
  });
  if (revalidate === "reenter") scopeListeners.forEach((listener) => listener());
  return scopeInflight;
}

export async function setArchimateLdvDefault(body: ArchimateLdvDefaultUpdate): Promise<ArchimateLdvScope> {
  const scope = await api.put<ArchimateLdvScope>("/metamodel/archimate-ldv/default?archimate_version=3.2", body);
  invalidateArchimateShapeData();
  return scope;
}

/** List the ArchiMate Enterprise Object registry. `includeHidden` also
 *  returns rows with `is_hidden` set (default: standard list view omits them). */
export function listEnterpriseObjects(includeHidden?: boolean): Promise<EnterpriseObject[]> {
  return api.get<EnterpriseObject[]>(
    `/metamodel/enterprise-objects?archimate_version=3.2${includeHidden ? "&include_hidden=true" : ""}`,
  );
}

/** Create a custom Enterprise Object. Always lands with `is_standard: false`
 *  and `is_locked: false` server-side regardless of what `body` sends. */
export async function createEnterpriseObject(body: Partial<EnterpriseObject>): Promise<EnterpriseObject> {
  const object = await api.post<EnterpriseObject>("/metamodel/enterprise-objects?archimate_version=3.2", body);
  invalidateArchimateShapeData();
  return object;
}

/** Update name/description/icon/color/layer/aspect/is_hidden/sort_order. 422s
 *  if the object is locked (standard registry rows), or if `aspect` is set to
 *  something other than "passive"/"behavior"/"active"/null. */
export async function updateEnterpriseObject(
  key: string,
  body: Partial<EnterpriseObject>,
): Promise<EnterpriseObject> {
  const object = await api.patch<EnterpriseObject>(`/metamodel/enterprise-objects/${key}?archimate_version=3.2`, body);
  invalidateArchimateShapeData();
  return object;
}

/** Add a card-type (optionally subtype-scoped) mapping row. */
export async function addCardMapping(
  key: string,
  cardTypeKey: string,
  cardSubtypeKey?: string | null,
): Promise<EnterpriseObjectCardMapping> {
  const mapping = await api.post<EnterpriseObjectCardMapping>(`/metamodel/enterprise-objects/${key}/card-mappings?archimate_version=3.2`, {
    card_type_key: cardTypeKey,
    card_subtype_key: cardSubtypeKey ?? null,
  });
  invalidateArchimateShapeData();
  return mapping;
}

/** Remove a card-mapping row. 204 No Content. */
export async function removeCardMapping(key: string, mappingId: string): Promise<void> {
  await api.delete<void>(`/metamodel/enterprise-objects/${key}/card-mappings/${mappingId}?archimate_version=3.2`);
  invalidateArchimateShapeData();
}
