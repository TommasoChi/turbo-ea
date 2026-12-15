import { Alert, Box, Button, CircularProgress, FormControl, InputLabel, MenuItem, Select } from "@mui/material";
import { useEffect, useRef, useState } from "react";
import { versionError } from "@/features/archimate/versionError";
import { useTranslation } from "react-i18next";
import { archimateDefaultConflict, invalidateArchimateShapeData, setArchimateLdvDefault } from "@/api/enterpriseObjects";
import { useArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import { useArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { useAuthContext } from "@/hooks/AuthContext";
import { usePermissions } from "@/hooks/usePermissions";
import { authReadScope } from "@/lib/authReadScope";
import type { ArchimateLdvScope, EnterpriseObject } from "@/types";
import ArchimateElementIcon from "@/components/ArchimateElementIcon";

type Props = { cardTypeKey: string; cardSubtypeKey: string | null; objects: EnterpriseObject[]; onSaved?: () => void; onEditStateChange?: (state: { dirty: boolean; busy: boolean }) => void };
type DefaultDraft = { session: string; selected: string; expected: string | null; stale: boolean };
type LatestScope = { session: string; scope: ArchimateLdvScope; source: ArchimateLdvScope[] };

function preferenceView(scopes: ArchimateLdvScope[], latest: LatestScope | null, draft: DefaultDraft | null, session: string, typeKey: string, subtypeKey: string | null) {
  const scope = (latest?.session === session && latest.source === scopes ? latest.scope : null)
    ?? scopes.find((row) => row.card_type_key === typeKey && row.card_subtype_key === subtypeKey);
  const currentDraft = draft?.session === session ? draft : null;
  return { scope, currentDraft, selected: currentDraft?.selected ?? scope?.default_mapping_id ?? "" };
}

export default function LdvMappingDefaultEditor({ cardTypeKey, cardSubtypeKey, objects, onSaved, onEditStateChange }: Props) {
  const { t } = useTranslation(["admin", "archimate"]);
  const [versionNotice, setVersionNotice] = useState<string | null>(null);
  const { user } = useAuthContext();
  const { can } = usePermissions(user);
  const { archimateLoaded, archimateEnabled } = useArchimateEnabled();
  const enabled = can("admin.metamodel") && archimateLoaded && archimateEnabled;
  const session = JSON.stringify([authReadScope(user), cardTypeKey, cardSubtypeKey, enabled]);
  const sessionRef = useRef({ key: session });
  if (sessionRef.current.key !== session) sessionRef.current = { key: session };
  const { scopes, loading, error, retry } = useArchimateLdvScopes(enabled);
  const [draft, setDraft] = useState<DefaultDraft | null>(null);
  const [notice, setNotice] = useState<{ session: string; kind: "stale" | "error" } | null>(null);
  const [latest, setLatest] = useState<LatestScope | null>(null);
  const [savingSession, setSavingSession] = useState<string | null>(null);
  const inflight = useRef<object | null>(null);
  useEffect(() => {
    if (sessionRef.current.key !== session) return;
    setDraft(null);
    setLatest(null);
    setNotice(null);
    setVersionNotice(null);
    setSavingSession(null);
    inflight.current = null;
  }, [session]);
  const { scope, currentDraft, selected } = preferenceView(scopes, latest, draft, session, cardTypeKey, cardSubtypeKey);
  const expected = currentDraft && !currentDraft.stale ? currentDraft.expected : scope?.default_mapping_id ?? null;
  const saving = savingSession === session;
  const dirty = selected !== scopeDefault(scope);
  const reportRef = useRef(onEditStateChange);
  reportRef.current = onEditStateChange;
  useEffect(() => { reportRef.current?.({ dirty, busy: saving }); }, [dirty, saving]);
  useEffect(() => () => reportRef.current?.({ dirty: false, busy: false }), []);
  const save = async () => {
    if (!enabled || loading || error || !scope || inflight.current === sessionRef.current) return;
    const submitted = sessionRef.current;
    inflight.current = submitted;
    setSavingSession(session);
    setVersionNotice(null);
    const finish = () => {
      if (sessionRef.current !== submitted) return;
      inflight.current = null;
      setSavingSession(null);
    };
    const failed = (failure: unknown) => {
      if (sessionRef.current !== submitted) return;
      const localized = versionError(failure, t);
      setVersionNotice(localized ?? null);
      if (localized) { setNotice(null); return; }
      const conflict = archimateDefaultConflict(failure);
      if (!conflict) { setNotice({ session, kind: "error" }); return; }
      setLatest({ session, source: scopes, scope: conflict });
      setDraft({ session, selected, expected: scope.default_mapping_id, stale: true });
      setNotice({ session, kind: "stale" });
      invalidateArchimateShapeData();
    };
    try {
      await setArchimateLdvDefault({ card_type_key: cardTypeKey, card_subtype_key: cardSubtypeKey,
        mapping_id: selected || null, expected_mapping_id: expected });
      if (sessionRef.current !== submitted) return;
      setDraft(null);
      setLatest(null);
      setNotice(null);
      onSaved?.();
    } catch (failure) {
      failed(failure);
    } finally {
      finish();
    }
  };
  if (!enabled) return null;
  const message = notice?.session === session ? notice.kind : null;
  return <Box sx={{ py: 1 }}>
    <DefaultStatus versionNotice={versionNotice} loading={loading} error={error} retry={retry} message={message} />
    {scope && <ScopePreference scope={scope} selected={selected} objects={objects} disabled={saving || loading || error}
      onChange={(selected) => setDraft({ session, selected, expected: scope.default_mapping_id, stale: false })} onSave={save} />}
  </Box>;
}

function scopeDefault(scope: ArchimateLdvScope | undefined) { return scope?.default_mapping_id ?? ""; }

function DefaultStatus({ loading, error, retry, message, versionNotice }: { versionNotice: string | null; loading: boolean; error: boolean; retry: () => void; message: "stale" | "error" | null }) {
  const { t } = useTranslation(["admin", "common"]);
  return <>
    {versionNotice && <Alert severity="error">{versionNotice}</Alert>}
    {loading && <CircularProgress size={20} />}
    {error && <Alert severity="error" action={<Button onClick={retry}>{t("common:actions.retry")}</Button>}>{t("metamodel.ldvDefaultLoadError")}</Alert>}
    {message && <Alert severity={message === "stale" ? "warning" : "error"} sx={{ mb: 1 }}>{t(message === "stale" ? "metamodel.ldvDefaultStale" : "metamodel.ldvDefaultSaveError")}</Alert>}
  </>;
}

function ScopePreference({ scope, selected, objects, disabled, onChange, onSave }: {
  scope: ArchimateLdvScope; selected: string; objects: EnterpriseObject[]; disabled: boolean;
  onChange: (selected: string) => void; onSave: () => void;
}) {
  const { t } = useTranslation("admin");
  const labelId = `ldv-default-${scope.card_type_key}-${scope.card_subtype_key ?? "all"}`;
  return <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
      <FormControl size="small" sx={{ minWidth: { xs: 0, sm: 240 }, width: { xs: "100%", sm: "auto" } }}>
        <InputLabel id={labelId}>{t("metamodel.ldvDefaultShape")}</InputLabel>
        <Select displayEmpty labelId={labelId} label={t("metamodel.ldvDefaultShape")} value={selected} disabled={disabled}
          onChange={(event) => onChange(event.target.value)}>
          <MenuItem value="">{t("metamodel.ldvNoDefault")}</MenuItem>
          {selected && !scope.candidates.some((candidate) => candidate.mapping_id === selected) && <MenuItem value={selected} disabled>{t("metamodel.ldvUnavailableDefault")}</MenuItem>}
          {scope.candidates.map((candidate) => {
            const object = objects.find((object) => object.key === candidate.element_type);
            return <MenuItem key={candidate.mapping_id} value={candidate.mapping_id} sx={{ gap: 1 }}>
              <ArchimateElementIcon elementId={candidate.element_type} color={object?.color} />
              {object?.name ?? candidate.element_type.replace(/([a-z])([A-Z])/g, "$1 $2")}
            </MenuItem>;
          })}
        </Select>
      </FormControl>
      <Button variant="outlined" disabled={disabled || selected === (scope.default_mapping_id ?? "")} onClick={onSave}>{t("metamodel.ldvSaveDefault")}</Button>
  </Box>;
}
