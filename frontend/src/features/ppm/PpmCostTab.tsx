import { useMemo } from "react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import type { PpmBudgetLine, PpmCostLine, PpmRollupOut } from "@/types";
import { financialTotals } from "./derivedFinancials";
import { invoicedTotal } from "./costSummary";
import PpmCostSummary from "./PpmCostSummary";
import PpmFinanceTree from "./PpmFinanceTree";
import ProviderCostCharts from "./ProviderCostCharts";
import { buildProviderCostModel, providerCostRows } from "./providerCostModel";
import { usePpmCompletion, usePpmFinancials } from "./usePpmFinancials";

interface Props {
  initiativeId: string;
  costLines: PpmCostLine[];
  rollup: PpmRollupOut | null;
  onRefresh: () => void;
  /** ppm.manage and the right to edit this initiative's costs. */
  canEdit: boolean;
}

export default function PpmCostTab({ initiativeId, rollup, onRefresh, canEdit }: Props) {
  const financials = usePpmFinancials(initiativeId);
  const completion = usePpmCompletion(initiativeId);
  const data = financials.data;
  const budgetLines: PpmBudgetLine[] = (data?.budget_lines ?? []).map((row) => ({
    id: row.id, initiative_id: initiativeId, fiscal_year: row.fiscal_year,
    category: row.category, description: row.description, amount: Number(row.amount),
    created_at: "", updated_at: "",
  }));
  const costLines: PpmCostLine[] = (data?.cost_items ?? []).map((row) => ({
    id: row.id, initiative_id: initiativeId, description: row.description, category: row.category,
    planned: Number(row.planned), actual: Number(row.actual), date: row.date,
    created_at: "", updated_at: "",
  }));
  const totals = financialTotals(budgetLines, costLines, rollup);
  const changed = () => { financials.refetch(); onRefresh(); };
  const descendantCount = rollup?.descendant_count ?? 0;
  const derived = totals.actual.derived;
  const providerModel = useMemo(
    () => (data ? buildProviderCostModel(providerCostRows(data, rollup, derived)) : null),
    [data, rollup, derived],
  );

  return <Box>
    {financials.error && <Alert severity="error">{financials.error.message}</Alert>}
    {financials.loading && <CircularProgress />}
    {data && providerModel && <>
      <PpmCostSummary totals={totals} invoiced={invoicedTotal(data, rollup, totals.actual.derived)}
        completion={completion.data} descendantCount={descendantCount} />
      <ProviderCostCharts
        model={providerModel}
        budget={totals.budget.total}
        providerSourceConfigured={!!data.field_definitions.budget?.provider_field_key} />
    </>}
    <PpmFinanceTree key={initiativeId} data={data} rollup={rollup}
      readOnly={!canEdit} onChanged={changed} />
  </Box>;
}
