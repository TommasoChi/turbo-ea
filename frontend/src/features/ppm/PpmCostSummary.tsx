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
import {
  cpiTone,
  costSummary,
  toneColor,
  varianceTone,
  type CostSummary,
  type Tone,
} from "./costSummary";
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

function percentFormat(language: string) {
  const format = new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 1 });
  return (value: number) => format.format(value / 100);
}

export function CapexOpexTable({ summary }: { summary: CostSummary }) {
  const { t, i18n } = useTranslation("ppm");
  const { palette } = useTheme();
  const amount = usePpmFinancialAmount();
  const percent = percentFormat(i18n.language);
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
            <TableCell align="right" sx={{ color: toneColor(palette, varianceTone(figure.variance)) }}>
              {amount(figure.variance)}
              {figure.pct != null && (
                <Typography component="span" variant="body2" sx={{ ml: 1 }}>
                  {percent(figure.pct)}
                </Typography>
              )}
            </TableCell>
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
  const [popover, setPopover] = useState<{ el: HTMLElement; kind: "budget" | EvKind } | null>(null);

  const summary = costSummary(totals, invoiced ?? 0);
  const compact = (n: number) => compactAmount(n, currency, fmt.format);
  const pct = percentFormat(i18n.language);
  const decimal = new Intl.NumberFormat(i18n.language, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const oneDecimal = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 });
  const exampleAmount = new Intl.NumberFormat(i18n.language, {
    style: "currency",
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  });

  const ev = earnedValue({
    completion: completion && completion.wbs_count > 0 ? completion.completion : null,
    budget: totals.budget.total,
    cost: totals.actual.total,
  });

  const toneOf = (tone: Tone) => toneColor(theme.palette, tone);

  const figure = (amount: ReactNode, tone: Tone, note?: string, info?: ReactNode) => (
    <Box component="span" sx={{ color: toneOf(tone) }}>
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
        aria-expanded={popover?.kind === kind}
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

  const totalVarianceTone = varianceTone(summary.total.variance);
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

  const exampleValues =
    ev.ev == null || ev.cpi == null
      ? null
      : {
          ev: exampleAmount.format(ev.ev),
          completion: pct(completion?.completion ?? 0),
          budget: exampleAmount.format(totals.budget.total),
          cpi: oneDecimal.format(ev.cpi),
          eac: ev.eac == null ? notAvailable : exampleAmount.format(ev.eac),
        };
  const example = exampleValues ? t("evExample", exampleValues) : t("evNoExample");
  const vacExample = exampleValues
    ? t("vacExample", { ...exampleValues, vac: ev.vac == null ? notAvailable : exampleAmount.format(ev.vac) })
    : t("evNoExample");
  const help: Record<EvKind, string> = {
    cpi: t("cpiHelp", { example }),
    eac: t("eacHelp", { example }),
    vac: t("vacHelp", { example: vacExample }),
  };
  const evName: Record<EvKind, string> = { cpi: t("cpi"), eac: t("eac"), vac: t("vac") };

  const evTile = (kind: EvKind, icon: string, text: string, tone: Tone) => (
    <MetricCard
      label={evName[kind]}
      icon={icon}
      color={toneOf(tone)}
      iconColor={toneOf(tone)}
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
          color={toneOf(totalVarianceTone)}
          iconColor={toneOf(totalVarianceTone)}
          subtitle={print ? undefined : t("varianceSubtitle")}
          value={figure(
            compact(summary.total.variance),
            totalVarianceTone,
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

      <Typography variant="subtitle2" sx={{ mb: 1 }} data-export-heading={print || undefined}>
        {t("earnedValueTitle")}
      </Typography>
      <Box sx={ROW_SX} {...rowProps}>
        {evTile("cpi", "speed", na(ev.cpi, decimal.format), cpiTone(ev.cpi))}
        {evTile("eac", "trending_up", na(ev.eac, compact), "default")}
        {evTile("vac", "difference", na(ev.vac, compact), varianceTone(ev.vac))}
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
            "aria-label": popover?.kind === "budget" ? t("capexOpexTitle") : evName[popover?.kind ?? "cpi"],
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
