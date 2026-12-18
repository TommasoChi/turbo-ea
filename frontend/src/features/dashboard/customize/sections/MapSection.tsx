/**
 * What a map plots: the cards of one type (required — only types with a text
 * field are offered), the text field that holds each card's location, the
 * measure a dot's size adds up (none counts cards), and optionally one card
 * whose subtree alone is shown. That card is stored by its name path, built
 * from the scoped branch catalogue — never by id, so the widget passes
 * the no-id rule and survives a workspace transfer.
 */

import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "@/api/client";
import CardPicker from "@/components/CardPicker";
import type { CardSearchSource } from "@/hooks/useCardSearch";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import { useFieldLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import type { CardType, DashboardBranch } from "@/types";
import { withQuery } from "../../dashboardQuery";
import {
  BENEATH_MAX,
  cleanQuery,
  draftQuery,
  locationFields,
  measureGroup,
} from "../widgetConfigModel";
import { branchOption, defaultLocationField } from "./mapFields";
import SelectField from "./SelectField";
import type { DraftProps } from "./types";
import { useConfigLabels } from "./useConfigLabels";

const NONE = "";

interface Props extends DraftProps {
  cardTypes: CardType[];
  /** The measures on offer for the chosen card type. */
  measures: string[];
}

export default function MapSection({ draft, set, setQuery, cardTypes, measures }: Props) {
  const { t } = useTranslation("common");
  const typeLabel = useTypeLabel();
  const fieldLabel = useFieldLabel();
  const labels = useConfigLabels();
  const query = draft.query;
  const typeKey = query.card_type ?? null;
  const mappable = cardTypes.filter((ct) => locationFields(ct).length > 0);
  const selected = cardTypes.find((ct) => ct.key === typeKey);
  const params = new URLSearchParams({ location: draft.locationField });
  if (draft.sizeField) params.set("size", draft.sizeField);
  const url = withQuery(
    "/dashboards/places/branches",
    cleanQuery(draftQuery(draft), "chart", "map"),
    params.toString(),
  );

  return (
    <Stack spacing={2} data-testid="config-map">
      <SelectField
        label={t("dashboard.config.cardType")}
        value={typeKey ?? NONE}
        onChange={(v) => {
          const type = cardTypes.find((ct) => ct.key === v);
          setQuery({ card_type: v || null });
          set("locationField", defaultLocationField(type));
          set("beneath", "");
        }}
        options={mappable.map((ct) => ({ value: ct.key, label: typeLabel(ct) }))}
        required
        helperText={t("dashboard.config.mapCardTypeHelp")}
        testId="config-card-type"
      />
      <SelectField
        label={t("dashboard.config.locationField")}
        value={draft.locationField}
        onChange={(v) => set("locationField", v)}
        options={locationFields(selected).map((f) => ({ value: f.key, label: fieldLabel(f) }))}
        required
        helperText={t("dashboard.config.locationFieldHelp")}
        testId="config-location-field"
      />
      <SelectField
        label={t("dashboard.config.dotSize")}
        value={draft.sizeField}
        onChange={(v) => set("sizeField", v)}
        options={[
          { value: NONE, label: t("dashboard.config.dotSizeCount") },
          ...measures.map((m) => ({
            value: m,
            label: labels.measure(m, typeKey),
            group: t(`dashboard.config.group.${measureGroup(m)}`),
          })),
        ]}
        helperText={t("dashboard.config.dotSizeHelp")}
        testId="config-dot-size"
      />
      <Box data-testid="config-beneath">
        {draft.beneath ? (
          <Stack spacing={0.5}>
            <Typography variant="caption" color="text.secondary">
              {t("dashboard.config.beneath")}
            </Typography>
            <Box>
              <Chip
                label={draft.beneath}
                onDelete={() => set("beneath", "")}
                data-testid="config-beneath-chip"
                title={t("dashboard.config.beneathClear")}
              />
            </Box>
          </Stack>
        ) : (
          <BranchPicker
            key={url}
            url={url}
            enabled={Boolean(typeKey && draft.locationField)}
            select={(path) => set("beneath", path)}
          />
        )}
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ display: "block", mt: 0.5, mx: 1.75 }}
        >
          {t("dashboard.config.beneathHelp")}
        </Typography>
        {draft.beneath && (
          <Typography
            variant="caption"
            color="text.secondary"
            data-testid="config-beneath-visible"
            sx={{ display: "block", mt: 0.5, mx: 1.75 }}
          >
            {t("dashboard.config.beneathVisible")}
          </Typography>
        )}
      </Box>
    </Stack>
  );
}

// Remount on scope changes so even the previous page cannot be selected while loading.
function BranchPicker({
  url,
  enabled,
  select,
}: {
  url: string;
  enabled: boolean;
  select: (path: string) => void;
}) {
  const { t } = useTranslation("common");
  const [error, setError] = useState(false);
  const [refine, setRefine] = useState(false);
  const { run } = useLatestRequest();
  const searchSource = useCallback<CardSearchSource>(
    async (params) => {
      const search = params.get("search");
      const path = search
        ? url + "&" + new URLSearchParams({ search: search.slice(0, BENEATH_MAX) })
        : url;
      let items: ReturnType<typeof branchOption>[] = [];
      await run(async ({ signal, isCurrent }) => {
        try {
          const branches = await api.get<DashboardBranch[]>(path, { signal });
          if (!isCurrent()) return;
          items = branches.map(branchOption);
          setRefine(items.length === 50);
          setError(false);
        } catch {
          if (!isCurrent()) return;
          setRefine(false);
          setError(true);
        }
      });
      return { items, total: items.length };
    },
    [run, url],
  );
  return (
    <>
      <CardPicker
        searchSource={searchSource}
        value={null}
        onChange={(branch) => {
          if (branch?.id) select(branch.id);
        }}
        enabled={enabled}
        disabled={!enabled}
        label={t("dashboard.config.beneath")}
        placeholder={t("dashboard.config.beneathPlaceholder")}
        helperText={refine ? t("dashboard.config.beneathRefine") : undefined}
        size="small"
        fullWidth
      />
      {error && (
        <Alert severity="error" variant="outlined" sx={{ mt: 1, py: 0 }}>
          {t("errors.generic")}
        </Alert>
      )}
    </>
  );
}
