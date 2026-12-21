import { useEffect, useState, useMemo } from "react";
import { useNavigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import LinkifiedText from "@/components/LinkifiedText";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Card from "@mui/material/Card";
import Alert from "@mui/material/Alert";
import CircularProgress from "@mui/material/CircularProgress";
import LinearProgress from "@mui/material/LinearProgress";
import Checkbox from "@mui/material/Checkbox";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Tabs from "@mui/material/Tabs";
import Tab from "@mui/material/Tab";
import Dialog from "@mui/material/Dialog";
import DialogTitle from "@mui/material/DialogTitle";
import DialogContent from "@mui/material/DialogContent";
import DialogActions from "@mui/material/DialogActions";
import { useTheme } from "@mui/material/styles";
import MaterialSymbol from "@/components/MaterialSymbol";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useSurveyFieldLabel } from "@/lib/surveyFieldLabel";
import DeleteSurveyDialog from "@/features/admin/DeleteSurveyDialog";
import { useDateFormat } from "@/hooks/useDateFormat";
import { api } from "@/api/client";
import { usePageSubject } from "@/hooks/usePageTitle";
import type {
  CostItemType,
  Survey,
  SurveyApplyResult,
  SurveyCostOp,
  SurveyField,
  SurveyLicenseOp,
  SurveyResponseDetail,
} from "@/types";
import { getPhaseLabels } from "@/lib/lifecyclePhases";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useCurrency } from "@/hooks/useCurrency";
import { useLicenseCatalogue } from "@/hooks/useLicenseCatalogue";
import { useFieldLabel } from "@/hooks/useResolveLabel";
import { pairLabel } from "@/lib/licenses";
import { describeCostOp, describeLicenseOp } from "@/features/admin/surveyYearlyOps";
import { brand, RAG_COLORS } from "@/theme/tokens";

/** True when a value is a list of related-card references ({id, name}). */
function isRelationRefList(val: unknown): val is { id: string; name: string }[] {
  return (
    Array.isArray(val) &&
    val.every((v) => v !== null && typeof v === "object" && "id" in (v as object))
  );
}

/** Resolve a value to its display label using field options when available. */
function formatValue(
  val: unknown,
  field?: SurveyField,
  boolLabels?: { yes: string; no: string },
  formatDate?: (iso: string) => string,
): string {
  if (field?.kind === "stakeholder") {
    if (!Array.isArray(val) || val.length === 0) return "—";
    return val
      .map((p) =>
        p && typeof p === "object" ? String((p as { display_name?: string }).display_name ?? "") : String(p),
      )
      .join(", ");
  }
  if (field?.kind === "lifecycle") {
    if (typeof val !== "string" || !val) return "—";
    return formatDate ? formatDate(val) : val;
  }
  if (field?.kind === "relation" || isRelationRefList(val)) {
    if (!isRelationRefList(val) || val.length === 0) return "—";
    return val.map((r) => r.name).join(", ");
  }
  if (val === null || val === undefined || val === "") return "—";
  if (typeof val === "boolean") return val ? (boolLabels?.yes ?? "Yes") : (boolLabels?.no ?? "No");

  const opts = field?.options;
  if (opts && opts.length > 0) {
    if (Array.isArray(val)) {
      return val
        .map((v) => opts.find((o) => o.key === v)?.label ?? String(v))
        .join(", ");
    }
    const match = opts.find((o) => o.key === val);
    if (match) return match.label;
  }

  if (Array.isArray(val)) return val.join(", ");
  return String(val);
}

type SurveyAnswer = SurveyResponseDetail["responses"][string];

/** The two cost / license answers are proposals: `{ ops }`, or withheld from this reader. */
const isYearlyKind = (field?: SurveyField) => field?.kind === "cost_items" || field?.kind === "licenses";

const yearlyOps = <T,>(val: unknown): T[] =>
  val && typeof val === "object" && Array.isArray((val as { ops?: unknown }).ops)
    ? (val as { ops: T[] }).ops
    : [];

/** An answer the admin would apply: not a plain confirmation, and carrying a value (or hidden from this reader). */
const isChangedAnswer = (r: SurveyAnswer) =>
  !r.confirmed && ((r.new_value !== null && r.new_value !== undefined) || !!r.withheld);

