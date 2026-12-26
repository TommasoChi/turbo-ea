/** The parts of the two survey actions that no other form has: who is asked and about what, and how often to remind. */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import type { AutomationAction } from "@/types";
import { keeping, MAX_AFTER_DAYS, MAX_REMINDERS_CAP, MAX_SURVEY_FIELDS } from "./actionModel";
import type { FormEnv } from "./actionForms";
import Glyph from "./Glyph";
import NumberField from "./NumberField";
import { isUnder } from "./ruleModel";

interface Props {
  action: AutomationAction;
  onSet: (name: string, value: unknown) => void;
  env: FormEnv;
  path: string;
}

interface SurveyField {
  key: string;
  action: "maintain" | "confirm";
}

const bad = ({ env, path }: Props, name: string) => !!env.problems?.some((p) => isUnder(p.path, `${path}.${name}`));

function Roles(props: Props) {
  const { action, onSet, env, path } = props;
  const { t } = useTranslation("automations");
  const held = Array.isArray(action.roles) ? (action.roles as string[]) : [];
  const nameOf = (key: string) => env.roles.find((r) => r.key === key)?.label ?? t("names.role");
  const keys = held.reduce((all, k) => keeping(all, k), env.roles.map((r) => r.key));
  return (
    <Box data-problem-path={`${path}.roles`}>
      <TextField
        select
        fullWidth
        required
        size="small"
        label={t("survey.roles")}
        value={held}
        error={bad(props, "roles")}
        disabled={env.disabled}
        onChange={(e) => onSet("roles", e.target.value)}
        slotProps={{
          select: {
            multiple: true,
            renderValue: (value) => (
              <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>
                {(value as string[]).map((k) => (
                  <Chip key={k} size="small" label={nameOf(k)} />
                ))}
              </Box>
            ),
          },
        }}
      >
        {keys.map((k) => (
          <MenuItem key={k} value={k}>
            <Checkbox size="small" checked={held.includes(k)} />
            <ListItemText primary={nameOf(k)} />
          </MenuItem>
        ))}
      </TextField>
    </Box>
  );
}

function Fields(props: Props) {
  const { action, onSet, env, path } = props;
  const { t } = useTranslation("automations");
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const held = Array.isArray(action.fields) ? (action.fields as SurveyField[]) : [];
  const nameOf = (key: string) => env.labels.fieldNames[`attributes.${key}`] ?? t("sum.unknownField");
  const free = env.vocabulary.fields.filter((f) => f.source === "attribute" && f.key && !f.cost && !held.some((h) => h.key === f.key));
  const put = (next: SurveyField[]) => onSet("fields", next);
  return (
    <Box data-problem-path={`${path}.fields`} sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
      <Typography variant="subtitle2" component="h4">
        {t("survey.fields")}
      </Typography>
      {held.map((f, i) => (
        <Box key={f.key} data-problem-path={`${path}.fields[${i}]`} sx={{ display: "flex", gap: 1, alignItems: "center" }}>
          <TextField
            select
            size="small"
            label={nameOf(f.key)}
            value={f.action}
            error={bad(props, `fields[${i}]`)}
            disabled={env.disabled}
            onChange={(e) => put(held.map((h) => (h === f ? { ...h, action: e.target.value as SurveyField["action"] } : h)))}
            sx={{ minWidth: 260 }}
          >
            <MenuItem value="confirm">{t("survey.confirm")}</MenuItem>
            <MenuItem value="maintain">{t("survey.maintain")}</MenuItem>
          </TextField>
          {!env.disabled && (
            <IconButton size="small" aria-label={t("survey.removeField", { field: nameOf(f.key) })} onClick={() => put(held.filter((h) => h !== f))}>
              <Glyph icon="delete" size={18} />
            </IconButton>
          )}
        </Box>
      ))}
      {!env.disabled && (
        <Box>
          <Button size="small" startIcon={<Glyph icon="add" />} disabled={held.length >= MAX_SURVEY_FIELDS || !free.length} onClick={(e) => setMenu(e.currentTarget)}>
            {t("survey.addField")}
          </Button>
        </Box>
      )}
      <Menu open={!!menu} anchorEl={menu} onClose={() => setMenu(null)}>
        {free.map((f) => (
          <MenuItem
            key={f.key}
            onClick={() => {
              setMenu(null);
              put([...held, { key: f.key as string, action: "maintain" }]);
            }}
          >
            {nameOf(f.key as string)}
          </MenuItem>
        ))}
      </Menu>
    </Box>
  );
}

/** Who a survey asks and which fields they review. */
export function SurveyScope(props: Props) {
  const { t } = useTranslation("automations");
  return (
    <>
      <Roles {...props} />
      <Fields {...props} />
      <Typography variant="body2" color="text.secondary">
        {t("survey.help")}
      </Typography>
    </>
  );
}

/** How long a reminder waits and how often one person gets it. */
export function ReminderLimits(props: Props) {
  const { action, onSet, env, path } = props;
  const { t } = useTranslation("automations");
  const limit = (name: string, label: string, max: number) => (
    <Box data-problem-path={`${path}.${name}`}>
      <NumberField
        size="small"
        integer
        min={1}
        max={max}
        restoreOnBlur
        label={label}
        value={action[name]}
        error={bad(props, name)}
        disabled={env.disabled}
        onChange={(n) => n !== "" && onSet(name, n)}
      />
    </Box>
  );
  return (
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
      {limit("after_days", t("survey.afterDays"), MAX_AFTER_DAYS)}
      {limit("max_reminders", t("survey.maxReminders"), MAX_REMINDERS_CAP)}
    </Box>
  );
}
