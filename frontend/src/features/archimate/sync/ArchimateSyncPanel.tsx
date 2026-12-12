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
import { candidatePayload, operationChoice } from "./review";

type Props = {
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
function Meaning({ value }: { value: Record<string, unknown> }) {
  return (
    <Stack spacing={0.5}>
      {Object.entries(value)
        .filter(([key, text]) => !key.endsWith("_id") && text !== null)
        .map(([key, text]) => (
          <Typography variant="body2" key={key} sx={{ overflowWrap: "anywhere" }}>
            <LinkifiedText text={typeof text === "object" ? JSON.stringify(text) : String(text)} />
          </Typography>
        ))}
    </Stack>
  );
}
function Candidate({ candidate }: { candidate: ArchimateSyncRelationCandidate }) {
  const { t } = useTranslation("archimate");
  const payload = candidatePayload(candidate, candidate.attributes);
  const names = new Map([[candidate.source_id, candidate.source_name], [candidate.target_id, candidate.target_name]]);
  return (
    <Typography variant="body2">
      <LinkifiedText
        text={`${names.get(String(payload.source_id))} → ${candidate.label} → ${names.get(String(payload.target_id))}`}
      />{" "}
      · {t(candidate.relation_id ? "sync.existing" : "sync.new")}
    </Typography>
  );
}
function OperationRow({
  operation,
  choice,
  disabled,
  onChange,
}: {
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
            disabled={disabled || !!operation.blocked_reason}
            onChange={(_, checked) => onChange(checked ? operationChoice(operation) : null)}
          />
        }
        label={t(`sync.actions.${operation.action}`)}
      />
      <Typography variant="caption">{operation.subject_id}</Typography>
      <Typography variant="caption" component="p">
        {t("sync.drawn")}
      </Typography>
      <Meaning value={operation.before} />
      <Typography variant="caption" component="p" sx={{ mt: 1 }}>
        {t("sync.proposed")}
      </Typography>
      <Meaning value={operation.proposed} />
      {operation.blocked_reason && (
        <Alert severity="warning" sx={{ mt: 1 }}>
          {t(`sync.reasons.${operation.blocked_reason}`, {
            defaultValue: operation.blocked_reason.replace(/_/g, " "),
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
          disabled={disabled}
          onChange={(event) => chooseCandidate(event.target.value)}
        >
          {operation.relation_candidates.map((entry) => (
            <MenuItem key={entry.relation_type_key} value={entry.relation_type_key}>
              <Candidate candidate={entry} />
            </MenuItem>
          ))}
        </TextField>
      )}
      {candidate && <Candidate candidate={candidate} />}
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
      {candidate?.relation_id && <Meaning value={candidate.attributes} />}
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
      sx={{ mt: 1 }}
      select={values.length > 0}
      label={fieldLabel(field as unknown as InlineEntityLike)}
      value={value}
      disabled={disabled}
      type={field.type === "number" ? "number" : "text"}
      onChange={(event) =>
        onChange(field.type === "number" ? Number(event.target.value) : event.target.value)
      }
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
    const remaining = props.choices.filter(
      (entry) =>
        !same(entry, operation) &&
        !(group(operation) === "relations" && entry.subject_id === operation.subject_id),
    );
    props.onChoose(choice ? [...remaining, choice] : remaining);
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
                  key={operation.operation_id}
                  operation={operation}
                  choice={props.choices.find((choice) => same(choice, operation))}
                  disabled={props.busy || props.uncertain}
                  onChange={(choice) => choose(operation, choice)}
                />
              ))}
          </Box>
        ))}
        {props.review?.issues.map((issue) => (
          <Alert severity="warning" key={`${issue.code}:${issue.subject_ids.join()}`}>
            {t(`sync.reasons.${issue.code}`, { defaultValue: issue.code.replace(/_/g, " ") })}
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