export default function SurveyResults() {
  const { t, i18n } = useTranslation(["admin", "common"]);
  const theme = useTheme();
  const { types } = useMetamodel();
  const surveyFieldLabel = useSurveyFieldLabel();
  const boolLabels = { yes: t("surveyResults.boolTrue"), no: t("surveyResults.boolFalse") };
  const fieldLabel = useFieldLabel();
  const { fmt } = useCurrency();

  const [survey, setSurvey] = useState<Survey | null>(null);
  const asksCosts = !!survey?.fields?.some((f) => f.kind === "cost_items");
  const asksLicenses = !!survey?.fields?.some((f) => f.kind === "licenses");
  const { data: costCatalogue } = useApiQuery<CostItemType[]>(
    asksCosts ? "/metamodel/cost-item-types" : null,
  );
  const { metrics: licenseMetrics } = useLicenseCatalogue(asksLicenses);
  const costLabelOf = (key: string) => {
    const item = (costCatalogue ?? []).find((c) => c.key === key);
    return item ? fieldLabel(item) : key;
  };
  const licenseLabelOf = (metric: string, key: string) => {
    const m = licenseMetrics.find((x) => x.key === metric);
    const ty = m?.types.find((x) => x.key === key);
    return m && ty ? pairLabel(m, ty, i18n.language) : `${metric}:${key}`;
  };

  // One line per operation of a proposal; a proposal the reader may not see is one hidden line.
  const renderYearly = (field: SurveyField, answer: SurveyAnswer) => {
    const lines = answer.withheld
      ? [t("surveyResults.yearly.hidden")]
      : field.kind === "cost_items"
        ? yearlyOps<SurveyCostOp>(answer.new_value).map((op) =>
            describeCostOp(op, {
              t,
              labelOf: costLabelOf,
              fmt: (n) => fmt.format(n),
              fmtDate: formatDate,
            }),
          )
        : yearlyOps<SurveyLicenseOp>(answer.new_value).map((op) =>
            describeLicenseOp(op, {
              t,
              labelOf: licenseLabelOf,
              fmtNumber: (n) => new Intl.NumberFormat(i18n.language).format(n),
            }),
          );
    if (lines.length === 0) return <Typography variant="body2">—</Typography>;
    // The hidden line is not a change: muted italic, never the change colour.
    const hiddenSx = { color: "text.secondary", fontStyle: "italic" } as const;
    return (
      <Box>
        {lines.map((l, i) => (
          <Typography
            key={`${i}:${l}`}
            variant="body2"
            data-testid={answer.withheld ? "survey-yearly-hidden" : "survey-yearly-line"}
            sx={answer.withheld ? hiddenSx : { color: "info.main" }}
          >
            {l}
          </Typography>
        ))}
      </Box>
    );
  };

  // Relation values render as colour-coded pills (by the related card type's
  // metamodel colour); everything else falls back to the text formatter.
  const renderCellValue = (val: unknown, field: SurveyField, emphasize: boolean) => {
    if (field?.kind === "relation") {
      if (!isRelationRefList(val) || val.length === 0)
        return <Typography variant="body2">—</Typography>;
      const bg = types.find((ct) => ct.key === field.related_type_key)?.color || theme.palette.grey[500];
      const fg = theme.palette.getContrastText(bg);
      return (
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5 }}>
          {val.map((r) => (
            <Chip key={r.id} label={r.name} size="small" sx={{ bgcolor: bg, color: fg }} />
          ))}
        </Box>
      );
    }
    return (
      <Typography
        variant="body2"
        component="span"
        sx={emphasize ? { color: "info.main", fontWeight: 600 } : undefined}
      >
        {formatValue(val, field, boolLabels, formatDate)}
      </Typography>
    );
  };
  const { formatDate } = useDateFormat();
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  usePageSubject(survey?.name);
  const [responses, setResponses] = useState<SurveyResponseDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [warning, setWarning] = useState<string[]>([]);
  const [tab, setTab] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [applying, setApplying] = useState(false);
  const [closing, setClosing] = useState(false);
  const [detailResp, setDetailResp] = useState<SurveyResponseDetail | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const fetchData = async () => {
    if (!id) return;
    setLoading(true);
    try {
      const [s, r] = await Promise.all([
        api.get<Survey>(`/surveys/${id}`),
        api.get<SurveyResponseDetail[]>(`/surveys/${id}/responses`),
      ]);
      setSurvey(s);
      setResponses(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common:errors.generic"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const filtered = useMemo(() => {
    if (tab === 0) return responses;
    if (tab === 1) return responses.filter((r) => r.status === "completed");
    if (tab === 2) return responses.filter((r) => r.status === "pending");
    return responses.filter((r) => r.applied);
  }, [responses, tab]);

  const completedCount = responses.filter((r) => r.status === "completed").length;
  const pendingCount = responses.filter((r) => r.status === "pending").length;
  const appliedCount = responses.filter((r) => r.applied).length;
  const pct = responses.length > 0 ? Math.round((completedCount / responses.length) * 100) : 0;

  const toggleSelect = (rid: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(rid)) next.delete(rid);
      else next.add(rid);
      return next;
    });
  };

  const toggleAll = () => {
    const applicable = filtered.filter((r) => r.status === "completed" && !r.applied);
    if (selected.size === applicable.length && applicable.length > 0) {
      setSelected(new Set());
    } else {
      setSelected(new Set(applicable.map((r) => r.id)));
    }
  };

  // What the apply left out: lifecycle answers an installed extension sets
  // automatically, and cost / license proposals on cards the admin may not
  // edit. The rest of each response was applied, so these are warnings beside
  // a success, never errors.
  const skippedWarning = (result: SurveyApplyResult): string[] => {
    const out: string[] = [];
    const skipped = (result.skipped ?? []).filter((s) => s.phases.length > 0);
    if (skipped.length > 0) {
      const phaseLabels = getPhaseLabels(t);
      const count = skipped.reduce((n, s) => n + s.phases.length, 0);
      const items = skipped
        .map((s) => {
          const name = responses.find((r) => r.id === s.response_id)?.card_name ?? s.card_id;
          return `${name}: ${s.phases.map((p) => phaseLabels[p] ?? p).join(", ")}`;
        })
        .join("; ");
      out.push(t("surveyResults.lifecycleSkipped", { count, items }));
    }
    const fieldCount = new Set(
      (result.skipped ?? []).filter((s) => s.fields.length > 0).map((s) => s.card_id),
    ).size;
    if (fieldCount > 0) out.push(t("surveyResults.fieldsSkipped", { count: fieldCount }));
    return out;
  };

  const handleApply = async () => {
    if (selected.size === 0 || !id) return;
    setApplying(true);
    setError("");
    setWarning([]);
    try {
      const result = await api.post<SurveyApplyResult>(
        `/surveys/${id}/apply`,
        { response_ids: Array.from(selected) },
      );
      setWarning(skippedWarning(result));
      if (result.errors.length > 0) {
        setError(t("surveyResults.applyPartial", { applied: result.applied, errorCount: result.errors.length, errors: result.errors.map((e) => e.error).join(", ") }));
      }
      setSelected(new Set());
      await fetchData();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common:errors.generic"));
    } finally {
      setApplying(false);
    }
  };

  const handleClose = async () => {
    if (!id) return;
    setClosing(true);
    try {
      const s = await api.post<Survey>(`/surveys/${id}/close`, {});
      setSurvey(s);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common:errors.generic"));
    } finally {
      setClosing(false);
    }
  };

  // Check if a response has any changes (not just confirmations)
  const hasChanges = (resp: SurveyResponseDetail) => {
    return Object.values(resp.responses).some(isChangedAnswer);
  };

  if (loading) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (!survey) {
    // The fetch's own message when it failed; "not found" only for an empty answer.
    return <Alert severity="error">{error || t("surveyResults.notFound")}</Alert>;
  }

  return (
    <Box>
      {/* Header */}
      <Box sx={{ display: "flex", alignItems: "center", mb: 2, gap: 1 }}>
        <Tooltip title={t("surveyResults.backToSurveys")}>
          <IconButton onClick={() => navigate("/admin/surveys")}>
            <MaterialSymbol icon="arrow_back" size={22} />
          </IconButton>
        </Tooltip>
        <MaterialSymbol icon="assignment" size={28} color={brand.primary} />
        <Typography variant="h5" sx={{ fontWeight: 700, flex: 1 }}>
          {survey.name}
        </Typography>
        <Chip
          label={t(`surveysAdmin.status.${survey.status}`, { defaultValue: survey.status })}
          size="small"
          color={survey.status === "active" ? "info" : survey.status === "closed" ? "success" : "default"}
        />
        {survey.status === "active" && (
          <Button
            variant="outlined"
            color="warning"
            size="small"
            onClick={handleClose}
            disabled={closing}
            sx={{ textTransform: "none" }}
          >
            {closing ? t("surveyResults.closing") : t("surveyResults.closeSurvey")}
          </Button>
        )}
        <Button
          variant="outlined"
          color="error"
          size="small"
          onClick={() => setConfirmDelete(true)}
          startIcon={<MaterialSymbol icon="delete" size={18} />}
          sx={{ textTransform: "none" }}
        >
          {t("common:actions.delete")}
        </Button>
      </Box>

      <DeleteSurveyDialog
        survey={confirmDelete ? survey : null}
        onClose={() => setConfirmDelete(false)}
        onDeleted={() => navigate("/admin/surveys")}
      />

      {survey.description && (
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          <LinkifiedText text={survey.description} />
        </Typography>
      )}

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError("")}>
          {error}
        </Alert>
      )}

      {warning.length > 0 && (
        <Alert
          severity="warning"
          sx={{ mb: 2 }}
          onClose={() => setWarning([])}
          data-testid="survey-apply-skipped"
        >
          {warning.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </Alert>
      )}

      {/* Stats */}
      <Box sx={{ display: "flex", gap: 2, mb: 3 }}>
        <Card variant="outlined" sx={{ p: 2, flex: 1, textAlign: "center" }}>
          <Typography variant="h4" sx={{ fontWeight: 700 }}>
            {responses.length}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {t("surveyResults.stats.totalTargets")}
          </Typography>
        </Card>
        <Card variant="outlined" sx={{ p: 2, flex: 1, textAlign: "center" }}>
          <Typography variant="h4" sx={{ fontWeight: 700, color: "success.main" }}>
            {completedCount}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {t("surveyResults.stats.responded")}
          </Typography>
        </Card>
        <Card variant="outlined" sx={{ p: 2, flex: 1, textAlign: "center" }}>
          <Typography variant="h4" sx={{ fontWeight: 700, color: "warning.main" }}>
            {pendingCount}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {t("surveyResults.stats.pending")}
          </Typography>
        </Card>
        <Card variant="outlined" sx={{ p: 2, flex: 1, textAlign: "center" }}>
          <Typography variant="h4" sx={{ fontWeight: 700, color: "info.main" }}>
            {appliedCount}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {t("surveyResults.stats.applied")}
          </Typography>
        </Card>
      </Box>

      <LinearProgress variant="determinate" value={pct} sx={{ height: 8, borderRadius: 4, mb: 3 }} />

      {/* Tabs */}
      <Box sx={{ display: "flex", alignItems: "center", mb: 2 }}>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ flex: 1 }}>
          <Tab label={t("surveyResults.tabs.all", { count: responses.length })} />
          <Tab label={t("surveyResults.tabs.completed", { count: completedCount })} />
          <Tab label={t("surveyResults.tabs.pending", { count: pendingCount })} />
          <Tab label={t("surveyResults.tabs.applied", { count: appliedCount })} />
        </Tabs>
        {selected.size > 0 && (
          <Button
            variant="contained"
            size="small"
            onClick={handleApply}
            disabled={applying}
            startIcon={<MaterialSymbol icon="check_circle" size={18} />}
            sx={{ textTransform: "none" }}
          >
            {applying ? t("surveyResults.applying") : t("surveyResults.applyResponses", { count: selected.size })}
          </Button>
        )}
      </Box>

      {/* Response table */}
      <TableContainer>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell padding="checkbox">
                <Checkbox
                  size="small"
                  indeterminate={selected.size > 0 && selected.size < filtered.filter((r) => r.status === "completed" && !r.applied).length}
                  checked={selected.size > 0 && selected.size === filtered.filter((r) => r.status === "completed" && !r.applied).length}
                  onChange={toggleAll}
                />
              </TableCell>
              <TableCell>{t("surveyResults.columns.card")}</TableCell>
              <TableCell>{t("surveyResults.columns.user")}</TableCell>
              <TableCell>{t("surveyResults.columns.status")}</TableCell>
              <TableCell>{t("surveyResults.columns.changes")}</TableCell>
              <TableCell>{t("surveyResults.columns.applied")}</TableCell>
              <TableCell>{t("surveyResults.columns.responded")}</TableCell>
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {filtered.map((r) => {
              const canSelect = r.status === "completed" && !r.applied;
              return (
                <TableRow key={r.id} hover>
                  <TableCell padding="checkbox">
                    <Checkbox
                      size="small"
                      disabled={!canSelect}
                      checked={selected.has(r.id)}
                      onChange={() => toggleSelect(r.id)}
                    />
                  </TableCell>
                  <TableCell>
                    <Typography
                      variant="body2"
                      sx={{ cursor: "pointer", color: "primary.main", "&:hover": { textDecoration: "underline" } }}
                      onClick={() => navigate(`/cards/${r.card_id}`)}
                    >
                      {r.card_name || r.card_id}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    <Typography variant="body2">{r.user_display_name}</Typography>
                    <Typography variant="caption" color="text.secondary">{r.user_email}</Typography>
                  </TableCell>
                  <TableCell>
                    <Chip
                      label={r.status === "completed" ? t("common:status.completed") : t("common:status.pending")}
                      size="small"
                      color={r.status === "completed" ? "success" : "warning"}
                    />
                  </TableCell>
                  <TableCell>
                    {r.status === "completed" && (
                      hasChanges(r) ? (
                        <Chip label={t("surveyResults.hasChanges")} size="small" color="info" variant="outlined" />
                      ) : (
                        <Chip label={t("surveyResults.allConfirmed")} size="small" variant="outlined" />
                      )
                    )}
                  </TableCell>
                  <TableCell>
                    {r.applied && <MaterialSymbol icon="check_circle" size={18} color={RAG_COLORS.green} />}
                  </TableCell>
                  <TableCell>
                    {r.responded_at && (
                      <Typography variant="caption" color="text.secondary">
                        {formatDate(r.responded_at)}
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>
                    {r.status === "completed" && (
                      <Tooltip title={t("surveyResults.viewDetails")}>
                        <IconButton size="small" onClick={() => setDetailResp(r)}>
                          <MaterialSymbol icon="visibility" size={18} />
                        </IconButton>
                      </Tooltip>
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
            {filtered.length === 0 && (
              <TableRow>
                <TableCell colSpan={8} align="center" sx={{ py: 4, color: "text.secondary" }}>
                  {t("surveyResults.noResponses")}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </TableContainer>

      {/* Detail dialog */}
      <Dialog open={!!detailResp} onClose={() => setDetailResp(null)} maxWidth="md" fullWidth>
        {detailResp && (
          <>
            <DialogTitle>
              {t("surveyResults.detail.title", { card: detailResp.card_name, user: detailResp.user_display_name })}
            </DialogTitle>
            <DialogContent>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>{t("surveyResults.detail.columns.field")}</TableCell>
                    <TableCell>{t("surveyResults.detail.columns.currentValue")}</TableCell>
                    <TableCell>{t("surveyResults.detail.columns.response")}</TableCell>
                    <TableCell>{t("surveyResults.detail.columns.status")}</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(survey.fields || []).map((field) => {
                    const resp = detailResp.responses[field.key];
                    if (!resp) return null;
                    const changed = isChangedAnswer(resp);
                    const yearly = isYearlyKind(field);
                    return (
                      <TableRow key={field.key}>
                        <TableCell>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>
                            {surveyFieldLabel(field)}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          {yearly ? "—" : renderCellValue(resp.current_value, field, false)}
                        </TableCell>
                        <TableCell>
                          {yearly
                            ? renderYearly(field, resp)
                            : renderCellValue(changed ? resp.new_value : resp.current_value, field, changed)}
                        </TableCell>
                        <TableCell>
                          {resp.confirmed ? (
                            <Chip label={t("surveyResults.detail.confirmed")} size="small" color="success" variant="outlined" />
                          ) : changed ? (
                            <Chip label={t("surveyResults.detail.changed")} size="small" color="info" variant="outlined" />
                          ) : (
                            <Chip label={t("surveyResults.detail.noInput")} size="small" variant="outlined" />
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setDetailResp(null)}>{t("common:actions.close")}</Button>
              {detailResp.status === "completed" && !detailResp.applied && hasChanges(detailResp) && (
                <Button
                  variant="contained"
                  onClick={async () => {
                    setApplying(true);
                    setError("");
                    setWarning([]);
                    try {
                      // A refused answer comes back as a 200 with an `errors`
                      // row, not as a failed request: keep the dialog open and
                      // say why, or the admin reads a silent no-op as applied.
                      const result = await api.post<SurveyApplyResult>(
                        `/surveys/${id}/apply`,
                        { response_ids: [detailResp.id] },
                      );
                      setWarning(skippedWarning(result));
                      if (result.errors.length > 0) {
                        setError(result.errors.map((e) => e.error).join(", "));
                        return;
                      }
                      setDetailResp(null);
                      await fetchData();
                    } catch (e) {
                      setError(e instanceof Error ? e.message : t("common:errors.generic"));
                    } finally {
                      setApplying(false);
                    }
                  }}
                  disabled={applying}
                >
                  {t("surveyResults.detail.applyChanges")}
                </Button>
              )}
            </DialogActions>
          </>
        )}
      </Dialog>
    </Box>
  );
}
