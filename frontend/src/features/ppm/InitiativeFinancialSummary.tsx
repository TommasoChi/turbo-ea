import { useTheme } from "@mui/material/styles";
import { useTranslation } from "react-i18next";
import { useCurrency } from "@/hooks/useCurrency";
import { BudgetBar } from "./ppmVisuals";
import { usePpmFinancials } from "./usePpmFinancials";

/** The Initiative card's Cost group: one Total budget vs cost bar. */
export default function InitiativeFinancialSummary({
  initiativeId,
  revision,
  erp,
}: {
  initiativeId: string;
  revision: number;
  /** The Initiative's `costErp`: the sum of its cost lines' ERP values. */
  erp?: number | null;
}) {
  const { t } = useTranslation("ppm");
  const theme = useTheme();
  const { currency } = useCurrency();
  const { data } = usePpmFinancials(initiativeId, revision);
  const comparison = data?.card_comparison;
  if (!comparison) return null;
  const budget = Number(comparison.budget.total);
  return (
    <>
      <BudgetBar
        label={t("budgetBarTotal")}
        budget={budget}
        actual={Number(comparison.actual.total)}
        currency={currency}
        barColor={theme.palette.primary.main}
        overColor={theme.palette.error.dark}
        derivedBudget={comparison.budget.derived}
        derivedActual={comparison.actual.derived}
      />
      <BudgetBar
        label={t("erp")}
        budget={budget}
        actual={erp ?? 0}
        currency={currency}
        barColor={theme.palette.primary.main}
        overColor={theme.palette.error.dark}
        derivedBudget={comparison.budget.derived}
        derivedActual={false}
      />
    </>
  );
}
