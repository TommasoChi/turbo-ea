import { useMemo, useState } from "react";
import { useTheme } from "@mui/material/styles";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import Popover from "@mui/material/Popover";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import MetricCard from "@/features/reports/MetricCard";
import { useCurrency } from "@/hooks/useCurrency";
import type { BuildCostInitiative, BuildCostTotals } from "@/types";
import { CAPTURE_IGNORE_ATTR } from "@/lib/captureIgnore";
import { cpiTone, toneColor, varianceTone, type Tone } from "./costSummary";
import { combineEarnedValue } from "./earnedValue";

type EvKind = "cpi" | "eac" | "vac";

interface Props {
  totals: BuildCostTotals;
  /** Every in-scope initiative, whatever the year: earned value uses lifetime totals. */
  initiatives: BuildCostInitiative[];
}

export default function BuildCostTiles({ totals, initiatives }: Props) {
  const { t, i18n } = useTranslation("ppm");
  const { fmtShort } = useCurrency();
  const theme = useTheme();
  const [info, setInfo] = useState<{ el: HTMLElement; kind: EvKind } | null>(null);
  // An initiative whose lines the Provider filter all narrowed away has nothing to count or to leave out.
  const ev = useMemo(
    () =>
      combineEarnedValue(
        initiatives
          .filter((i) => i.lifetime_budget !== 0 || i.lifetime_cost !== 0)
          .map((i) => ({ completion: i.completion, budget: i.lifetime_budget, cost: i.lifetime_cost })),
      ),
    [initiatives],
  );
  const decimal = new Intl.NumberFormat(i18n.language, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const na = (n: number | null, show: (v: number) => string) =>
    n === null ? t("buildCost.tiles.notAvailable") : show(n);
  const evTile = (kind: EvKind, icon: string, text: string, tone: Tone = "default") => {
    const color = toneColor(theme.palette, tone);
    return (
    <MetricCard
      label={t(`buildCost.ev.${kind}`)}
      icon={icon}
      color={color}
      iconColor={color}
      value={
        <Box component="span" sx={{ color }}>
          {text}
          <IconButton
            size="small"
            aria-label={t(`buildCost.ev.${kind}`)}
            aria-haspopup="dialog"
            aria-expanded={info?.kind === kind}
            onClick={(e) => setInfo({ el: e.currentTarget, kind })}
            {...{ [CAPTURE_IGNORE_ATTR]: "" }}
            sx={{ ml: 0.5, verticalAlign: "baseline", "@media print": { display: "none" } }}
          >
            <MaterialSymbol icon="info" size={16} />
          </IconButton>
        </Box>
      }
    />
    );
  };
  const budgetUsed =
    totals.budgetUsed === null
      ? t("buildCost.tiles.notAvailable")
      : `${Math.round(totals.budgetUsed * 100)}%`;

  return (
    <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap" }}>
      <MetricCard
        label={t("buildCost.tiles.initiatives")}
        subtitle={t("buildCost.tiles.initiativesMeaning")}
        value={totals.initiatives}
        icon="work"
      />
      <MetricCard
        label={t("buildCost.tiles.budget")}
        subtitle={t("buildCost.tiles.budgetMeaning")}
        value={fmtShort(totals.budget)}
        icon="account_balance_wallet"
      />
      <MetricCard
        label={t("buildCost.tiles.cost")}
        subtitle={t("buildCost.tiles.costMeaning")}
        value={fmtShort(totals.cost)}
        icon="payments"
      />
      <MetricCard
        label={t("buildCost.tiles.invoiced")}
        subtitle={t("buildCost.tiles.invoicedMeaning")}
        value={fmtShort(totals.invoiced)}
        icon="receipt_long"
      />
      <MetricCard
        label={t("buildCost.tiles.budgetUsed")}
        subtitle={t("buildCost.tiles.budgetUsedMeaning")}
        value={budgetUsed}
        icon="percent"
      />
      <MetricCard
        label={t("buildCost.tiles.remainingBudget")}
        subtitle={t("buildCost.tiles.remainingBudgetMeaning")}
        value={fmtShort(totals.remainingBudget)}
        icon="savings"
      />
      <MetricCard
        label={t("buildCost.tiles.remainingToInvoice")}
        subtitle={t("buildCost.tiles.remainingToInvoiceMeaning")}
        value={fmtShort(totals.remainingToInvoice)}
        icon="pending_actions"
      />
      <MetricCard
        label={t("buildCost.tiles.overBudget")}
        subtitle={t("buildCost.tiles.overBudgetMeaning")}
        value={totals.overBudget}
        icon="warning"
      />
      <Box sx={{ flexBasis: "100%", display: "flex", gap: 2, flexWrap: "wrap" }}>
        {evTile("cpi", "speed", na(ev.cpi, decimal.format), cpiTone(ev.cpi))}
        {evTile("eac", "trending_up", na(ev.eac, fmtShort))}
        {evTile("vac", "difference", na(ev.vac, fmtShort), varianceTone(ev.vac))}
      </Box>
      <Typography variant="caption" color="text.secondary" sx={{ flexBasis: "100%" }}>
        {t("buildCost.ev.lifetime")}
      </Typography>
      <Popover
        open={info !== null}
        anchorEl={info?.el}
        onClose={() => setInfo(null)}
        slotProps={{
          paper: {
            role: "dialog",
            "aria-label": t(`buildCost.ev.${info?.kind ?? "cpi"}`),
            sx: { p: 2, maxWidth: 420 },
          },
        }}
      >
        {info && (
          <>
            <Typography variant="body2" sx={{ mb: 1 }}>
              {t(`buildCost.ev.${info.kind}Help`)}
            </Typography>
            <Typography variant="body2" sx={{ mb: 1 }}>
              {t("buildCost.ev.example")}
            </Typography>
            {ev.excluded > 0 && (
              <Typography variant="body2" sx={{ mb: 1 }}>
                {t("buildCost.ev.excluded", { count: ev.excluded })}
              </Typography>
            )}
            <Typography variant="caption" color="text.secondary">
              {t("buildCost.ev.ownLines")}
            </Typography>
          </>
        )}
      </Popover>
    </Box>
  );
}
