import {
  Alert,
  Box,
  Button,
  CircularProgress,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
} from "@mui/material";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "@/api/client";
import { setArchimateLdvDefault } from "@/api/enterpriseObjects";
import { useArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import type { ArchimateLdvScope, EnterpriseObject } from "@/types";

type Props = { cardTypeKey: string; cardSubtypeKey: string | null; objects: EnterpriseObject[] };

export default function LdvMappingDefaultEditor({ cardTypeKey, cardSubtypeKey, objects }: Props) {
  const { t } = useTranslation(["admin", "common"]);
  const { scopes, loading, error, retry } = useArchimateLdvScopes();
  const [latest, setLatest] = useState<{
    scope: ArchimateLdvScope;
    source: ArchimateLdvScope[];
  } | null>(null);
  const [notice, setNotice] = useState<"stale" | "error" | null>(null);
  const scope =
    (latest?.source === scopes ? latest.scope : null) ??
    scopes.find(
      (candidate) =>
        candidate.card_type_key === cardTypeKey && candidate.card_subtype_key === cardSubtypeKey,
    );
  if (!scope)
    return (
      <Box>
        {loading && <CircularProgress size={20} />}
        {error && (
          <Alert
            severity="error"
            action={<Button onClick={retry}>{t("common:actions.retry")}</Button>}
          >
            {t("metamodel.ldvDefaultLoadError")}
          </Alert>
        )}
      </Box>
    );
  return (
    <Box sx={{ py: 1 }}>
      {notice && (
        <Alert severity={notice === "stale" ? "warning" : "error"} sx={{ mb: 1 }}>
          {t(notice === "stale" ? "metamodel.ldvDefaultStale" : "metamodel.ldvDefaultSaveError")}
        </Alert>
      )}
      <ScopePreference
        key={scope.default_mapping_id ?? "unset"}
        scope={scope}
        objects={objects}
        onSaved={() => {
          setLatest(null);
          setNotice(null);
        }}
        onError={(error) => {
          const stale = conflictScope(error);
          if (stale) {
            setLatest({ scope: stale, source: scopes });
            setNotice("stale");
          } else setNotice("error");
        }}
      />
    </Box>
  );
}

function conflictScope(error: unknown): ArchimateLdvScope | null {
  return error instanceof ApiError &&
    error.status === 409 &&
    typeof error.detail === "object" &&
    error.detail !== null &&
    "candidates" in error.detail
    ? (error.detail as ArchimateLdvScope)
    : null;
}

function ScopePreference({
  scope,
  objects,
  onSaved,
  onError,
}: {
  scope: ArchimateLdvScope;
  objects: EnterpriseObject[];
  onSaved: (scope: ArchimateLdvScope) => void;
  onError: (error: unknown) => void;
}) {
  const { t } = useTranslation("admin");
  const [selected, setSelected] = useState(scope.default_mapping_id ?? "");
  const [saving, setSaving] = useState(false);
  const labelId = `ldv-default-${scope.card_type_key}-${scope.card_subtype_key ?? "all"}`;
  const save = async () => {
    setSaving(true);
    try {
      onSaved(
        await setArchimateLdvDefault({
          card_type_key: scope.card_type_key,
          card_subtype_key: scope.card_subtype_key,
          mapping_id: selected || null,
          expected_mapping_id: scope.default_mapping_id,
        }),
      );
    } catch (error) {
      onError(error);
    } finally {
      setSaving(false);
    }
  };
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
      <FormControl size="small" sx={{ minWidth: 240 }}>
        <InputLabel id={labelId}>{t("metamodel.ldvDefaultShape")}</InputLabel>
        <Select
          labelId={labelId}
          label={t("metamodel.ldvDefaultShape")}
          value={selected}
          disabled={saving}
          onChange={(event) => setSelected(event.target.value)}
        >
          <MenuItem value="">{t("metamodel.ldvNoDefault")}</MenuItem>
          {scope.default_mapping_id &&
            !scope.candidates.some(
              (candidate) => candidate.mapping_id === scope.default_mapping_id,
            ) && (
              <MenuItem value={scope.default_mapping_id} disabled>
                {t("metamodel.ldvUnavailableDefault")}
              </MenuItem>
            )}
          {scope.candidates.map((candidate) => (
            <MenuItem key={candidate.mapping_id} value={candidate.mapping_id}>
              {objects.find((object) => object.key === candidate.element_type)?.name ??
                candidate.element_type}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
      <Button
        variant="outlined"
        disabled={saving || selected === (scope.default_mapping_id ?? "")}
        onClick={save}
      >
        {t("metamodel.ldvSaveDefault")}
      </Button>
    </Box>
  );
}
