import {
  Alert,
  Box,
  Button,
  Checkbox,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import LinkifiedText from "@/components/LinkifiedText";
import { useFieldLabel, useOptionLabel, type InlineEntityLike } from "@/hooks/useResolveLabel";
import type {
  ArchimateSyncChoice,
  ArchimateSyncOperation,
  ArchimateSyncPreviewResponse,
  ArchimateSyncRelationCandidate,
} from "@/types";
import { candidatePayload, operationChoice, replaceChoice, attributeInputValue, numericAttribute } from "./review";

type Props = {
  subjectLabels?: Record<string, string>;
  relationLabels?: Record<string, string>;
  review: ArchimateSyncPreviewResponse | null;
  choices: ArchimateSyncChoice[];
  busy: boolean;
  uncertain: boolean;
  submitting?: boolean;
  canConfirm: boolean;
  error: unknown;
  onChoose: (choices: ArchimateSyncChoice[]) => void;
  onConfirm: () => void;
  onCancel: () => void;
  onRetry: () => void;
};
const same = (choice: ArchimateSyncChoice, operation: ArchimateSyncOperation) =>
  choice.subject_id === operation.subject_id && choice.action === operation.action;
const group = (operation: ArchimateSyncOperation) => {
  if (operation.action === "refresh_name" || operation.action === "detach_reference")
    return "inventory";
  if (operation.action === "remap_element" || operation.action === "remap_relationship")
    return "mapping";
  return "relations";
};
function ScalarMeaning({ value }: { value: Record<string, unknown> }) {
  const { t } = useTranslation("archimate");
  const fields: Record<string, { label: string; render: (value: unknown) => string }> = {
    name: { label: t("sync.fields.name"), render: String },
    element_type: { label: t("sync.fields.elementType"), render: v => t(`elements.${v}`) },
    relationship_type: { label: t("sync.fields.relationshipType"), render: v => t(`relationships.${v}`) },
    access_type: { label: t("sync.fields.access"), render: v => t(`sync.access.${v}`) },
    is_directed: { label: t("sync.fields.directed"), render: v => t(v ? "sync.yes" : "sync.no") },
    intent: { label: t("sync.fields.intent"), render: () => t("sync.status.diagram-only") },
    status: { label: t("sync.fields.status"), render: () => t("sync.status.unavailable") },
  };
  return <>{Object.entries(value).filter(([key, text]) => fields[key] && text !== null && (key !== "is_directed" || value.relationship_type === "Association")).map(([key, text]) => <Typography variant="body2" key={key}><strong>{fields[key].label}: </strong><LinkifiedText text={fields[key].render(text)} /></Typography>)}</>;
}
function NativeDirection({ value, names }: { value: Record<string, unknown>; names: Record<string, string> }) {
  const { t } = useTranslation("archimate");
  if (typeof value.source !== "string" || typeof value.target !== "string") return null;
  return <Typography variant="body2"><LinkifiedText text={t("sync.nativeDirection", { source: names[value.source] ?? t("sync.sourceElement"), target: names[value.target] ?? t("sync.targetElement"), verb: t(`relationships.${value.relationship_type}`) })} /></Typography>;
}
function AttributeSummary({ schema, value }: { schema: Record<string, unknown>[]; value: Record<string, unknown> }) {
  const { t } = useTranslation("archimate");
  const fieldLabel = useFieldLabel();
  const optionLabel = useOptionLabel();
  const display = (field: Record<string, unknown>, item: unknown): string => {
    if (typeof item === "boolean") return t(item ? "sync.yes" : "sync.no");
    const options = Array.isArray(field.options) ? field.options : [];
    const resolve = (entry: unknown) => { const option = options.find(option => option.key === entry); return option ? optionLabel(option) : String(entry ?? ""); };
    return Array.isArray(item) ? item.map(resolve).join(", ") : resolve(item);
  };
  return <Stack>{schema.filter(field => Object.prototype.hasOwnProperty.call(value, String(field.key))).map(field => <Typography key={String(field.key)} variant="body2"><strong>{fieldLabel(field as unknown as InlineEntityLike)}: </strong><LinkifiedText text={display(field, value[String(field.key)])} /></Typography>)}</Stack>;
}
function Meaning({ value, operation, names, verbs }: { value: Record<string, unknown>; operation: ArchimateSyncOperation; names: Record<string, string>; verbs: Record<string, string> }) {
  const { t } = useTranslation("archimate");
  const candidate = operation.relation_candidates.find(entry => entry.relation_type_key === value.relation_type_key);
  return <Stack spacing={0.5}>
    <NativeDirection value={value} names={names} />
    <ScalarMeaning value={value} />
    {candidate && <Stack><Typography variant="caption">{t("sync.inInventory")}</Typography><Candidate candidate={candidate} verb={verbs[candidate.relation_type_key]} reviewed={value} /></Stack>}
    {candidate && <AttributeSummary schema={candidate.attributes_schema} value={(value.attributes ?? {}) as Record<string, unknown>} />}
  </Stack>;
}
function Candidate({ candidate, verb, reviewed }: { candidate: ArchimateSyncRelationCandidate; verb?: string; reviewed?: Record<string, unknown> }) {
  const { t } = useTranslation("archimate");
  const payload = reviewed ?? candidatePayload(candidate, candidate.attributes);
  const names = new Map([[candidate.source_id, candidate.source_name], [candidate.target_id, candidate.target_name]]);
  return (
    <Typography variant="body2">
      <LinkifiedText
        text={`${names.get(String(payload.source_id)) ?? t("sync.sourceElement")} → ${verb ?? candidate.label} → ${names.get(String(payload.target_id)) ?? t("sync.targetElement")}`}
      />{" "}
      · {t(candidate.relation_id ? "sync.existing" : "sync.new")}
    </Typography>
  );
}
function OperationRow({
  operation,
  choice,
  disabled,
  onChange, names, verbs,
}: {
  names: Record<string, string>; verbs: Record<string, string>;
  operation: ArchimateSyncOperation;
  choice?: ArchimateSyncChoice;
  disabled: boolean;
  onChange: (choice: ArchimateSyncChoice | null) => void;
}) {
  const { t } = useTranslation("archimate");
  const candidate = operation.relation_candidates.find(
    (entry) => entry.relation_type_key === (choice?.relation_type_key ?? operation.proposed.relation_type_key),
  );
  const chooseCandidate = (key: string) =>
    onChange(
      operationChoice(operation, {
        candidate: operation.relation_candidates.find((entry) => entry.relation_type_key === key),
      }),
    );
  const changeAttribute = (key: string, value: unknown) =>
    candidate &&
    onChange(
      operationChoice(operation, {
        candidate,
        attributes: { ...choice?.attributes, [key]: value },
      }),
    );
  return (
    <Box
      sx={{
        border: 1,
        borderColor: choice ? "primary.main" : "divider",
        borderRadius: 1,
        p: 1.5,
        my: 1,
      }}
    >
      <FormControlLabel
        control={
          <Checkbox
            checked={!!choice}
            disabled={selectionDisabled(disabled, operation, choice)}
            onChange={(_, checked) => onChange(checked ? operationChoice(operation, { candidate }) : null)}
          />
        }
        label={t(`sync.actions.${operation.action}`)}
      />
      <Typography variant="caption">{names[operation.subject_id]}</Typography>
      <Typography variant="caption" component="p">
        {t("sync.drawn")}
      </Typography>
      <Meaning value={operation.before} operation={operation} names={names} verbs={verbs} />
      <Typography variant="caption" component="p" sx={{ mt: 1 }}>
        {t("sync.proposed")}
      </Typography>
      <Meaning value={operation.proposed} operation={operation} names={names} verbs={verbs} />
      {operation.blocked_reason && (
        <Alert severity="warning" sx={{ mt: 1 }}>
          {t(`sync.reasons.${operation.blocked_reason}`, {
            defaultValue: t("sync.blocked"),
          })}
        </Alert>
      )}
      {operation.eligible_element_types.length > 0 && (
        <TextField
          select
          fullWidth
          size="small"
          sx={{ mt: 1 }}
          label={t("sync.elementType")}
          value={choice?.element_type ?? ""}
          disabled={disabled}
          onChange={(event) =>
            onChange(operationChoice(operation, { elementType: event.target.value }))
          }
        >
          {operation.eligible_element_types.map((type) => (
            <MenuItem key={type} value={type}>
              {t(`elements.${type}`, { defaultValue: type })}
            </MenuItem>
          ))}
        </TextField>
      )}
      {operation.relation_candidates.length > 0 && (
        <TextField
          select
          fullWidth
          size="small"
          sx={{ mt: 1 }}
          label={t("sync.relationType")}
          value={choice?.relation_type_key ?? ""}
          slotProps={{ select: { renderValue: () => candidate && (verbs[candidate.relation_type_key] ?? candidate.label) } }}
          disabled={disabled}
          onChange={(event) => chooseCandidate(event.target.value)}
        >
          {operation.relation_candidates.map((entry) => (
            <MenuItem key={entry.relation_type_key} value={entry.relation_type_key}>
              <Candidate candidate={entry} verb={verbs[entry.relation_type_key]} />
            </MenuItem>
          ))}
        </TextField>
      )}
      {candidate && candidate.relation_type_key !== operation.proposed.relation_type_key && <Candidate candidate={candidate} verb={verbs[candidate.relation_type_key]} />}
      {candidate &&
        operation.action === "create_relation" &&
        candidate.attributes_schema.map((field) => (
          <Attribute
            key={String(field.key)}
            field={field}
            value={choice?.attributes?.[String(field.key)] ?? ""}
            disabled={disabled}
            onChange={(value) => changeAttribute(String(field.key), value)}
          />
        ))}
      {candidate?.relation_id && <AttributeSummary schema={candidate.attributes_schema} value={candidate.attributes} />}
    </Box>
  );
}
function Attribute({
  field,
  value,
  disabled,
  onChange,
}: {
  field: Record<string, unknown>;
  value: unknown;
  disabled: boolean;
  onChange: (value: unknown) => void;
}) {
  const fieldLabel = useFieldLabel();
  const optionLabel = useOptionLabel();
  const values = Array.isArray(field.options) ? field.options : [];
  if (field.type === "boolean") return <FormControlLabel label={fieldLabel(field as unknown as InlineEntityLike)} control={<Checkbox checked={value === true} disabled={disabled} onChange={(_, checked) => onChange(checked)} />} />;
  return (
    <TextField
      fullWidth
      size="small"
      required={field.required === true}
      sx={{ mt: 1 }}
      select={values.length > 0}
      label={fieldLabel(field as unknown as InlineEntityLike)}
      value={field.type === "multiple_select" && !Array.isArray(value) ? [] : value}
      disabled={disabled}
      slotProps={{ select: { multiple: field.type === "multiple_select" } }}
      type={numericAttribute(String(field.type)) ? "number" : "text"}
      onChange={event => onChange(attributeInputValue(String(field.type), event.target.value))}
    >
      {values.map((option) => (
        <MenuItem
          key={String(option.value ?? option.key ?? option)}
          value={String(option.value ?? option.key ?? option)}
        >
          {typeof option === "string" ? option : optionLabel(option)}
        </MenuItem>
      ))}
    </TextField>
  );
}

export default function ArchimateSyncPanel(props: Props) {
  const { t } = useTranslation(["archimate", "common"]);
  const [confirming, setConfirming] = useState(false);
  const choose = (operation: ArchimateSyncOperation, choice: ArchimateSyncChoice | null) => {
    props.onChoose(replaceChoice(props.choices, operation, choice));
  };
  return (
    <Box
      component="aside"
      aria-label={t("sync.title")}
      sx={{
        position: "absolute",
        top: 112,
        bottom: 0,
        right: 0,
        width: { xs: "100%", md: 438 },
        bgcolor: "background.paper",
        borderLeft: 1,
        borderColor: "divider",
        zIndex: 2,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <Box sx={{ p: 2.5, overflowY: "auto", flex: 1 }}>
        <Typography variant="h6">{t("sync.title")}</Typography>
        <Typography variant="body2" color="text.secondary">
          {t("sync.intro")}
        </Typography>
        {props.busy && <CircularProgress size={24} sx={{ my: 2 }} />}
        {!!props.error && (
          <Alert severity="error">{t(props.uncertain ? "sync.uncertain" : "sync.failed")}</Alert>
        )}
        {(["inventory", "mapping", "relations"] as const).map((key) => (
          <Box key={key} sx={{ mt: 2 }}>
            <Typography variant="subtitle2">{t(`sync.groups.${key}`)}</Typography>
            {props.review?.operations
              .filter((operation) => group(operation) === key)
              .map((operation) => (
                <OperationRow
                  names={props.subjectLabels ?? {}} verbs={props.relationLabels ?? {}}
                  key={operation.operation_id}
                  operation={operation}
                  choice={props.choices.find((choice) => same(choice, operation))}
                  disabled={props.submitting === true || props.uncertain}
                  onChange={(choice) => choose(operation, choice)}
                />
              ))}
          </Box>
        ))}
        {props.review?.issues.map((issue) => (
          <Alert severity="warning" key={`${issue.code}:${issue.subject_ids.join()}`}>
            {t(`sync.reasons.${issue.code}`, { defaultValue: t("sync.blocked") })}
          </Alert>
        ))}
        <Alert severity="info" sx={{ mt: 2 }}>
          {t("sync.diagramOnly")}
        </Alert>
      </Box>
      <Stack
        direction="row"
        justifyContent="flex-end"
        spacing={1}
        sx={{ p: 2, borderTop: 1, borderColor: "divider" }}
      >
        <Button onClick={props.onCancel} disabled={props.uncertain || props.submitting}>
          {t("common:actions.cancel")}
        </Button>
        {props.uncertain ? (
          <Button onClick={props.onRetry} disabled={props.busy}>
            {t("common:actions.retry")}
          </Button>
        ) : (
          <Button
            variant="contained"
            onClick={() => setConfirming(true)}
            disabled={!props.canConfirm || props.busy}
          >
            {t("sync.summary")}
          </Button>
        )}
      </Stack>
      <Dialog
        open={confirming && !props.uncertain}
        onClose={() => {
          if (!props.busy) setConfirming(false);
        }}
        disableRestoreFocus
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>{t("sync.confirmTitle")}</DialogTitle>
        <DialogContent>
          {!!props.error && <Alert severity="error">{t("sync.storageFailed")}</Alert>}
          {(["diagram_changes", "links", "creations"] as const).map((key) => (
            <Stack key={key} direction="row" justifyContent="space-between" sx={{ my: 1 }}>
              <Typography>{t(`sync.counts.${key}`)}</Typography>
              <Typography fontWeight={600}>{props.review?.summary[key] ?? 0}</Typography>
            </Stack>
          ))}
          <Alert severity="warning" sx={{ mt: 2 }}>
            {t("sync.undoWarning")}
          </Alert>
        </DialogContent>
        <DialogActions>
          <Button disabled={props.busy} onClick={() => setConfirming(false)}>
            {t("common:actions.back")}
          </Button>
          <Button
            variant="contained"
            disabled={!props.canConfirm || props.busy}
            onClick={props.onConfirm}
          >
            {t("common:actions.confirm")}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}

function selectionDisabled(disabled: boolean, operation: ArchimateSyncOperation, choice: ArchimateSyncChoice | undefined) {
  return disabled || (!!operation.blocked_reason && !choice);
}
