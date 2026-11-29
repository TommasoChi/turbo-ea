/**
 * The totals strip of the Budget & Costs tab and of the printable report:
 * budget, cost, variance, invoicing, and the earned-value estimate (CPI, EAC,
 * variance at completion). Built on the shared `MetricCard`; on screen the
 * Total Budget tile opens the CapEx / OpEx split and each earned-value tile
 * carries an (i) with its formula, in `print` neither exists.
 */
import { useState, type ReactNode } from "react";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import IconButton from "@mui/material/IconButton";
import Popover from "@mui/material/Popover";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import MetricCard from "@/features/reports/MetricCard";
import { useCurrency } from "@/hooks/useCurrency";
import DerivedValue from "./DerivedValue";
import type { FinancialTotals } from "./derivedFinancials";
import { earnedValue } from "./earnedValue";
import { compactAmount } from "./ppmPortfolioFormat";
import { cpiTone, costSummary, varianceTone, type CostSummary, type Tone } from "./costSummary";
import { usePpmFinancialAmount } from "./usePpmFinancials";

interface Props {
  totals: FinancialTotals;
  /** The invoiced total; null when the cost data did not load. */
  invoiced: number | null;
  /** From GET /completion; undefined while it loads. */
  completion: { completion: number; wbs_count: number } | null | undefined;
  descendantCount: number;
  print?: boolean;
}

type EvKind = "cpi" | "eac" | "vac";

const ROW_SX = { display: "flex", gap: 2, flexWrap: "wrap", mb: 2 } as const;

