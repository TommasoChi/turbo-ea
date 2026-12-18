import { useState } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import type { AutomationRuleDraft, AutomationVocabulary } from "@/types";
import { clearForTypeChange } from "./ruleModel";
import SchedulePicker from "./SchedulePicker";
import { toCron } from "./schedule";

interface Named {
  key: string;
  label: string;
}

interface Props {
  draft: AutomationRuleDraft;
  /** Without it (still loading) only the rule's own trigger is on offer. */
  vocabulary: AutomationVocabulary | undefined;
  /** The card types to choose from, and the relation types that reach the chosen one, by their names. */
  types: Named[];
  relations: Named[];
  onChange: (draft: AutomationRuleDraft) => void;
  disabled?: boolean;
}

const DEFAULT_CRON = toCron({ every: "day", minute: 0, hour: 6, weekday: 1, day: 1 });
const RELATION_KINDS = ["relation.created", "relation.deleted"];

/** The "When" step: the card type, what starts the rule and, for a relation or a schedule, the detail. */
export default function WhenStep({ draft, vocabulary, types, relations, onChange, disabled }: Props) {
  const { t } = useTranslation("automations");
  // The card type a person picked while the draft held work that a new type would clear.
  const [pending, setPending] = useState<string | null>(null);
  const { trigger } = draft;
  // A kind the vocabulary does not list stays on offer, named as "something happens", so the select never shows blank.
  const kinds = [...new Set([...(vocabulary?.triggers ?? []), trigger.kind])];
  const typeOptions =
    !draft.subject_type || types.some((ty) => ty.key === draft.subject_type)
      ? types
      : [...types, { key: draft.subject_type, label: t("list.unknownType") }];
  const hasWork = draft.conditions.members.length > 0 || draft.actions.length > 0;

  const pickType = (key: string) => {
    if (key === draft.subject_type) return;
    if (hasWork) setPending(key);
    else onChange({ ...draft, subject_type: key, trigger: { ...trigger, relation_type: undefined } });
  };
  const confirmType = () => {
    if (pending) onChange(clearForTypeChange({ ...draft, subject_type: pending }));
    setPending(null);
  };
  const pickKind = (kind: string) => onChange({ ...draft, trigger: kind === "schedule" ? { kind, cron: DEFAULT_CRON } : { kind } });

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <Box data-problem-path="subject_type">
        <TextField select fullWidth label={t("when.cardType")} value={draft.subject_type} disabled={disabled} onChange={(e) => pickType(e.target.value)}>
          {typeOptions.map((ty) => (
            <MenuItem key={ty.key} value={ty.key}>
              {ty.label}
            </MenuItem>
          ))}
        </TextField>
      </Box>
      <Box data-problem-path="trigger.kind">
        <TextField select fullWidth label={t("when.starts")} value={trigger.kind} disabled={disabled} onChange={(e) => pickKind(e.target.value)}>
          {kinds.map((k) => (
            <MenuItem key={k} value={k}>
              {t(`trigger.${k.replace(".", "_")}`, { defaultValue: t("trigger.generic") })}
            </MenuItem>
          ))}
        </TextField>
      </Box>
      {RELATION_KINDS.includes(trigger.kind) && (
        <Box data-problem-path="trigger.relation_type">
          <TextField
            select
            fullWidth
            label={t("when.relation")}
            value={trigger.relation_type ?? ""}
            disabled={disabled}
            onChange={(e) => onChange({ ...draft, trigger: { kind: trigger.kind, ...(e.target.value && { relation_type: e.target.value }) } })}
          >
            <MenuItem value="">{t("when.anyRelation")}</MenuItem>
            {relations.map((r) => (
              <MenuItem key={r.key} value={r.key}>
                {r.label}
              </MenuItem>
            ))}
          </TextField>
        </Box>
      )}
      {trigger.kind === "schedule" && (
        <SchedulePicker value={trigger.cron ?? ""} disabled={disabled} onChange={(cron) => onChange({ ...draft, trigger: { kind: "schedule", cron } })} />
      )}

      <Dialog open={pending !== null} onClose={() => setPending(null)} maxWidth="xs" fullWidth disableRestoreFocus>
        <DialogTitle>{t("when.changeType.title")}</DialogTitle>
        <DialogContent>
          <DialogContentText>{t("when.changeType.body")}</DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPending(null)}>{t("when.changeType.keep")}</Button>
          <Button variant="contained" color="warning" onClick={confirmType}>
            {t("when.changeType.confirm")}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
