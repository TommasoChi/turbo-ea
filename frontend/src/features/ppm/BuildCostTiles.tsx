import Box from "@mui/material/Box";
import { useTranslation } from "react-i18next";
import MetricCard from "@/features/reports/MetricCard";
import { useCurrency } from "@/hooks/useCurrency";
import type { BuildCostTotals } from "@/types";

export default function BuildCostTiles({ totals }: { totals: BuildCostTotals }) {
  const { t } = useTranslation("ppm");
  const { fmtShort } = useCurrency();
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
    </Box>
  );
}