export function CapexOpexTable({ summary }: { summary: CostSummary }) {
  const { t } = useTranslation("ppm");
  const amount = usePpmFinancialAmount();
  const rows = [
    { key: "capex", label: t("capex"), figure: summary.capex },
    { key: "opex", label: t("opex"), figure: summary.opex },
    { key: "total", label: t("total"), figure: summary.total },
  ];
  return (
    <Table size="small">
      <TableHead>
        <TableRow>
          <TableCell>{t("category")}</TableCell>
          <TableCell align="right">{t("totalBudget")}</TableCell>
          <TableCell align="right">{t("totalActual")}</TableCell>
          <TableCell align="right">{t("variance")}</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map(({ key, label, figure }) => (
          <TableRow key={key}>
            <TableCell>{label}</TableCell>
            <TableCell align="right">{amount(figure.budget)}</TableCell>
            <TableCell align="right">{amount(figure.cost)}</TableCell>
            <TableCell align="right">{amount(figure.variance)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default function PpmCostSummary({
  totals,
  invoiced,
  completion,
  descendantCount,
  print = false,
}: Props) {
  const { t, i18n } = useTranslation("ppm");
  const theme = useTheme();
  const { fmt, currency } = useCurrency();
  const exact = usePpmFinancialAmount();
  const [popover, setPopover] = useState<{ el: HTMLElement; kind: "budget" | EvKind } | null>(null);

  const summary = costSummary(totals, invoiced ?? 0);
  const compact = (n: number) => compactAmount(n, currency, fmt.format);
  const percent = new Intl.NumberFormat(i18n.language, { style: "percent", maximumFractionDigits: 1 });
  const pct = (value: number) => percent.format(value / 100);

  const ev = earnedValue({
    completion: completion && completion.wbs_count > 0 ? completion.completion : null,
    budget: totals.budget.total,
    cost: totals.actual.total,
  });

  const toneColor = (tone: Tone) => (tone === "default" ? undefined : theme.palette[tone].main);

  const figure = (amount: ReactNode, tone: Tone, note?: string, info?: ReactNode) => (
    <Box component="span" sx={{ color: toneColor(tone) }}>
      {amount}
      {note && (
        <Typography component="span" variant="body2" sx={{ ml: 1, fontWeight: 400 }}>
          {note}
        </Typography>
      )}
      {info}
    </Box>
  );

  const infoButton = (kind: EvKind, name: string) =>
    print ? undefined : (
      <IconButton
        size="small"
        aria-label={name}
        aria-haspopup="dialog"
        onClick={(e) => setPopover({ el: e.currentTarget, kind })}
        sx={{ ml: 0.5, verticalAlign: "baseline" }}
      >
        <MaterialSymbol icon="info" size={16} />
      </IconButton>
    );

  const derivedBudget = totals.budget.derived
    ? t("derivedBudgetTooltip", { count: descendantCount })
    : undefined;
  const derivedActual = totals.actual.derived
    ? t("derivedActualTooltip", { count: descendantCount })
    : undefined;

  const varianceTone_ = varianceTone(summary.total.variance);
  const budgetTile = (
    <MetricCard
      label={t("totalBudget")}
      icon="savings"
      value={figure(
        <DerivedValue tip={derivedBudget}>{compact(summary.budget.total)}</DerivedValue>,
        "default",
      )}
    />
  );

  const notAvailable = t("notAvailable");
  const na = (n: number | null, show: (v: number) => string) => (n == null ? notAvailable : show(n));
  const cpiT = cpiTone(ev.cpi);
  const vacT = varianceTone(ev.vac);

  const example =
    ev.ev == null || ev.cpi == null
      ? t("evNoExample")
      : t("evExample", {
          ev: exact(ev.ev),
          completion: pct(completion?.completion ?? 0),
          budget: exact(totals.budget.total),
          cpi: ev.cpi.toFixed(2),
          eac: ev.eac == null ? notAvailable : exact(ev.eac),
        });
  const help: Record<EvKind, string> = {
    cpi: t("cpiHelp", { example }),
    eac: t("eacHelp", { example }),
    vac: t("vacHelp", { example }),
  };
  const evName: Record<EvKind, string> = { cpi: t("cpi"), eac: t("eac"), vac: t("vac") };

  const evTile = (kind: EvKind, icon: string, text: string, tone: Tone) => (
    <MetricCard
      label={evName[kind]}
      icon={icon}
      color={toneColor(tone)}
      iconColor={toneColor(tone)}
      value={figure(text, tone, undefined, infoButton(kind, evName[kind]))}
    />
  );

  const invoicedText = (n: number) => (invoiced == null ? "—" : compact(n));
  const invoicedNote = (value: number | null) =>
    invoiced == null || value == null ? undefined : t("ofTotalCost", { pct: pct(value) });

  const rowProps = print ? { className: "ppm-report-tiles", "data-export-row": true } : {};

  return (
    <Box>
      <Box sx={ROW_SX} {...rowProps}>
        {print ? (
          budgetTile
        ) : (
          <ButtonBase
            aria-haspopup="dialog"
            aria-expanded={popover?.kind === "budget"}
            onClick={(e) => setPopover({ el: e.currentTarget, kind: "budget" })}
            sx={{
              flex: "1 1 150px",
              display: "flex",
              textAlign: "start",
              borderRadius: 1,
              "& > .MuiPaper-root": { flex: 1 },
            }}
          >
            {budgetTile}
          </ButtonBase>
        )}
        <MetricCard
          label={t("totalActual")}
          icon="payments"
          value={figure(
            <DerivedValue tip={derivedActual}>{compact(summary.cost.total)}</DerivedValue>,
            "default",
          )}
        />
        <MetricCard
          label={t("variance")}
          icon="balance"
          color={toneColor(varianceTone_)}
          iconColor={toneColor(varianceTone_)}
          subtitle={print ? undefined : t("varianceSubtitle")}
          value={figure(
            compact(summary.total.variance),
            varianceTone_,
            summary.total.pct == null ? undefined : t("ofBudget", { pct: pct(summary.total.pct) }),
          )}
        />
        <MetricCard
          label={t("totalInvoiced")}
          icon="receipt_long"
          value={figure(invoicedText(summary.invoiced), "default", invoicedNote(summary.invoicedPct))}
        />
        <MetricCard
          label={t("remainingToInvoice")}
          icon="pending_actions"
          value={figure(invoicedText(summary.remaining), "default", invoicedNote(summary.remainingPct))}
        />
      </Box>

      <Typography variant="subtitle2" sx={{ mb: 1 }}>
        {t("earnedValueTitle")}
      </Typography>
      <Box sx={ROW_SX} {...rowProps}>
        {evTile("cpi", "speed", na(ev.cpi, (v) => v.toFixed(2)), cpiT)}
        {evTile("eac", "trending_up", na(ev.eac, compact), "default")}
        {evTile("vac", "difference", na(ev.vac, compact), vacT)}
      </Box>

      {print && (
        <Box data-export-row sx={{ mb: 2 }}>
          <CapexOpexTable summary={summary} />
        </Box>
      )}

      <Popover
        open={popover != null}
        anchorEl={popover?.el}
        onClose={() => setPopover(null)}
        slotProps={{
          paper: {
            role: "dialog",
            "aria-label": popover?.kind === "budget" ? t("capexOpexTitle") : t("earnedValueTitle"),
            sx: { p: 2, maxWidth: 420 },
          },
        }}
      >
        {popover?.kind === "budget" && <CapexOpexTable summary={summary} />}
        {popover != null && popover.kind !== "budget" && (
          <>
            <Typography variant="body2" sx={{ mb: 1 }}>
              {help[popover.kind]}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {t("evNotFiscalYear")}
            </Typography>
          </>
        )}
      </Popover>
    </Box>
  );
}
