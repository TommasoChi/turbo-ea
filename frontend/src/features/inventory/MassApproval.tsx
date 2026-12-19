import { useId, useState } from "react";
import {
  Box,
  Button,
  Checkbox,
  Chip,
  DialogActions,
  DialogContent,
  FormControl,
  InputLabel,
  LinearProgress,
  Link,
  MenuItem,
  Select,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { useTranslation } from "react-i18next";
import { api } from "@/api/client";
import MaterialSymbol from "@/components/MaterialSymbol";
import { PercentBar } from "@/components/PercentBar";
import { useApprovalReasons } from "@/features/cards/approvalReasons";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import {
  hasBlockers,
  isAccessDenied,
  normaliseBlockers,
  approvalErrorBlock,
} from "@/lib/approvalBlock";
import type { ApprovalAction, ApprovalBlockers, ApprovalReadiness, Card } from "@/types";

const statuses = { reset: "draft", approve: "approved", reject: "rejected" } as const;

type Outcome =
  | "eligible"
  | "denied"
  | "blocked"
  | "unavailable"
  | "checkFailed"
  | "revoked"
  | "failed"
  | "success"
  | "excluded";
type Row = { card: Card; outcome: Outcome; blockers?: ApprovalBlockers };

// Limit concurrent requests on a select-all, keeping results in grid order.
async function processRows<T>(
  items: T[],
  run: (item: T) => Promise<Row>,
  signal?: AbortSignal,
): Promise<Row[]> {
  const rows: Row[] = [];
  for (let i = 0; i < items.length && !signal?.aborted; i += 8) {
    rows.push(...(await Promise.all(items.slice(i, i + 8).map(run))));
  }
  return rows;
}

async function preview(
  card: Card,
  action: ApprovalAction,
  signal: AbortSignal,
  unavailable: Set<string>,
): Promise<Row> {
  if (unavailable.has(card.id)) return { card, outcome: "unavailable" };
  if (!card.approval_actions?.includes(action)) return { card, outcome: "denied" };
  if (action !== "approve") return { card, outcome: "eligible" };
  try {
    const result = await api.get<ApprovalReadiness>(`/cards/${card.id}/approval-readiness`, {
      signal,
    });
    if (result.can_approve === true) return { card, outcome: "eligible" };
    if (result.can_approve === false) {
      return { card, outcome: "blocked", blockers: normaliseBlockers(result.blockers) };
    }
  } catch (error) {
    if (isAccessDenied(error)) return { card, outcome: "unavailable" };
  }
  return { card, outcome: "checkFailed" };
}

async function commit(row: Row, action: ApprovalAction): Promise<Row> {
  const { card } = row;
  if (row.outcome !== "eligible") return row;
  try {
    await api.post(`/cards/${card.id}/approval-status?action=${action}`);
    return { card, outcome: "success" };
  } catch (error) {
    return refused(card, error);
  }
}

function refused(card: Card, error: unknown): Row {
  if (isAccessDenied(error)) {
    return { card, outcome: error.status === 403 ? "revoked" : "unavailable" };
  }
  return { card, outcome: "failed", blockers: approvalErrorBlock(error) ?? undefined };
}

function outcomeColor(outcome: Outcome) {
  if (outcome === "eligible" || outcome === "success") return "success";
  return outcome === "excluded" ? "default" : "warning";
}

function accessLabel({ card, outcome }: Row, action: ApprovalAction) {
  if (!card.approval_actions?.includes(action) || outcome === "revoked")
    return "massApproval.restricted";
  return card.type === "Organization" && card.approval_actions.length === 1
    ? "massApproval.responsible"
    : "massApproval.allowed";
}

function ApprovalRow({
  row,
  done,
  disabled,
  toggle,
  action,
}: {
  row: Row;
  done: boolean;
  disabled: boolean;
  toggle: () => void;
  action: ApprovalAction;
}) {
  const { t } = useTranslation("inventory");
  const { card, outcome, blockers } = row;
  const reasons = useApprovalReasons(card.type);
  if (outcome === "unavailable") {
    return (
      <TableRow>
        <TableCell colSpan={4}>{t("massApproval.unavailable")}</TableCell>
      </TableRow>
    );
  }
  const label =
    outcome === "success" ? t(`common:status.${statuses[action]}`) : t(`massApproval.${outcome}`);
  return (
    <TableRow>
      <TableCell sx={{ minWidth: { xs: 220, sm: 0 } }}>
        <Box sx={{ display: "flex", alignItems: "center" }}>
          <Checkbox
            size="small"
            checked={outcome !== "excluded"}
            disabled={disabled || done}
            inputProps={{ "aria-label": card.name }}
            onChange={toggle}
          />
          <Link
            href={`/cards/${card.id}`}
            target="_blank"
            rel="noopener"
            sx={{ overflowWrap: "anywhere" }}
          >
            {card.name}
          </Link>
        </Box>
      </TableCell>
      <TableCell>{t(accessLabel(row, action))}</TableCell>
      <TableCell>
        <PercentBar value={card.data_quality} />
      </TableCell>
      <TableCell>
        {blockers && hasBlockers(blockers) ? (
          reasons(blockers).map((reason) => (
            <Typography key={reason.key} variant="body2" color="text.secondary">
              {reason.label}
            </Typography>
          ))
        ) : (
          <Chip size="small" color={outcomeColor(outcome)} label={label} />
        )}
      </TableCell>
    </TableRow>
  );
}

function selection(rows: Row[], excluded: Set<string>): Row[] {
  return rows.map((row) =>
    row.outcome !== "unavailable" && excluded.has(row.card.id)
      ? { card: row.card, outcome: "excluded" }
      : row,
  );
}

function ApprovalSummary({
  rows,
  previous,
  excluded,
  action,
  done,
}: {
  rows: Row[];
  previous: Row[];
  excluded: Set<string>;
  action: ApprovalAction;
  done: boolean;
}) {
  const { t } = useTranslation("inventory");
  const selected = rows.filter((row) => !excluded.has(row.card.id)).length;
  const eligible = rows.filter(
    (row, i) => row.outcome !== "excluded" && previous[i].outcome === "eligible",
  ).length;
  const skipped = selected - eligible;
  const success = rows.filter((row) => row.outcome === "success").length;
  const revoked = rows.filter((row) => row.outcome === "revoked").length;
  const failed = eligible - success - revoked;
  const summary = done
    ? t(`massApproval.result.${action}`, { success, skipped, revoked }) +
      (failed ? t("massApproval.failures", { failed }) : "")
    : t("massApproval.preview", { selected, eligible, skipped });
  return (
    <Typography role="status" variant="subtitle2" sx={{ my: 1 }}>
      {summary}
    </Typography>
  );
}

type Props = {
  cards: Card[];
  actions: ApprovalAction[];
  unavailable: Set<string>;
  onUnavailable: (ids: string[]) => void;
  loading: boolean;
  onLoading: (active: boolean) => void;
  onClose: () => void;
  onComplete: () => void;
};

export default function MassApproval({
  cards,
  actions,
  unavailable,
  onUnavailable,
  loading,
  onLoading,
  onClose,
  onComplete,
}: Props) {
  const actionLabelId = useId();
  const { t } = useTranslation("inventory");
  const [action, setAction] = useState<ApprovalAction | "">("");
  const [checked, setChecked] = useState<{ cards: Card[]; action: ApprovalAction; rows: Row[] }>();
  const [excluded, setExcluded] = useState(new Set<string>());
  const [result, setResult] = useState<Row[]>();

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      if (!action || result) return;
      const rows = await processRows(
        cards,
        async (card) => {
          const row = await preview(card, action, signal, unavailable);
          if (row.outcome === "unavailable" && !unavailable.has(card.id) && isCurrent()) {
            onUnavailable([card.id]);
          }
          return row;
        },
        signal,
      );
      if (isCurrent()) setChecked({ action, cards, rows });
    },
    [action, cards, result],
  );

  const ready = checked && (result || (checked.action === action && checked.cards === cards));
  const rows = result ?? selection(ready ? checked.rows : [], excluded);
  const eligible = rows.filter((row) => row.outcome === "eligible").length;

  const apply = async () => {
    if (!action || loading || result || !eligible) return;
    onLoading(true);
    const outcomes = await processRows(rows, (row) => commit(row, action));
    onUnavailable(
      outcomes
        .filter((row) => row.outcome === "unavailable" || row.outcome === "revoked")
        .map((row) => row.card.id),
    );
    setResult(outcomes);
    onLoading(false);
    onComplete();
  };

  return (
    <>
      <DialogContent>
        {!result && (
          <FormControl fullWidth size="small">
            <InputLabel id={actionLabelId}>{t("massEdit.value")}</InputLabel>
            <Select
              labelId={actionLabelId}
              value={action && actions.includes(action) ? action : ""}
              disabled={loading}
              label={t("massEdit.value")}
              onChange={(event) => {
                setChecked(undefined);
                setAction(event.target.value as ApprovalAction);
              }}
            >
              {actions.map((a) => (
                <MenuItem key={a} value={a}>
                  {t(`common:status.${statuses[a]}`)}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        )}
        {action && !ready && <LinearProgress sx={{ mt: 2 }} />}
        {ready && action && (
          <>
            <ApprovalSummary
              rows={rows}
              previous={checked.rows}
              excluded={excluded}
              action={action}
              done={!!result}
            />
            <TableContainer
              role="region"
              aria-label={t("massApproval.review")}
              tabIndex={0}
            >
              <Table
                size="small"
                aria-label={t("massApproval.review")}
                sx={{ minWidth: { xs: 600, sm: 0 } }}
              >
                <TableHead>
                  <TableRow>
                    <TableCell>{t("common:labels.cards")}</TableCell>
                    <TableCell>{t("massApproval.access")}</TableCell>
                    <TableCell>{t("columns.dataQuality")}</TableCell>
                    <TableCell>{t("massApproval.outcome")}</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {rows.map((row) => (
                    <ApprovalRow
                      key={row.card.id}
                      row={row}
                      action={action}
                      disabled={loading}
                      done={!!result}
                      toggle={() => {
                        const next = new Set(excluded);
                        if (!next.delete(row.card.id)) next.add(row.card.id);
                        setExcluded(next);
                      }}
                    />
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </>
        )}
      </DialogContent>
      <ApprovalControls
        done={!!result}
        action={action}
        loading={loading}
        onClose={onClose}
        eligible={eligible}
        apply={apply}
      />
    </>
  );
}

function ApprovalControls({
  done,
  action,
  loading,
  onClose,
  eligible,
  apply,
}: {
  done: boolean;
  action: ApprovalAction | "";
  loading: boolean;
  onClose: () => void;
  eligible: number;
  apply: () => void;
}) {
  const { t } = useTranslation("inventory");
  return (
    <DialogActions
      disableSpacing
      sx={{ flexWrap: "wrap", gap: 1, "& .MuiButton-root": { maxWidth: "100%" } }}
    >
      <Button disabled={loading} onClick={onClose}>
        {t(done ? "common:actions.close" : "common:actions.cancel")}
      </Button>
      {!done && (
        <Button
          variant="contained"
          disabled={!eligible || loading}
          onClick={apply}
          startIcon={
            <span aria-hidden="true">
              <MaterialSymbol icon={action === "approve" ? "verified" : "edit"} size={16} />
            </span>
          }
        >
          {loading
            ? t("massEdit.applying")
            : t(action === "approve" ? "massApproval.approve" : "massEdit.applyToCount", {
                count: eligible,
              })}
        </Button>
      )}
    </DialogActions>
  );
}
