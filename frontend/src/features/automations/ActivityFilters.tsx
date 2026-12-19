import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import FormControl from "@mui/material/FormControl";
import FormHelperText from "@mui/material/FormHelperText";
import InputLabel from "@mui/material/InputLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import type { AutomationRule } from "@/types";
import { outcomeWord, RUN_STATES } from "./runWords";

export interface RunFilterValues {
  rule: string;
  state: string;
  card: string;
}
export type FilterKey = keyof RunFilterValues;

interface Props {
  values: RunFilterValues;
  /** The rules to pick from; `undefined` while they load. */
  rules: AutomationRule[] | undefined;
  rulesFailed: boolean;
  /** The name of the card filtered on, when a loaded run carries it. */
  cardName: string | undefined;
  /** An empty value removes the filter from the address. */
  onChange: (key: FilterKey, value: string) => void;
}

/** The chosen rule in words: "gone" is said only once the list of rules is known and lacks it. */
function ruleWord(t: ReturnType<typeof useTranslation>["t"], rules: AutomationRule[] | undefined, id: string) {
  if (!rules) return t("activity.thisRule");
  return rules.find((r) => r.id === id)?.name ?? t("activity.unknownRule");
}

/** Rule and outcome pickers, and one removable chip for each filter that is on. */
export default function ActivityFilters({ values, rules, rulesFailed, cardName, onChange }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  const list = rules ?? [];
  const chips: { key: FilterKey; label: string }[] = [];
  if (values.rule) chips.push({ key: "rule", label: t("activity.chip.rule", { name: ruleWord(t, rules, values.rule) }) });
  if (values.state) chips.push({ key: "state", label: t("activity.chip.state", { name: outcomeWord(t, values.state) }) });
  if (values.card) chips.push({ key: "card", label: t("activity.chip.card", { name: cardName ?? t("activity.thisCard") }) });
  return (
    <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap", alignItems: "center", mb: 1.5 }}>
      <FormControl size="small" sx={{ minWidth: 220 }} disabled={rulesFailed}>
        <InputLabel id="activity-rule">{t("activity.col.rule")}</InputLabel>
        <Select
          labelId="activity-rule"
          label={t("activity.col.rule")}
          value={list.some((r) => r.id === values.rule) ? values.rule : ""}
          onChange={(e) => onChange("rule", e.target.value)}
        >
          <MenuItem value="">{t("activity.allRules")}</MenuItem>
          {list.map((r) => (
            <MenuItem key={r.id} value={r.id}>
              {r.name}
            </MenuItem>
          ))}
        </Select>
        {rulesFailed && <FormHelperText error role="alert">{t("activity.rulesFailed")}</FormHelperText>}
      </FormControl>
      <FormControl size="small" sx={{ minWidth: 180 }}>
        <InputLabel id="activity-state">{t("activity.col.state")}</InputLabel>
        <Select labelId="activity-state" label={t("activity.col.state")} value={values.state} onChange={(e) => onChange("state", e.target.value)}>
          <MenuItem value="">{t("activity.allOutcomes")}</MenuItem>
          {RUN_STATES.map((s) => (
            <MenuItem key={s} value={s}>
              {outcomeWord(t, s)}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
      {chips.map((c) => (
        <Chip key={c.key} label={c.label} onDelete={() => onChange(c.key, "")} />
      ))}
    </Box>
  );
}
